import os, json
import pytest
from fastapi.testclient import TestClient
from dashboard_app.server import create_app
from eval_app.server import create_app as evaluator_app
from rag_engine.resources import ResourceStore
from network_analysis_app.routes import verified_results,FILES

@pytest.fixture(scope='module')
def store():
    return ResourceStore(os.environ['STUDIO_RESOURCES'])

@pytest.fixture(scope='module')
def client(store):
    with TestClient(create_app(store=store,testing=True)) as c: yield c

def test_actual_graph_payload(client,store):
    response=client.get('/api/network-analysis');assert response.status_code==200
    data=response.json();s=data['summary'];g=s['raw'];assert g['nodes']==108399 and g['raw_edges']==282293 and g['weak_components']==21
    assert g['nodes']==store.audit()['graph']['nodes']
    assert len(s['topology'])==9 and len(data['communities'])==21 and len(data['robustness'])==24
    for x in s['pagerank']:
        assert x['uniform_status']['converged'] and x['personalized_status']['converged']
        assert x['personalized_seed_document_mass']==pytest.approx(1)
    assert sum(int(r['communities']) for r in data['communities'])==s['communities']['total_local_communities']

def test_blind_privacy(client,store):
    body=client.get('/api/network-analysis').text
    for uid in store.reserved_uids:assert uid not in body
    for rid in store._blind:assert rid not in body
    for bad in ['"question"','"candidate_answer"','"reference_answer"','"review_id"','"private_mapping"']:assert bad not in body
    assert client.get('/network-analysis/files/private_mapping.json').status_code==404
    assert client.get('/network-analysis/files/../routes.py').status_code==404

def test_pages_and_assets(client):
    for url in ['/','/playground','/graph-explorer','/network-analysis']:
        r=client.get(url);assert r.status_code==200 and '/network-analysis' in r.text
    for url in ['/network-analysis.js','/network-analysis.css']:
        r=client.get(url);assert r.status_code==200 and "script-src 'self'" in r.headers['content-security-policy']
    for name in FILES:assert client.get('/network-analysis/files/'+name).status_code==200
    assert client.get('/network-analysis',headers={'host':'public.example'}).status_code==400

def test_manifest_and_core_invariants():
    x=verified_results();s=x['summary'];g=s['raw'];a,b,r=(next(v for v in s['topology'] if v['layer']==k and v['scope']=='all') for k in ['full_simple','mentions','syntax_only'])
    assert a['edges']==b['edges']+r['edges'] and b['triangles']==0
    assert a['mean_degree']==pytest.approx(2*a['edges']/a['nodes'])
    assert sum(v['edges'] for v in s['topology'] if v['layer']=='full_simple' and v['scope']!='all')==a['edges']
    for pool in ['all','entity']:
        for st in ['degree_static','random']:
            rows=sorted((r for r in x['robustness'] if r['pool']==pool and r['strategy']==st),key=lambda r:float(r['removed_fraction']))
            vals=[float(r['connected_pair_retention']) for r in rows];assert vals[0]==1 and vals==sorted(vals,reverse=True)
    assert all(float(r['chunks_removed_mean'])==0 for r in x['robustness'] if r['pool']=='entity')
