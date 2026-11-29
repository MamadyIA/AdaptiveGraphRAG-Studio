import os
from pathlib import Path
import json
import sqlite3
import pytest
from fastapi.testclient import TestClient
from rag_engine.resources import ResourceStore
from eval_app.server import create_app,load_resources,COOKIE,DEFAULT_BUNDLE
from eval_app.db import EvaluationDB,Conflict

@pytest.fixture(scope='module')
def store():
    return ResourceStore(os.getenv('STUDIO_RESOURCES',str(DEFAULT_BUNDLE)))

@pytest.fixture
def setup(store,tmp_path):
    cases,hash_,_=load_resources(store=store)
    path=tmp_path/'test.sqlite'
    db=EvaluationDB(path,hash_,cases)
    a=db.create_evaluator('TEST-001'); b=db.create_evaluator('TEST-002')
    with TestClient(create_app(store=store,db_path=path,testing=True)) as client:
        yield client,db,a,b,cases


def login(client,code,consent=True):
    assert client.post('/api/login',json={'code':code}).status_code==200
    if consent: assert client.post('/api/consent',json={'accept':True}).status_code==200


def current(client):
    res=client.get('/api/cases/next'); assert res.status_code==200
    return res.json()


def annotation(case,score=1):
    return {'review_id':case['review_id'],'scores':{'correctness':score,'faithfulness':score,'evidence_sufficiency':score,'citation_correctness':score if case['payload']['bracketed_citations'] else None},'comments':'test only'}


def test_access_isolation(setup):
    c,db,a,b,cases=setup
    for url in ('/','/app.js','/style.css'): assert c.get(url).status_code==200
    for url in ('/api/session','/api/cases/next','/api/rubrics'): assert c.get(url).status_code==401
    for url in ('/api/experiments','/api/questions','/api/graph/medical:1','/api/replay/medical:1','/data/AdaptiveGraphRAG_Studio_Resources.zip','/api/private_mapping','/openapi.json','/docs','/api/annotations','/api/admin'):
        assert c.get(url).status_code in (404,405)
    assert c.get('/',headers={'Host':'external.example'}).status_code==400
    assert c.post('/api/login',json={'code':a},headers={'Origin':'https://external.example'}).status_code==403
    assert c.post('/api/login',json={'code':'x'*32}).status_code==401
    login(c,a,False)
    assert c.get('/api/cases/next').status_code==403
    assert c.post('/api/consent',json={'accept':False}).status_code==400
    assert c.post('/api/consent',json={'accept':True}).status_code==200
    payload=current(c)['case']['payload']
    assert payload==cases[current(c)['case']['review_id']]
    assert set(payload)=={'task_type','question','reference_answer','reference_evidence','retrieved_passages','candidate_answer','bracketed_citations'}
    assert set(current(c)['case'])=={'review_id','position','payload'}
    assert set(c.get('/api/session').json())=={'evaluator_code','consented','consent_version','completed','total','remaining'}
    assert c.get('/api/cases/next').headers['cache-control']=='no-store'


def test_validation_and_resume(setup):
    c,db,a,b,cases=setup; login(c,a)
    first=current(c)['case']; valid=annotation(first)
    assert c.get('/api/session').json()['completed']==0
    for val in (-1,3,True,'2',None):
        invalid=json.loads(json.dumps(valid));invalid['scores']['correctness']=val
        assert c.post('/api/annotations',json=invalid).status_code==422
    invalid=json.loads(json.dumps(valid));invalid['scores']['citation_correctness']=None if first['payload']['bracketed_citations'] else 2
    assert c.post('/api/annotations',json=invalid).status_code==422
    invalid=json.loads(json.dumps(valid));invalid['system']='adaptive_d2'
    assert c.post('/api/annotations',json=invalid).status_code==422
    other=next(rid for rid in cases if rid!=first['review_id'])
    assert c.post('/api/annotations',json=annotation({'review_id':other,'payload':cases[other]})).status_code==409
    assert c.post('/api/annotations',json=valid).json()['created'] is True
    assert c.post('/api/annotations',json=valid).json()['created'] is False
    changed=json.loads(json.dumps(valid));changed['scores']['correctness']=2
    assert c.post('/api/annotations',json=changed).status_code==409
    second=current(c)['case'];assert second['position']==2
    token=c.cookies.get(COOKIE)
    assert c.post('/api/logout',json={}).status_code==200
    c.cookies.set(COOKIE,token)
    assert c.get('/api/session').status_code==401
    c.cookies.clear()
    login(c,b)
    assert c.get('/api/session').json()['completed']==0
    c.post('/api/logout',json={});login(c,a)
    assert current(c)['case']==second
    assert c.get('/api/session').json()['completed']==1
    assert db.export()['annotations'][0]['review_id']==first['review_id']


def test_complete_and_export(setup):
    c,db,a,b,cases=setup
    all_seen=[]
    for code in (a,b):
        login(c,code);seen=set()
        for i in range(66):
            item=current(c)
            assert item['completed']==i
            case=item['case'];assert case['position']==i+1 and case['review_id'] not in seen
            seen.add(case['review_id'])
            body=annotation(case);body['scores']['faithfulness']=None
            assert c.post('/api/annotations',json=body).status_code==200
        assert seen==set(cases)
        assert current(c)=={'case':None,'completed':66,'total':66,'remaining':0}
        all_seen.append(seen);c.post('/api/logout',json={})
    out=db.export();assert len(out['annotations'])==132 and len(out['assignments'])==132
    assert all(x['completed']==66 and x['consent_version']=='study-v1' for x in out['participants'])
    assert all(set(row)=={'evaluator_code','review_id','position','correctness','faithfulness','evidence_sufficiency','citation_correctness','comments','submitted_at'} for row in out['annotations'])
    assert not any(k in json.dumps(out) for k in ('code_hash','token_hash','private_mapping','adaptive_d2'))


def test_db_sample_protection(setup):
    c,db,a,b,cases=setup
    with pytest.raises(ValueError,match='different evaluation'):
        EvaluationDB(db.path,'wrong',cases)
    with pytest.raises(sqlite3.IntegrityError):db.create_evaluator('TEST-001')
    with db.connection() as con:
        assert a not in [r[0] for r in con.execute('SELECT code_hash FROM evaluators')]
