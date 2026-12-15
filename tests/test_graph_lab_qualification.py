"""Verification and export regressions for AGR-STUDIO-UX-001-R1."""

import csv
from hashlib import sha256
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path
import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from graph_lab_app import comparison, enriched_web, spacy_enriched
from graph_lab_app.routes import install_graph_lab

DATA = Path(__file__).resolve().parents[1] / 'data'
BASE_DB = 'lab.sqlite'
G5_DB = 'graph.sqlite'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')


def sign(folder, name, update):
    summary_file = folder / 'summary.json'
    summary = json.loads(summary_file.read_text(encoding='utf-8'))
    update(summary)
    write_json(summary_file, summary)
    manifest_file = folder / 'manifest.json'
    manifest = json.loads(manifest_file.read_text(encoding='utf-8'))
    manifest['files'].update({item: digest(folder / item) for item in ('summary.json', name)})
    write_json(manifest_file, manifest)


@pytest.fixture
def graph_files(tmp_path, monkeypatch):
    base, g5 = (tmp_path / name for name in ('graph_lab_v1', 'graph_lab_spacy_v1'))
    for folder in (base, g5):
        folder.mkdir()
        for name in ('manifest.json', 'summary.json'):
            (folder / name).write_bytes((DATA / folder.name / name).read_bytes())
    with sqlite3.connect(base / BASE_DB) as database:
        database.execute('CREATE TABLE chunks(id TEXT, domain TEXT, source TEXT, text TEXT)')
        database.execute('INSERT INTO chunks VALUES (?, ?, ?, ?)', ('sample', 'novel', 'demo', 'A and B.'))
        database.row_factory = sqlite3.Row
        corpus, _ = spacy_enriched.corpus_fingerprint(database)
    with sqlite3.connect(g5 / G5_DB) as database:
        database.execute('''CREATE TABLE relations(id INTEGER PRIMARY KEY, chunk_id TEXT, domain TEXT, source TEXT,
                        subject_text TEXT, object_text TEXT, predicate TEXT, rule TEXT, evidence TEXT, qualifiers TEXT)''')
        database.executemany('INSERT INTO relations VALUES(?,?,?,?,?,?,?,?,?,?)', (
            (1,'sample','novel','demo','A','B','meet','other_rule','A meets B.','{}'),
            (2,'sample','medical','demo','C','D','meet','domain_rule','C meets D.','{}'),
            (3,'sample','medical','demo','E','D','meet','domain_rule','E meets D.','{}'),
        ))
    monkeypatch.setattr(comparison, 'CORPUS_SHA', corpus)
    monkeypatch.setattr(enriched_web, 'CORPUS_SHA', corpus)
    sign(base, BASE_DB, lambda data: None)
    sign(g5, G5_DB, lambda data: data.update(
        source_graph_sha256=digest(base / BASE_DB), corpus_sha256=corpus,
        new_relations={'novel':1, 'medical':2}, rule_counts={'other_rule':1,'domain_rule':2},
    ))
    app = FastAPI()
    install_graph_lab(app, data_path=base)
    return base, g5, TestClient(app)


SUMMARY = '/api/graph-lab/g5/summary'
HISTORICAL = '/api/graph-lab/summary'
RETRIEVAL = '/api/graph-lab/export/retrieval.csv'
TOPOLOGY = '/api/graph-lab/export/topology.csv'


def test_qualified_provenance_and_cache(graph_files, monkeypatch):
    _, _, client = graph_files
    calls = []
    original = comparison.corpus_fingerprint

    def counted(database):
        calls.append(None)
        return original(database)

    monkeypatch.setattr(comparison, 'corpus_fingerprint', counted)
    assert client.get(SUMMARY).status_code == 200
    assert client.get(RETRIEVAL).status_code == 200
    assert client.get(SUMMARY).status_code == 200
    assert len(calls) == 1


@pytest.mark.parametrize('change,in_catalog', [
    ('missing_g5', False), ('invalid_g5_manifest', False), ('changed_g5_database', False),
    ('changed_base_database', True), ('missing_base', True), ('invalid_base_manifest', True),
    ('incompatible_corpus', False), ('incompatible_protocol', True),
    ('different_source_same_g1', True), ('different_g1_retrieval', True), ('different_g1_topology', True),
])
def test_incompatible_inputs_fail_closed_after_warm_cache(graph_files, change, in_catalog):
    base, g5, client = graph_files
    assert client.get(SUMMARY).status_code == 200
    if change == 'missing_g5':
        (g5 / 'manifest.json').unlink()
    elif change == 'missing_base':
        (base / 'manifest.json').unlink()
    elif change in ('invalid_g5_manifest','invalid_base_manifest'):
        (g5 if 'g5' in change else base).joinpath('manifest.json').write_bytes(b'{')
    elif change in ('changed_g5_database','changed_base_database'):
        path = g5 / G5_DB if 'g5' in change else base / BASE_DB
        with path.open('ab') as database:
            database.write(b'changed')
    else:
        def update(data):
            if change == 'incompatible_corpus':
                data['corpus_sha256'] = 'a' * 64
            elif change == 'incompatible_protocol':
                data['protocol'] = 'Incompatible'
            elif change == 'different_source_same_g1':
                data['source_graph_sha256'] = 'b' * 64
            elif change == 'different_g1_retrieval':
                next(row for row in data['retrieval'] if row['variant'] == 'G1')['overlap'] -= 0.00001
            elif change == 'different_g1_topology':
                next(row for row in data['topology'] if row['variant'] == 'G1')['components'] += 1
        sign(g5, G5_DB, update)

    response = client.get(SUMMARY)
    assert response.status_code == 503
    for word, fragment in (
        ('source', 'Empreinte source G5'),
        ('protocol', 'Protocoles'),
        ('g1_retrieval', 'récupération de contrôle G1'),
        ('g1_topology', 'topologiques de contrôle G1'),
    ):
        if word in change:
            assert fragment in response.json()['detail']
    assert client.get(RETRIEVAL, params={'variant':'G5'}).status_code == 503
    assert client.get(TOPOLOGY, params={'variant':'G5'}).status_code == 503
    historical_ok = change not in ('changed_base_database', 'missing_base', 'invalid_base_manifest')
    assert (client.get(HISTORICAL).status_code == 200) == historical_ok
    assert (client.get(RETRIEVAL, params={'variant':'G1'}).status_code == 200) == historical_ok
    catalogue = client.get('/graph-lab-spacy').text
    assert ('Relations candidates et preuves' in catalogue) == in_catalog
    assert 'Topologie G1 et G5' not in catalogue


def test_same_length_summary_change_invalidates_verification(graph_files):
    _, g5, client = graph_files
    assert client.get(SUMMARY).status_code == 200
    path = g5 / 'summary.json'
    original = path.read_bytes()
    changed = original.replace(b'0.85', b'0.86', 1)
    assert len(changed) == len(original) and changed != original
    stamp = path.stat()
    path.write_bytes(changed)
    os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    assert client.get(SUMMARY).status_code == 503
    path.write_bytes(original)
    assert client.get(SUMMARY).status_code == 200


def csv_rows(response):
    assert response.status_code == 200
    assert response.headers['content-disposition'].startswith('attachment')
    return list(csv.DictReader(io.StringIO(response.text)))


def test_retrieval_exports_match_filtered_verified_rows(graph_files):
    base, g5, client = graph_files
    params = [('domain', 'medical'), ('label', 'fact_retrieval'), ('variant', 'G1'), ('variant', 'G5')]
    rows = csv_rows(client.get(RETRIEVAL, params=params))
    assert [row['variant'] for row in rows] == ['G1','G5']
    source = client.get(SUMMARY).json()
    expected = [row for row in source['retrieval'] if row['domain'] == 'medical' and row['label'] == 'fact_retrieval']
    for actual, verified in zip(rows, expected, strict=True):
        assert float(actual['overlap']) == verified['overlap']
        assert float(actual['mrr']) == verified['mrr']
        assert actual['source_graph_sha256'] == digest(base / BASE_DB)
    assert rows[1]['results_sha256'] == digest(g5 / 'summary.json')
    assert rows[1]['paired_delta_vs_G1'] == rows[1]['new_passages'] == ''
    assert not {'uid','chunk_id','question','mapping','evidence'} & rows[0].keys()
    assert len(csv_rows(client.get(RETRIEVAL))) == 6
    assert client.get(RETRIEVAL, params={'variant':'G6'}).status_code == 422


def test_topology_exports_distinguish_global_and_domain_robustness(graph_files):
    _, _, client = graph_files
    rows = csv_rows(client.get(TOPOLOGY, params=[('variant','G1'),('variant','G5')]))
    assert len(rows) == 6
    global_g1, global_g5, *_ = rows
    assert global_g1['domain'] == global_g5['domain'] == 'all'
    assert global_g1['pairs_retained_targeted_5pct'] == global_g5['pairs_retained_targeted_5pct'] == ''
    for global_row in (global_g1, global_g5):
        parts = [row for row in rows if row['domain'] != 'all' and row['variant'] == global_row['variant']]
        assert int(global_row['nodes']) == sum(int(row['nodes']) for row in parts)
        assert float(global_row['mean_degree']) == 2*int(global_row['simple_edges'])/int(global_row['nodes'])
    medical = csv_rows(client.get(TOPOLOGY, params=[('domain','medical'),('variant','G1'),('variant','G5')]))
    assert len(medical) == 2 and all(row['domain'] == 'medical' for row in medical)
    assert medical[0]['pairs_retained_targeted_5pct'] != ''
    assert medical[1]['pairs_retained_targeted_5pct'] == ''


def test_rule_counts_follow_domain_only(graph_files):
    _, _, client = graph_files

    class RuleTable(HTMLParser):
        def __init__(self, response):
            super().__init__()
            self.in_rules = False
            self.text = []
            self.feed(response.text)

        def handle_starttag(self, tag, attrs):
            if dict(attrs).get('aria-label') == 'Occurrences par règle':
                self.in_rules = True

        def handle_endtag(self, tag):
            if tag == 'table':
                self.in_rules = False

        def handle_data(self, data):
            if self.in_rules:
                self.text.append(data)

    response = client.get('/graph-lab-spacy', params={'domain':'medical','q':'no-match'})
    assert response.status_code == 200
    assert 'Aucune relation ne correspond' in response.text
    assert RuleTable(response).text[-2:] == ['domain_rule','2']
    assert 'other_rule' not in RuleTable(response).text
    all_rules = RuleTable(client.get('/graph-lab-spacy')).text
    assert all_rules[-4:] == ['domain_rule','2','other_rule','1']
