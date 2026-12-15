from pathlib import Path
import json,sqlite3
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from graph_lab_app.routes import install_graph_lab,Lab
from graph_lab_app.protocol import flags,units
from graph_lab_app.pilot import validate
DATA=Path(__file__).resolve().parents[1]/'data'/'graph_lab_v1'
@pytest.fixture(scope='module')
def api():
    app=FastAPI();install_graph_lab(app,data_path=DATA);return TestClient(app)
def test_summary(api):
    r=api.get('/api/graph-lab/summary');assert r.status_code==200;s=r.json();assert s['integrity']['chunks']==4319;assert s['integrity']['offset_errors']==0;assert s['experiment']['observations']==400;assert s['experiment']['all_converged'];assert s['catalog']['nodes']['unit']==73644;assert s['catalog']['retained_claims']+s['catalog']['flagged_claims']==7939;assert len(s['retrieval'])==75;assert sum(t['nodes'] for t in s['topology'] if t['variant']=='G1')==108399;assert sum(t['simple_edges'] for t in s['topology'] if t['variant']=='G1')==241186
def test_provenance(api):
    rows=api.get('/api/graph-lab/chunks',params={'domain':'medical','limit':4}).json();assert len(rows)==4;assert all(r['domain']=='medical' for r in rows)
    for r in rows:
        c=api.get('/api/graph-lab/chunk/'+r['id']).json();assert ''.join(u['text'] for u in c['units'])==c['text']
        for a in c['claims']:assert a['evidence']==c['text'][a['start_char']:a['end_char']]
    assert api.get('/api/graph-lab/chunk/unknown').status_code==404
def test_audit(api):
    rows=api.get('/api/graph-lab/audit',params={'verdict':'I','limit':100}).json();assert len(rows)==46;assert all(r['verdict']=='I' for r in rows);assert sum(not r['active'] for r in rows)==17
    assert api.get('/api/graph-lab/audit',params={'limit':101}).status_code==422
def test_api_exports(api):
    assert api.get('/graph-lab').status_code==200;assert api.get('/graph-lab.js').status_code==200;assert api.get('/graph-lab.css').status_code==200;assert len(api.get('/api/graph-lab/results.csv').text.splitlines())==76
    pilot = api.get('/api/graph-lab/pilot')
    assert pilot.status_code == 200
    assert {'status', 'processed', 'candidates', 'target'} <= pilot.json().keys()
def test_readonly():
    with Lab(DATA).conn() as c:
        with pytest.raises(sqlite3.OperationalError):c.execute('DELETE FROM audit')
        assert c.execute('SELECT COUNT(*) FROM mentions').fetchone()[0]==274354
        assert c.execute('SELECT COUNT(*) FROM claims').fetchone()[0]==7939
        assert c.execute('SELECT COUNT(*) FROM links').fetchone()[0]==605848
        assert c.execute('SELECT COUNT(*) FROM links l JOIN nodes u ON u.id=l.u JOIN nodes v ON v.id=l.v WHERE u.source<>v.source OR u.domain<>v.domain').fetchone()[0]==0
        assert c.execute('SELECT COUNT(*) FROM links l JOIN nodes u ON u.id=l.u JOIN nodes v ON v.id=l.v WHERE (l.mask & u.mask)<>l.mask OR (l.mask & v.mask)<>l.mask').fetchone()[0]==0
def test_missing_results(tmp_path):
    app=FastAPI();install_graph_lab(app,data_path=tmp_path / 'lab')
    client = TestClient(app)
    assert client.get('/api/graph-lab/summary').status_code == 503
    assert client.get('/api/graph-lab/g5/summary').status_code == 503
    assert 'intégrité' in client.get('/graph-lab-spacy').text
    assert client.get('/api/graph-lab/pilot').json()['status'] == 'not_run'
def test_rules():
    assert 'negation' in flags('It is not effective.');assert 'condition' in flags('if the disease recurs');assert not flags('The patient received treatment.')
def test_candidate_validation():
    t='Alice saw Bob.';a={'subject':'Alice','predicate':'saw','object':'Bob','relation_type':'social','modality':'asserted','evidence':t};ok,bad=validate(json.dumps([a]),t);assert len(ok)==1 and not bad;assert ok[0]['start_char']==0;assert ok[0]['end_char']==len(t);assert ok[0]['validation']=='exact_evidence_only_not_semantic';a['evidence']='invented';ok,bad=validate(json.dumps([a]),t);assert not ok and len(bad)==1
