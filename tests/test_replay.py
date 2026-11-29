from pathlib import Path
import os
import json

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app, DEFAULT_BUNDLE
from rag_engine.resources import ResourceStore, IntegrityError
from rag_engine.config import SYSTEMS
from rag_engine import frozen_core as core

@pytest.fixture(scope='module')
def store():
    path=Path(os.environ.get('STUDIO_RESOURCES',str(DEFAULT_BUNDLE)))
    if not path.is_file():
        pytest.fail('Set STUDIO_RESOURCES to the original verified resource ZIP')
    return ResourceStore(path)

@pytest.fixture(scope='module')
def client(store):
    with TestClient(create_app(store=store,testing=True)) as c:
        yield c

def test_frozen_inventory(store):
    audit=store.audit()
    assert audit['questions']==80 and audit['contexts']==audit['generations']==480
    assert audit['unique_generations']==343 and audit['blind_cases']==66
    assert audit['graph']['nodes']==108399 and audit['graph']['edges']==282293
    assert audit['graph_offsets_verified_chunks']==724

def test_replay_exact_all_available(store):
    for question in store.list_questions():
        uid=question['uid']; replay=store.replay(uid)
        assert replay['mode']=='archived_replay'
        assert replay['classification_probabilities'] is None and replay['risk_signals'] is None
        assert [x['system'] for x in replay['systems']]==SYSTEMS
        for row in replay['systems']:
            key=(uid,row['system'])
            assert row['answer']==store.generations[key]['answer']
            assert row['sources']==store.contexts[key]['sources']
            assert row['input_tokens']+row['output_tokens']==row['total_tokens']
            assert row['input_tokens']<=row['input_budget']

def test_graph_original_provenance(store):
    for domain in ('novel','medical'):
        uid=store.list_questions(domain=domain)[0]['uid']
        for system in SYSTEMS:
            view=store.subgraph(uid,system,max_entities=25)
            sources={s['chunk_id']:s['text'] for s in store.contexts[(uid,system)]['sources']}
            nodes={n['id']:n for n in view['nodes']}
            assert view['shown_entities']<=25
            assert len([n for n in nodes.values() if n['kind']=='chunk'])==len(sources)
            assert all(n['domain']==domain for n in nodes.values())
            for edge in view['edges']:
                assert edge['from'] in nodes and edge['to'] in nodes
                assert edge['kind'] in ('mention','syntactic_relation')
                assert sources[edge['chunk_id']][edge['start_char']:edge['end_char']]==edge['evidence']

def test_full_graph_rebuilt(store):
    assert store.verify_full_graph()=={'nodes':108399,'edges':282293,'weak_components':21}

def test_http_health(client):
    r=client.get('/api/health')
    assert r.status_code==200
    assert r.json()['audit']['replay_questions']==64
    assert r.json()['live'] is False

def test_http_questions(client,store):
    response=client.get('/api/questions')
    assert response.status_code==200
    q=response.json()
    assert q['count']==64
    assert {x['uid'] for x in q['questions']}==store.public_uids
    for domain in ('medical','novel'):
        filtered=client.get('/api/questions',params={'domain':domain,'label':'fact_retrieval'}).json()['questions']
        assert len(filtered)==8
        assert all(x['domain']==domain and x['label']=='fact_retrieval' for x in filtered)
    assert client.get('/api/questions?domain=unknown').status_code==422

def test_http_replay_and_graph(client,store):
    uid=store.list_questions()[0]['uid']
    r=client.get('/api/replay/'+uid)
    assert r.status_code==200
    assert r.json()==store.replay(uid)
    g=client.get('/api/graph/'+uid,params={'system':'adaptive_d2','max_entities':15})
    assert g.status_code==200
    assert g.json()==store.subgraph(uid,'adaptive_d2',15)
    assert client.get('/api/graph/'+uid+'?max_entities=101').status_code==422
    assert client.get('/api/graph/'+uid+'?system=unknown').status_code==422

def test_reserved_questions_not_exposed(client,store):
    for uid in store.reserved_uids:
        assert client.get('/api/replay/'+uid).status_code==404
        assert client.get('/api/graph/'+uid).status_code==404
    assert client.get('/api/replay/unknown').status_code==404
    assert client.get('/api/graph/unknown').status_code==404
    for route in ('/data','/api/private_mapping','/api/annotations','/api/evaluators','/api/blind'):
        assert client.get(route).status_code==404

def test_summary_scope_and_values(client):
    response=client.get('/api/experiments')
    assert response.status_code==200
    d=response.json()
    by={x['system']:x for x in d['generation']['global']}
    assert by['adaptive_d2']['total_tokens']==pytest.approx(3611.475)
    assert by['vector']['total_tokens']==pytest.approx(4103.6875)
    assert all(x['questions']==80 for x in by.values())
    assert d['semantic_metadata']['questions']==16
    assert d['semantic_metadata']['independent_human_validation'] is False
    sem={x['system']:x for x in d['semantic']['global']}
    assert sem['adaptive_d2']['correctness']==62.5
    assert sem['adaptive_d2']['citation_correctness_n']==12
    # No individual review mapping or candidate answer in aggregate response.
    assert 'private_mapping' not in response.text and 'review_id' not in response.text

def test_trusted_host(client):
    assert client.get('/api/health',headers={'Host':'external.example'}).status_code==400

def test_tampered_bundle(tmp_path):
    path=tmp_path/'wrong.zip'; path.write_bytes(b'not a valid resource bundle')
    with pytest.raises(IntegrityError,match='SHA-256'):
        ResourceStore(path)

def test_original_pagerank_small():
    import numpy as np
    from scipy.sparse import csr_matrix
    index={'transition':csr_matrix([[0.,1.],[1.,0.]]),'dangling':np.array([False,False])}
    scores,metrics=core.personalized_pagerank(index,np.array([1.,0.]))
    assert metrics['converged'] and np.isclose(scores.sum(),1)
    assert scores[0]==pytest.approx(1/1.85,abs=1e-6)
