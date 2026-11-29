"""Private analysis of phase-2 blind annotation exports. No writes to the study DB."""
from __future__ import annotations
import csv
import io
import json
import re
import sqlite3
import zipfile
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from eval_app.db import CONSENT_VERSION, METRICS
from rag_engine.config import SYSTEMS
from rag_engine.resources import SEM, fp, sha

PROTOCOL = 'independent_human_blind_annotation_v1'
GEN_ARCHIVE = 'archives/generation_cuda_39bd153b0fc72999.zip'

def require(condition, message):
    if not condition:
        raise ValueError(message)

class Study:
    def __init__(self, store):
        self.store = store
        self.ids = set(store._blind)
        with zipfile.ZipFile(store.path) as z:
            self.sample_hash = json.loads(z.read(SEM+'manifest.json'))['sample_sha256']
            ai = json.loads(z.read(SEM+'human_blind_sample_annotations.json'))
            require(ai['protocol'] == 'AI_assisted_blind_qualitative_annotation_v1', 'AI protocol mismatch')
            self.ai = {r['review_id']:r['annotation'] for r in ai['annotations']}
            with zipfile.ZipFile(io.BytesIO(z.read(GEN_ARCHIVE))) as inner:
                original = {r['review_id']:r for r in csv.DictReader(io.StringIO(inner.read('review_mapping.csv').decode('utf-8-sig')))}
        self.mapping = {rid:[(original[r]['uid'],original[r]['system']) for r in m['cases']] for rid,m in store._private_mapping.items()}
        pairs = [p for values in self.mapping.values() for p in values]
        require(set(self.ai)==self.ids and len(pairs)==len(set(pairs))==96, 'Study inventory mismatch')
        self.observations = len(pairs)

    def empty(self):
        return {'protocol':PROTOCOL,'sample_sha256':self.sample_hash,'participants':[], 'assignments':[], 'annotations':[]}

    def read_db(self, path):
        path=Path(path)
        if not path.exists():
            return self.empty()
        require(path.is_file(), 'Database must be a file')
        # SQLite snapshot in a single read-only transaction. Never initialize or modify the database.
        con=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=10)
        con.row_factory=sqlite3.Row
        try:
            con.execute('PRAGMA query_only=ON')
            con.execute('BEGIN')
            meta=dict(con.execute('SELECT key,value FROM metadata'))
            require(meta.get('schema_version')=='1' and meta.get('sample_sha256')==self.sample_hash and set(json.loads(meta['case_ids']))==self.ids,'Database sample/schema mismatch')
            participants=[dict(r) for r in con.execute('''SELECT e.label,e.created_at,e.consent_version,e.consent_at,
                (SELECT COUNT(*) FROM assignments a WHERE a.evaluator_id=e.id) AS assigned,
                (SELECT COUNT(*) FROM annotations n WHERE n.evaluator_id=e.id) AS completed
                FROM evaluators e ORDER BY e.label''')]
            assignments=[dict(r) for r in con.execute('''SELECT e.label AS evaluator_code,a.position,a.review_id
                FROM assignments a JOIN evaluators e ON e.id=a.evaluator_id ORDER BY e.label,a.position''')]
            annotations=[dict(r) for r in con.execute('''SELECT e.label AS evaluator_code,n.review_id,a.position,
                n.correctness,n.faithfulness,n.evidence_sufficiency,n.citation_correctness,n.comments,n.submitted_at
                FROM annotations n JOIN evaluators e ON e.id=n.evaluator_id JOIN assignments a
                ON a.evaluator_id=n.evaluator_id AND a.review_id=n.review_id ORDER BY e.label,a.position''')]
            require(len(annotations)==con.execute('SELECT COUNT(*) FROM annotations').fetchone()[0], 'Orphan annotations')
            require(len(assignments)==con.execute('SELECT COUNT(*) FROM assignments').fetchone()[0], 'Orphan assignments')
            return {'protocol':PROTOCOL,'sample_sha256':self.sample_hash,'participants':participants,'assignments':assignments,'annotations':annotations}
        finally:
            con.close()

    def validate(self, data):
        require(isinstance(data,dict) and data.get('protocol')==PROTOCOL and data.get('sample_sha256')==self.sample_hash,'Export protocol/sample mismatch')
        require(all(isinstance(data.get(k),list) for k in ('participants','assignments','annotations')),'Invalid export arrays')
        participants={}
        for p in data['participants']:
            label=p['label']
            require(isinstance(label,str) and re.fullmatch(r'[A-Za-z0-9_-]{2,32}',label) and label not in participants,'Invalid/duplicate participant')
            require(not label.upper().startswith(('TEST','DEMO','SIMUL','FAKE')), 'Test/demo participant: use the real study database only')
            require(type(p['assigned']) is int and p['assigned']==66 and type(p['completed']) is int and 0<=p['completed']<=66,'Invalid participant counts')
            require(p['consent_version'] in (None,CONSENT_VERSION),'Unknown consent version')
            require((p['consent_version']==CONSENT_VERSION)==bool(p['consent_at']),'Invalid consent record')
            participants[label]=p
        assignments={}
        positions=defaultdict(set)
        for a in data['assignments']:
            label,rid,pos=a['evaluator_code'],a['review_id'],a['position']
            key=label,rid
            require(label in participants and rid in self.ids and key not in assignments and type(pos) is int and 1<=pos<=66 and pos not in positions[label],'Invalid/duplicate assignment')
            assignments[key]=pos; positions[label].add(pos)
        require(len(assignments)==66*len(participants),'Incomplete assignments')
        ratings=defaultdict(dict)
        for a in data['annotations']:
            label,rid=a['evaluator_code'],a['review_id']
            require((label,rid) in assignments and rid not in ratings[label] and assignments[label,rid]==a['position'],'Invalid/duplicate annotation')
            require(participants[label]['consent_version']==CONSENT_VERSION,'Missing consent')
            scores={m:a[m] for m in METRICS}
            for m,v in scores.items():
                require(v is None or (type(v) is int and v in (0,1,2)), 'Invalid score')
            require(scores['correctness'] is not None and scores['evidence_sufficiency'] is not None,'Required score missing')
            require((scores['citation_correctness'] is None)==(not self.store._blind[rid]['payload']['bracketed_citations']),'Citation applicability mismatch')
            ratings[label][rid]=scores
        for label,p in participants.items():
            require(p['completed']==len(ratings[label]),'Annotation count mismatch')
            require({assignments[label,r] for r in ratings[label]}==set(range(1,p['completed']+1)),'Nonsequential annotations')
        return participants,dict(ratings)

    def report(self, data, release=False, source='database', export_sha256=None):
        participants,ratings=self.validate(data)
        completed=[p for p in participants.values() if p['completed']==66 and p['consent_version']==CONSENT_VERSION]
        progress={'participants':len(participants),'completed_participants':len(completed),'annotations':sum(p['completed'] for p in participants.values()),'expected_annotations':66*len(participants),
                  'cases':66,'questions':16,'observations':96,'rows':[{'label':k,'completed':p['completed'],'assigned':66,'consented':p['consent_version']==CONSENT_VERSION} for k,p in sorted(participants.items())]}
        ready=len(completed)>=2 and len(completed)==len(participants)
        result={'source':source,'sample_sha256':self.sample_hash,'export_sha256':export_sha256,'progress':progress,'ready':ready,'released':False,'results':None}
        # Release only an explicitly closed, immutable export. Live DB never unmasks results.
        if not release or not ready or source!='closed_export':
            return result
        labels=sorted(ratings)
        agreement=[]
        for a,b in combinations(labels,2):
            for metric in METRICS:
                agreement.append({'rater_a':a,'rater_b':b,'metric':metric,**agreement_stats(ratings[a],ratings[b],metric)})
        human_ai=[{'rater_a':label,'rater_b':'ChatGPT (IA)','metric':m,**agreement_stats(ratings[label],self.ai,m)} for label in labels for m in METRICS]
        scores=[]
        for system in SYSTEMS:
            # A blind case can map to several systems. Preserve all 96 observations,
            # but never count duplicated payloads as independent agreement cases.
            obs=[rid for rid,pairs in self.mapping.items() for uid,s in pairs if s==system]
            require(len(obs)==16,'Expected 16 observations per system')
            for m in METRICS:
                human=[ratings[label][rid][m] for label in labels for rid in obs]
                ai=[self.ai[rid][m] for rid in obs]
                hv=[v for v in human if v is not None]; av=[v for v in ai if v is not None]
                paired=[(ratings[label][rid][m],self.ai[rid][m]) for label in labels for rid in obs if ratings[label][rid][m] is not None and self.ai[rid][m] is not None]
                scores.append({'system':system,'metric':m,'human_pct':50*sum(hv)/len(hv) if hv else None,'human_n':len(hv),'human_na':len(human)-len(hv),'ai_pct':50*sum(av)/len(av) if av else None,'ai_n':len(av),'ai_na':len(ai)-len(av),'paired_delta_pp':50*sum(h-a for h,a in paired)/len(paired) if paired else None,'paired_n':len(paired)})
        result.update(released=True,results={'agreement':agreement,'human_ai':human_ai,'scores':scores,'raters':len(labels),'method':'Linearly weighted Cohen kappa; complete unique blind cases, numeric pairs only; N/A applicability reported separately. Architecture scores = 50 x mean ordinal score, N/A excluded; descriptive only.'})
        return result


def agreement_stats(a,b,metric):
    ids=sorted(set(a)&set(b))
    pairs=[(a[r][metric],b[r][metric]) for r in ids]
    numeric=[(x,y) for x,y in pairs if x is not None and y is not None]
    n=len(numeric)
    cx=Counter(x for x,y in numeric); cy=Counter(y for x,y in numeric)
    observed=sum(abs(x-y) for x,y in numeric)/n if n else None
    expected=sum(abs(x-y)*cx[x]*cy[y] for x in range(3) for y in range(3))/(n*n) if n else None
    return {'shared_cases':len(ids),'numeric_pairs':n,'both_na':sum(x is None and y is None for x,y in pairs),
            'applicability_mismatch':sum((x is None)!=(y is None) for x,y in pairs),
            'exact_agreement_pct':100*sum(x==y for x,y in numeric)/n if n else None,
            'weighted_kappa':1-observed/expected if expected else None}
