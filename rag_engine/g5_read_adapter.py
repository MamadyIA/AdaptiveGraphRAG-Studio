"""Offline, read-only bridge from sealed G5 research artifacts to GraphIndex."""

from contextlib import closing
from hashlib import file_digest, sha256
import json
from pathlib import Path
import sqlite3

import numpy as np

from .config import BASE
from .et25_archive import SCI002_SHA256, _arrays, _verified_zip
from .network_exploration import Evidence, Incidence, build_index


BASE_HASH = '65851378c79c53a509c83269cf917595d8f9e2a7849a850718e6a89dbb265753'
G5_HASH = '22d4d4b4b17a6029bc85d4953ff2ece714db6d0581ec5d6bb768854f8906dd1c'


def _digest(path):
    with path.open('rb') as handle:
        return file_digest(handle, 'sha256').hexdigest()


def _connect(path):
    return closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro&immutable=1', uri=True))


def _verified_paths(base, g5):
    for path, expected in ((base, BASE_HASH), (g5, G5_HASH)):
        if any(path.with_name(path.name+suffix).exists() for suffix in ('-wal', '-journal')) or _digest(path) != expected:
            raise ValueError(f'Unverified or active graph database: {path.name}')


def _span(text, lo, hi, literal=None):
    if not 0 <= lo < hi <= len(text) or (literal is not None and text[lo:hi] != literal):
        raise ValueError('Graph source offsets fail verification')


def _polarity(flags):
    uncertain = {'ambiguous_negation_scope', 'negation', 'conditional', 'reported', 'uncertainty', 'modal_auxiliary'}
    if set(flags) & uncertain:
        return None
    return False if 'local_negation' in flags else True


def load_g5(catalog, *, base: Path, g5: Path, sci002: Path):
    """Verify one domain and materialize its typed adjacency before any request."""
    if catalog.domain not in ('novel', 'medical') or catalog.corpus_version != BASE['dataset_revision']:
        raise ValueError('Unsupported G5 corpus coordinates')
    base, g5, sci002 = map(Path, (base, g5, sci002))
    _verified_paths(base, g5)
    member = f'prive/entrees/{catalog.domain}.npz'
    with _verified_zip(sci002, SCI002_SHA256) as archive:
        if sha256(archive.read(member)).hexdigest() != catalog.graph_version:
            raise ValueError('G5 graph version does not match ET25')
        coordinates = _arrays(archive, member, ('passages', 'kind_passage', 'node_doc', 'mention_src', 'mention_dst', 'g5_pairs'))
    domain = (catalog.domain,)
    with _connect(base) as db, _connect(g5) as enriched:
        nodes = db.execute("SELECT id,kind,source FROM nodes WHERE domain=? AND (mask & 2)!=0 AND kind!='document' ORDER BY id", domain).fetchall()
        positions = {gid: i for i, (gid, _, _) in enumerate(nodes)}
        docs = {str(i): doc for i, (_, _, doc) in enumerate(nodes)}
        document_indices = {d: i for i, d in enumerate(sorted(set(docs.values())))}
        kinds = {str(i): kind for i, (_, kind, _) in enumerate(nodes)}
        if (len(nodes) != catalog.node_count or not np.array_equal(coordinates['node_doc'], [document_indices[d] for d in docs.values()]) or
                not np.array_equal(coordinates['kind_passage'], [kind == 'chunk' for kind in kinds.values()])):
            raise ValueError('Sealed G5 domain node identity mismatch')
        passages = db.execute('SELECT id,node,source,start_char,end_char,token_count,text FROM chunks WHERE domain=? ORDER BY id', domain).fetchall()
        actual = [(pid, positions[node], doc, lo, hi, tokens) for pid, node, doc, lo, hi, tokens, _ in passages]
        expected = [(p.passage_id, p.node, p.document, p.start, p.end, p.tokens) for p in catalog.passages]
        if actual != expected or not np.array_equal(coordinates['passages'], [p.node for p in catalog.passages]):
            raise ValueError('G5 passage IDs or text coordinates do not match ET25')
        by_passage = {row[0]: row for row in passages}
        edges, mention_pairs, relation_pairs = [], set(), set()
        for row, pid, entity, lo, hi in db.execute('SELECT m.rowid,m.chunk_id,m.entity,m.start_char,m.end_char FROM mentions m JOIN chunks c ON c.id=m.chunk_id WHERE c.domain=?', domain):
            _, node, doc, start, end, _, text = by_passage[pid]
            u, v = str(positions[entity]), str(positions[node])
            if kinds[u] != 'entity' or docs[u] != doc or len(text) != end - start:
                raise ValueError('Mention identity does not match source passage')
            _span(text, lo, hi)
            evidence = Evidence(pid, lo, hi, f'lab.sqlite:mentions:{row}')
            edges.extend((Incidence(f'm{row}:f', u, v, 'mention', evidence), Incidence(f'm{row}:r', v, u, 'mention', evidence)))
            mention_pairs.add(tuple(sorted((int(u), int(v)))))
        sql = ('SELECT id,chunk_id,source,subject,object,predicate,evidence,start_char,end_char,'
               'subject_start,subject_end,subject_text,object_start,object_end,object_text,qualifiers FROM relations WHERE domain=?')
        for row, pid, doc, subject, obj, predicate, literal, lo, hi, sl, sh, st, ol, oh, ot, qualifiers in enriched.execute(sql, domain):
            _, _, passage_doc, _, _, _, text = by_passage[pid]
            u, v = str(positions[subject]), str(positions[obj])
            if doc != passage_doc or docs[u] != doc or docs[v] != doc or kinds[u] != 'entity' or kinds[v] != 'entity':
                raise ValueError('Relation endpoint or document does not match its passage')
            for begin, end, value in ((lo, hi, literal), (sl, sh, st), (ol, oh, ot)):
                _span(text, begin, end, value)
            if u == v:  # The sealed simple G5 support excludes self relations.
                continue
            relation_pairs.add(tuple(sorted((int(u), int(v)))))
            flags = tuple(sorted(json.loads(qualifiers)))
            evidence = Evidence(pid, lo, hi, f'graph.sqlite:relations:{row}')
            edges.extend((Incidence(f'r{row}:f', u, v, 'relation', evidence, predicate, 'forward', _polarity(flags), flags),
                          Incidence(f'r{row}:r', v, u, 'relation', evidence, predicate, 'reverse', _polarity(flags), flags)))
    expected_mentions = {tuple(sorted(map(int, pair))) for pair in zip(coordinates['mention_src'], coordinates['mention_dst'])}
    if mention_pairs != expected_mentions or relation_pairs != {tuple(map(int, pair)) for pair in coordinates['g5_pairs']}:
        raise ValueError('G5 simple support differs from the sealed coordinate archive')
    _verified_paths(base, g5)
    return build_index(catalog, f'{BASE_HASH}/{G5_HASH}/{catalog.graph_version}', docs, edges)
