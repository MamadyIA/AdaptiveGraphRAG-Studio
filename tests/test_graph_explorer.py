import os
import json
from collections import Counter
from itertools import product
import pytest
from fastapi.testclient import TestClient
from dashboard_app.server import create_app
from eval_app.server import create_app as create_eval_app
from graph_explorer_app.routes import build_explorer
from rag_engine.resources import ResourceStore
from rag_engine.config import SYSTEMS, GRAPH_RETRIEVAL_CONFIG
from rag_engine import frozen_core as core

@pytest.fixture(scope='module')
def store():
    return ResourceStore(os.environ['STUDIO_RESOURCES'])

@pytest.fixture(scope='module')
def client(store):
    with TestClient(create_app(store=store, testing=True)) as c:
        yield c

def test_assets_and_navigation(client):
    for path in ('/graph-explorer', '/graph-explorer.js', '/graph-explorer.css'):
        r=client.get(path)
        assert r.status_code==200
        assert r.headers['Cache-Control']=='no-store'
        assert "script-src 'self'" in r.headers['Content-Security-Policy']
    assert 'href="/graph-explorer"' in client.get('/').text
    assert 'href="/graph-explorer"' in client.get('/playground').text
    assert 'Explorer ce contexte dans le graphe' in client.get('/playground.js').text
    assert client.get('/graph-explorer',headers={'Host':'external.example'}).status_code==400

def edge_multiset(rows):
    return Counter(json.dumps({k:v for k,v in row.items() if k!='id'},sort_keys=True) for row in rows)

def test_all_384_contexts_exact(client,store):
    for uid,system in product(sorted(store.public_uids),SYSTEMS):
        r=client.get('/api/graph-explorer/'+uid,params={'system':system})
        assert r.status_code==200
        d=r.json()
        assert d['mode']=='archived_selected_passage_subgraph'
        assert d['question']['uid']==uid and d['system']==system
        assert d['route']==store.generations[uid,system]['route']
        assert d['input_budget']==store.generations[uid,system]['input_budget']
        assert not d['provenance']['ppr_scores_available'] and not d['provenance']['live_retrieval']
        assert d['provenance']['retrieval_parameters']==GRAPH_RETRIEVAL_CONFIG
        assert d['provenance']['relation_validation']=='syntactic_candidate_not_verified_fact'
        assert d['stats']['full_graph']==store.graph_stats
        src=store.contexts[uid,system]['sources']
        assert [{k:v for k,v in s.items() if k!='selected_by'} for s in d['sources']]==src
        by_chunk={s['chunk_id']:s for s in d['sources']}
        ns={n['id']:n for n in d['nodes']}
        assert len(ns)==len(d['nodes']) and all(n['domain']==d['question']['domain'] for n in ns.values())
        assert {n['chunk_id'] for n in ns.values() if n['kind']=='chunk'}==set(by_chunk)
        assert sum(n['kind']=='entity' for n in d['nodes'])==d['stats']['visible']['entities']<=25
        assert len(d['edges'])==d['stats']['visible']['mentions']+d['stats']['visible']['syntactic_relations']
        for s in d['sources']:
            assert s['selected_by']==[k for k in SYSTEMS if s['chunk_id'] in {x['chunk_id'] for x in store.contexts[uid,k]['sources']}]
        assert d['stats']['shared_with_vector']==sum('vector' in s['selected_by'] for s in d['sources'])
        assert d['stats']['unique_vs_vector']==sum('vector' not in s['selected_by'] for s in d['sources'])
        original=core.build_light_graph([store.records[s['chunk_id']] for s in src])
        counts=Counter(x['kind'] for _,_,x in original.edges(data=True))
        assert d['stats']['context']['mentions']==counts['mention']
        assert d['stats']['context']['syntactic_relations']==counts['syntactic_relation']
        assert d['stats']['context']['entities']==sum(x['kind']=='entity' for _,x in original.nodes(data=True))
        for n in d['nodes']:
            assert all(n[k]==v for k,v in original.nodes[n['id']].items())
        old=store.subgraph(uid,system,25)
        assert {n['id'] for n in old['nodes']}==set(ns)
        assert edge_multiset(d['edges'])==edge_multiset(old['edges'])
        for e in d['edges']:
            assert e['from'] in ns and e['to'] in ns
            assert by_chunk[e['chunk_id']]['text'][e['start_char']:e['end_char']]==e['evidence']
        assert 'review_id' not in r.text and 'private_mapping' not in r.text

def test_relation_priority_and_bounds(client,store):
    uid=store.list_questions()[0]['uid']
    a=build_explorer(store,uid,selection='shared')
    b=build_explorer(store,uid,selection='relations')
    assert b['stats']['visible']['syntactic_relations']>a['stats']['visible']['syntactic_relations']
    assert b['stats']['context']==a['stats']['context'] and b['sources']==a['sources']
    for limit in (1,15,100):
        d=client.get('/api/graph-explorer/'+uid,params={'max_entities':limit,'selection':'relations'}).json()
        assert d==build_explorer(store,uid,max_entities=limit,selection='relations')
        assert d['stats']['visible']['entities']<=limit
        src={s['chunk_id']:s['text'] for s in d['sources']}
        graph=core.build_light_graph([store.records[k] for k in src])
        selected={n['id'] for n in d['nodes']}
        old=[{'id':f'e{i}','from':u,'to':v,**dict(x)} for i,(u,v,x) in enumerate(graph.subgraph(selected).edges(data=True))]
        assert edge_multiset(d['edges'])==edge_multiset(old)
        assert all(src[e['chunk_id']][e['start_char']:e['end_char']]==e['evidence'] for e in d['edges'])
    for params in ({'max_entities':0},{'max_entities':101},{'system':'unknown'},{'selection':'unknown'}):
        assert client.get('/api/graph-explorer/'+uid,params=params).status_code==422

def test_reserved_and_evaluator_isolated(client,store,tmp_path):
    for uid in store.reserved_uids:
        for selection in ('shared','relations'):
            r=client.get('/api/graph-explorer/'+uid,params={'selection':selection})
            assert r.status_code==404 and uid not in r.text
    assert client.get('/api/graph-explorer/not-present').status_code==404
    for endpoint in ('/api/private_mapping','/api/annotations','/data/AdaptiveGraphRAG_Studio_Resources.zip'):
        assert client.get(endpoint).status_code==404
    with TestClient(create_eval_app(store=store,db_path=tmp_path/'isolated.sqlite3',testing=True)) as e:
        for endpoint in ('/graph-explorer','/graph-explorer.js','/graph-explorer.css','/api/graph-explorer/'+next(iter(store.public_uids))):
            assert e.get(endpoint).status_code==404
        assert e.get('/api/cases/next').status_code==401
