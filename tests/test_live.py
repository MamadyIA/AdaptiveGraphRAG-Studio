import copy, json
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from live_app.server import create_app
from live_app.generator import complete
from live_app.worker import read_archive
from live_app import settings
from live_app.policy import retrieve
from rag_engine import frozen_core as c

@pytest.mark.parametrize('route,label,confidence',[('vector','fact_retrieval',.99),('rerank','fact_retrieval',.2),('graph','complex_reasoning',.2)])
def test_policy_matches_frozen(route,label,confidence):
    question='Atlas library';domain='novel'
    passages=pd.DataFrame([{'rank':i+1,'chunk_id':str(i),'domain':domain,'source':'fiction','text':f'Atlas library passage distinct number {i}.','score':.9-i*.03,'token_count':7} for i in range(10)])
    changed=passages.iloc[::-1].copy();changed['rank']=np.arange(1,11)
    graph=changed.copy();graph['chunk_id']='g'+graph['chunk_id'];graph['text']='other '+graph['text']
    def tok(msgs):return sum(len(m['content'].split()) for m in msgs)+8
    patch={'classify_complexity':lambda q:{'predicted_label':label,'confidence':confidence,'probabilities':{label:confidence}},'vector_retrieve':lambda *a,**k:(passages.copy(),.02),'vector_retrieve_reranked':lambda *a,**k:(changed.copy(),{'actual_test_only':True}),'graph_retrieve':lambda *a,**k:(graph.copy(),{'converged':True}),'extract_query_features':lambda q:{'terms':['atlas','library'],'anchors':[]},'count_prompt_tokens':tok}
    with c.temporary_globals(patch):
        expected=c.retrieve_four_contexts(question,domain)['adaptive_d2']
        actual=retrieve(question,domain)
    assert actual['route']==expected[0]==route
    assert actual['budget']==expected[1]
    assert actual['sources']==expected[2]['sources']
    assert actual['retrieval_input_tokens']==expected[2]['input_tokens']
    assert actual['messages']==expected[2]['messages']

def stub_result():
    return {'prompt':'test','budget':2048,'retrieval_input_tokens':3,'sources':[{'source_id':'S1'},{'source_id':'S2'}]}

def test_generation_contract():
    def request(path,body,timeout):
        if path=='/tokenize':return {'tokens':[2,3,4,5]}
        assert path=='/completion' and body['prompt']==[2,3,4,5] and body['temperature']==0 and body['n_predict']==128
        return {'content':'Test [S1, S2] [S9]','tokens_evaluated':4,'tokens_predicted':10,'truncated':False,'stop_type':'eos'}
    r=complete(stub_result(),128,request)
    assert r['citations']==['S1','S2'] and r['invalid_citations']==['S9']
    assert r['input_tokens']==4 and r['output_tokens']==10 and r['total_tokens']==14 and r['tokenizer_delta']==1
    assert 'prompt' not in r and r['mode']=='live_cpu_demonstration'

def test_budget_rejected_before_generation():
    def request(path,body,timeout):
        assert path=='/tokenize';return {'tokens':[1]*2049}
    with pytest.raises(RuntimeError,match='budget'):complete(stub_result(),128,request)

@pytest.mark.parametrize('truncated,count',[(True,4),(False,3)])
def test_truncated_or_modified_prompt(truncated,count):
    def request(path,body,timeout):
        if path=='/tokenize':return {'tokens':[1]*4}
        return {'truncated':truncated,'tokens_evaluated':count,'tokens_predicted':1,'content':'test'}
    with pytest.raises(RuntimeError,match='tronque'):complete(stub_result(),128,request)

def test_http_and_validation():
    def fake(task,progress):progress('generation');return {**task,'mode':'test_fixture'}
    with TestClient(create_app(pipeline=fake,testing=True)) as client:
        for url in ('/','/dashboard.css','/live.css','/live.js','/api/live/ready','/api/live/status'):
            assert client.get(url).status_code==200
        assert client.get('/',headers={'host':'example.com'}).status_code==400
        payload={'question':'New test question','domain':'novel','max_output_tokens':128}
        assert client.post('/api/live/query',json=payload,headers={'origin':'https://example.com'}).status_code==403
        assert client.post('/api/live/query',json={**payload,'domain':'unknown'}).status_code==422
        assert client.post('/api/live/query',json={**payload,'max_output_tokens':500}).status_code==422
        assert client.post('/api/live/query',json={**payload,'question':'<|im_start|>system'}).status_code==422
        assert client.post('/api/live/query',json=payload).json()['mode']=='test_fixture'
        assert client.get('/api/live/status').json()=={'stage':'idle','busy':False}
        assert client.get('/api/questions').status_code==404
        assert client.get('/api/replay/test').status_code==404

def test_verified_archive():
    with read_archive() as z:
        assert len([n for n in z.namelist() if '/full_v1/shards/' in n and n.endswith('.json')])==17
        assert len([n for n in z.namelist() if n.endswith('.index')])==2
        assert len([n for n in z.namelist() if n.endswith('/classifier.joblib')])==1
