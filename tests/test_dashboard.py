import json
import os
from itertools import product
from pathlib import Path
import numpy as np
import pytest
from fastapi.testclient import TestClient
from dashboard_app.server import create_app
from dashboard_app.analytics import METRICS
from rag_engine.resources import ResourceStore
from rag_engine.config import SYSTEMS,LABELS
from eval_app.server import create_app as create_eval_app

@pytest.fixture(scope='module')
def store():
    return ResourceStore(os.environ['STUDIO_RESOURCES'])

@pytest.fixture(scope='module')
def client(store):
    with TestClient(create_app(store=store,testing=True)) as c:
        yield c

def test_assets_and_headers(client):
    for url in ('/','/dashboard.js','/dashboard.css'):
        r=client.get(url)
        assert r.status_code==200
        assert r.headers['cache-control']=='no-store'
        assert "script-src 'self'" in r.headers['content-security-policy']
    assert client.get('/docs').status_code==200
    assert client.get('/',headers={'host':'public.example'}).status_code==400

def test_overview_aggregate_only(client,store):
    d=client.get('/api/dashboard/overview').json()
    assert d['audit']['questions']==80 and d['audit']['blind_cases']==66
    assert d['semantic']==store.summaries['semantic']
    assert d['classification']==store.summaries['classification_validation']
    assert d['pilot']==store.summaries['pilot_systems']
    assert not d['semantic_metadata']['independent_human_validation']
    assert d['d2_config']['budgets']['fact_retrieval']==2048
    raw=json.dumps(d)
    for uid in store.reserved_uids: assert uid not in raw
    for rid in store._blind: assert rid not in raw
    for forbidden in ('"question"','"candidate_answer"','"reference_answer"','"review_id"','"private_mapping"'):
        assert forbidden not in raw

@pytest.mark.parametrize('domain,label',list(product([None,'novel','medical'],[None,*LABELS])))
def test_scopes(client,store,domain,label):
    r=client.get('/api/dashboard/scope',params={k:v for k,v in [('domain',domain),('label',label)] if v is not None})
    assert r.status_code==200
    d=r.json();uids=[u for u,q in store.questions.items() if (not domain or q['domain']==domain) and (not label or q['label']==label)]
    n=len(uids)
    assert d['scope']['questions']==n and d['scope']['observations']==6*n
    jobs = {store.generations[uid, arm]['job_id']: store.generations[uid, arm]['generation_time_s_unique_job']
            for uid in uids for arm in SYSTEMS}
    assert d['generation_jobs'] == {'n': len(jobs), 'latency_n': len(jobs),
                                   'latency_median_s': pytest.approx(np.median(list(jobs.values())))}
    assert sum(row['count'] for row in d['routing'])==n
    assert [row['system'] for row in d['systems']]==SYSTEMS
    for row in d['systems']:
        assert row['questions']==n
        for key,scale in METRICS.items():
            assert row[key]==pytest.approx(np.mean([store.generations[u,row['system']][key] for u in uids])*scale)
    assert len(d['paired'])==30
    for row in d['paired']:
        assert row['n']==n and row['higher']+row['equal']+row['lower']==n
        assert row['ci_low']<=row['ci_high']
    assert not any(uid in r.text for uid in uids)

def test_archived_global_reproduced(client,store):
    d=client.get('/api/dashboard/scope').json();got={r['system']:r for r in d['systems']}
    for archived in store.summaries['generation']['global']:
        for k,scale in METRICS.items():
            if k in archived: assert got[archived['system']][k]==pytest.approx(archived[k]*scale)
    row=next(r for r in d['paired'] if r['metric']=='total_tokens' and r['baseline']=='vector')
    assert row['delta']==pytest.approx(-492.2125)
    assert row['reduction_pct']==pytest.approx(11.994395284728675)
    assert row['ci_low']==pytest.approx(-565.6)
    assert row['ci_high']==pytest.approx(-422.5478125)
    assert client.get('/api/dashboard/scope').json()==d

def test_invalid_filters(client):
    assert client.get('/api/dashboard/scope?domain=unknown').status_code==422
    assert client.get('/api/dashboard/scope?label=unknown').status_code==422

def test_separation(client,store,tmp_path):
    assert client.get('/api/questions').json()['count']==64
    for uid in store.reserved_uids:
        assert client.get('/api/replay/'+uid).status_code==404
        assert client.get('/api/graph/'+uid).status_code==404
    for path in ('/api/annotations','/api/private_mapping','/api/cases/next','/data/AdaptiveGraphRAG_Studio_Resources.zip'):
        assert client.get(path).status_code==404
    with TestClient(create_eval_app(store=store,db_path=tmp_path/'isolated.sqlite3',testing=True)) as e:
        for path in ('/api/dashboard/overview','/api/dashboard/scope','/dashboard.js','/api/experiments'):
            assert e.get(path).status_code==404
        assert e.get('/api/cases/next').status_code==401
