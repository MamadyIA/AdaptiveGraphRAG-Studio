"""Persistent local blind-annotation storage (SQLite, stdlib only)."""
from __future__ import annotations
import csv
import hashlib
import json
import random
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

METRICS = ('correctness', 'faithfulness', 'evidence_sufficiency', 'citation_correctness')
CONSENT_VERSION = 'study-v1'
SESSION_SECONDS = 7 * 24 * 3600


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


class Conflict(ValueError):
    pass


class EvaluationDB:
    def __init__(self, path, sample_hash, case_ids):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.sample_hash = sample_hash
        self.case_ids = tuple(sorted(case_ids))
        if len(self.case_ids) != 66 or len(set(self.case_ids)) != 66:
            raise ValueError('Expected 66 distinct cases')
        with self.connection() as con:
            con.execute('PRAGMA journal_mode=WAL')
            con.executescript('''
                CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS evaluators(
                    id INTEGER PRIMARY KEY, label TEXT UNIQUE NOT NULL,
                    code_hash TEXT UNIQUE NOT NULL, created_at TEXT NOT NULL,
                    consent_version TEXT, consent_at TEXT);
                CREATE TABLE IF NOT EXISTS assignments(
                    evaluator_id INTEGER NOT NULL REFERENCES evaluators(id),
                    position INTEGER NOT NULL, review_id TEXT NOT NULL,
                    PRIMARY KEY(evaluator_id, review_id), UNIQUE(evaluator_id, position));
                CREATE TABLE IF NOT EXISTS sessions(
                    token_hash TEXT PRIMARY KEY,
                    evaluator_id INTEGER NOT NULL REFERENCES evaluators(id), expires INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS annotations(
                    evaluator_id INTEGER NOT NULL, review_id TEXT NOT NULL,
                    correctness INTEGER NOT NULL CHECK(correctness BETWEEN 0 AND 2),
                    faithfulness INTEGER CHECK(faithfulness BETWEEN 0 AND 2),
                    evidence_sufficiency INTEGER NOT NULL CHECK(evidence_sufficiency BETWEEN 0 AND 2),
                    citation_correctness INTEGER CHECK(citation_correctness BETWEEN 0 AND 2),
                    comments TEXT NOT NULL, submitted_at TEXT NOT NULL,
                    PRIMARY KEY(evaluator_id, review_id),
                    FOREIGN KEY(evaluator_id, review_id) REFERENCES assignments(evaluator_id, review_id));
            ''')
            con.execute('BEGIN IMMEDIATE')
            expected = {'schema_version': '1', 'sample_sha256': sample_hash,
                        'case_ids': json.dumps(self.case_ids)}
            for k, v in expected.items():
                con.execute('INSERT OR IGNORE INTO metadata VALUES (?,?)', (k,v))
            actual = dict(con.execute('SELECT key,value FROM metadata'))
            if any(actual.get(k) != v for k,v in expected.items()):
                raise ValueError('Database belongs to a different evaluation sample/schema')

    @contextmanager
    def connection(self):
        con = sqlite3.connect(str(self.path), timeout=15)
        con.row_factory = sqlite3.Row
        con.execute('PRAGMA foreign_keys=ON')
        try:
            yield con
            con.commit()
        except BaseException:
            con.rollback()
            raise
        finally:
            con.close()

    def create_evaluator(self, label):
        # Labels are pseudonyms, not real names. Credentials have 192 bits of entropy.
        import re
        if not re.fullmatch(r'[A-Za-z0-9_-]{2,32}', label):
            raise ValueError('Use a pseudonym such as EVAL-001 (2-32 letters/digits/_/-)')
        code = secrets.token_urlsafe(24)
        order = list(self.case_ids)
        random.SystemRandom().shuffle(order)
        with self.connection() as con:
            eid = con.execute('INSERT INTO evaluators(label,code_hash,created_at) VALUES (?,?,?)',
                              (label,digest(code),now())).lastrowid
            con.executemany('INSERT INTO assignments VALUES (?,?,?)',
                            [(eid,i+1,rid) for i,rid in enumerate(order)])
        return code

    def login(self, code):
        with self.connection() as con:
            row = con.execute('SELECT id FROM evaluators WHERE code_hash=?',(digest(code),)).fetchone()
            if row is None:
                return None
            token = secrets.token_urlsafe(32)
            con.execute('DELETE FROM sessions WHERE expires<=?',(int(time.time()),))
            con.execute('INSERT INTO sessions VALUES (?,?,?)',
                        (digest(token),row['id'],int(time.time())+SESSION_SECONDS))
            return token

    def authenticate(self, token):
        if not token or len(token)>100:
            return None
        with self.connection() as con:
            row=con.execute('''SELECT e.id,e.label,e.consent_version FROM sessions s
                JOIN evaluators e ON e.id=s.evaluator_id WHERE s.token_hash=? AND s.expires>?''',
                (digest(token),int(time.time()))).fetchone()
            return dict(row) if row else None

    def logout(self, token):
        if token:
            with self.connection() as con:
                con.execute('DELETE FROM sessions WHERE token_hash=?',(digest(token),))

    def consent(self, eid):
        with self.connection() as con:
            con.execute('''UPDATE evaluators SET consent_version=?,consent_at=?
                WHERE id=? AND (consent_version IS NULL OR consent_version<>?)''',
                (CONSENT_VERSION,now(),eid,CONSENT_VERSION))

    def progress(self,eid):
        with self.connection() as con:
            total=con.execute('SELECT COUNT(*) FROM assignments WHERE evaluator_id=?',(eid,)).fetchone()[0]
            done=con.execute('SELECT COUNT(*) FROM annotations WHERE evaluator_id=?',(eid,)).fetchone()[0]
        return {'completed':done,'total':total,'remaining':total-done}

    @staticmethod
    def _next(con,eid):
        row=con.execute('''SELECT a.review_id,a.position FROM assignments a
            LEFT JOIN annotations n ON n.evaluator_id=a.evaluator_id AND n.review_id=a.review_id
            WHERE a.evaluator_id=? AND n.review_id IS NULL ORDER BY a.position LIMIT 1''',(eid,)).fetchone()
        return dict(row) if row else None

    def next_case(self,eid):
        with self.connection() as con:
            return self._next(con,eid)

    def submit(self,eid,rid,scores,comments):
        with self.connection() as con:
            con.execute('BEGIN IMMEDIATE')
            consent=con.execute('SELECT consent_version FROM evaluators WHERE id=?',(eid,)).fetchone()
            if not consent or consent[0]!=CONSENT_VERSION:
                raise PermissionError('Consent required')
            old=con.execute('SELECT * FROM annotations WHERE evaluator_id=? AND review_id=?',(eid,rid)).fetchone()
            values=tuple(scores[m] for m in METRICS)+(comments,)
            if old:
                if tuple(old[m] for m in METRICS)+ (old['comments'],) != values:
                    raise Conflict('Annotation already submitted and locked')
                return False
            current=self._next(con,eid)
            if not current or current['review_id']!=rid:
                raise Conflict('This case is not the current assignment')
            con.execute('''INSERT INTO annotations(evaluator_id,review_id,correctness,faithfulness,
                evidence_sufficiency,citation_correctness,comments,submitted_at) VALUES(?,?,?,?,?,?,?,?)''',
                (eid,rid,*values,now()))
            return True

    def export(self):
        # Never export hashes, session tokens, architecture names or AI annotations.
        with self.connection() as con:
            con.execute('BEGIN')
            participants=[dict(r) for r in con.execute('''SELECT e.label,e.created_at,e.consent_version,e.consent_at,
                (SELECT COUNT(*) FROM assignments a WHERE a.evaluator_id=e.id) AS assigned,
                (SELECT COUNT(*) FROM annotations n WHERE n.evaluator_id=e.id) AS completed
                FROM evaluators e ORDER BY e.label''')]
            annotations=[dict(r) for r in con.execute('''SELECT e.label AS evaluator_code,n.review_id,
                a.position,n.correctness,n.faithfulness,n.evidence_sufficiency,n.citation_correctness,
                n.comments,n.submitted_at FROM annotations n JOIN evaluators e ON e.id=n.evaluator_id
                JOIN assignments a ON a.evaluator_id=n.evaluator_id AND a.review_id=n.review_id
                ORDER BY e.label,a.position''')]
            assignments=[dict(r) for r in con.execute('''SELECT e.label AS evaluator_code,a.position,a.review_id
                FROM assignments a JOIN evaluators e ON a.evaluator_id=e.id ORDER BY e.label,a.position''')]
        return {'protocol':'independent_human_blind_annotation_v1','sample_sha256':self.sample_hash,
                'exported_at':now(),'participants':participants,'assignments':assignments,'annotations':annotations}
