import copy
import json
import os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from eval_app.db import EvaluationDB, METRICS
from eval_app.server import create_app as evaluator_app
from human_analysis_app.analysis import Study, agreement_stats
from human_analysis_app.server import create_app
from rag_engine.resources import ResourceStore

PASSWORD='synthetic-secret-password-123456789'
AUTH=('admin',PASSWORD)

@pytest.fixture(scope='module')
def store(): return ResourceStore(os.environ['STUDIO_RESOURCES'])

@pytest.fixture(scope='module')
def study(store): return Study(store)

@pytest.fixture
def sample(study,tmp_path):
    # Synthetic notes are written only in pytest's temporary directory.
    path=tmp_path/'evaluation.sqlite3'
    db=EvaluationDB(path,study.sample_hash,study.ids)
    for label in ('EVAL-001','EVAL-002'):
        db.create_evaluator(label)
    return db

def complete(db,study):
    for eid in (1,2):
        db.consent(eid)
        for i in range(66):
            rid=db.next_case(eid)['review_id']
            scores=dict(study.ai[rid]) if eid==1 else {m:(None if study.ai[rid][m] is None else (2-study.ai[rid][m])) for m in METRICS}
            db.submit(eid,rid,scores,'synthetic fixture only')
    return db.export()


def test_empty_and_auth(store,tmp_path):
    db=tmp_path/'evaluation.sqlite3'
    with TestClient(create_app(password=PASSWORD,db_path=db,store=store,testing=True)) as c:
        for url in ('/','/analysis.js','/analysis.css','/api/report','/api/export/json'):
            assert c.get(url).status_code==401
            assert c.get(url,auth=('admin','bad')).status_code==401
        assert c.get('/',auth=AUTH,headers={'Host':'external.example'}).status_code==400
        assert c.get('/',auth=AUTH).status_code==200
        assert c.get('/analysis.js',auth=AUTH).status_code==200
        assert c.get('/analysis.css',auth=AUTH).status_code==200
        r=c.get('/api/report',auth=AUTH); assert r.status_code==200
        assert r.headers['cache-control']=='no-store'
        d=r.json();assert d['progress']['participants']==0 and not d['released'] and d['results'] is None
        assert c.get('/api/export/json',auth=AUTH).status_code==409
        assert c.get('/docs',auth=AUTH).status_code==404
    assert not db.exists()


def test_live_progress_and_no_release(store,study,sample):
    sample.consent(1)
    rid=sample.next_case(1)['review_id']; sample.submit(1,rid,study.ai[rid],'synthetic fixture only')
    with TestClient(create_app(password=PASSWORD,db_path=sample.path,store=store,testing=True)) as c:
        d=c.get('/api/report',auth=AUTH).json()
        assert d['progress']['participants']==2 and d['progress']['annotations']==1
        assert d['results'] is None and not d['ready']
    with pytest.raises(ValueError,match='Release requires'): create_app(password=PASSWORD,db_path=sample.path,release=True,store=store)
    for eid in (1,2):
        sample.consent(eid)
        while (item:=sample.next_case(eid)) is not None:
            rid=item['review_id'];sample.submit(eid,rid,study.ai[rid],'synthetic fixture only')
    with TestClient(create_app(password=PASSWORD,db_path=sample.path,store=store,testing=True)) as c:
        d=c.get('/api/report',auth=AUTH).json(); assert d['ready'] and not d['released'] and d['results'] is None
        assert c.get('/api/export/scores',auth=AUTH).status_code==409


def test_closed_export_and_real_mapping(store,study,sample,tmp_path):
    data=complete(sample,study)
    assert study.read_db(sample.path)['annotations']==data['annotations']
    path=tmp_path/'closed.json';path.write_text(json.dumps(data),encoding='utf-8')
    with TestClient(create_app(password=PASSWORD,export_path=path,store=store,testing=True)) as c:
        assert not c.get('/api/report',auth=AUTH).json()['released']
    with TestClient(create_app(password=PASSWORD,export_path=path,release=True,store=store,testing=True)) as c:
        d=c.get('/api/report',auth=AUTH).json();assert d['released'] and d['ready']
        assert d['progress']['annotations']==132 and d['results']['raters']==2
        assert len(d['results']['scores'])==24 and len(d['results']['agreement'])==4 and len(d['results']['human_ai'])==8
        for r in d['results']['scores']:
            assert r['human_n']+r['human_na']==32 and r['ai_n']+r['ai_na']==16
            if r['human_n']: assert r['human_pct']==pytest.approx(50)
            if r['metric']=='correctness': assert r['human_n']==32 and r['paired_n']==32
        for r in d['results']['human_ai']:
            if r['rater_a']=='EVAL-001':
                assert r['exact_agreement_pct']==100 and r['applicability_mismatch']==0
                assert r['weighted_kappa']==pytest.approx(1) or r['weighted_kappa'] is None
        # Compare AI aggregates to the existing independently archived deblinded table.
        for r in d['results']['scores']:
            archived=next(a for a in store.summaries['semantic']['global'] if a['system']==r['system'])
            assert r['ai_pct']==pytest.approx(archived[r['metric']])
            assert r['ai_n']==archived[r['metric']+'_n'] and r['ai_na']==archived[r['metric']+'_na']
        for kind in ('json','scores','agreement','human_ai'):
            response=c.get('/api/export/'+kind,auth=AUTH);assert response.status_code==200 and 'attachment' in response.headers['content-disposition']
            assert 'synthetic fixture only' not in response.text
        assert all(rid not in json.dumps(d) for rid in study.ids)
        assert all(uid not in json.dumps(d) for uid in store.reserved_uids)
        assert 'candidate_answer' not in json.dumps(d)
        # Snapshot is immutable after server startup.
        path.write_text('{}',encoding='utf-8');assert c.get('/api/report',auth=AUTH).json()==d


def test_invalid_exports_and_test_data(study,sample,tmp_path):
    data=complete(sample,study)
    for mutate in (
        lambda d:d.update(sample_sha256='wrong'),
        lambda d:d['annotations'].append(d['annotations'][0]),
        lambda d:d['annotations'][0].update(correctness=True),
        lambda d:d['assignments'][0].update(position=0),
        lambda d:d['participants'][0].update(label='TEST-001'),
        lambda d:d['participants'][0].update(consent_at=None),
    ):
        altered=copy.deepcopy(data);mutate(altered)
        with pytest.raises(ValueError):study.validate(altered)
    altered=copy.deepcopy(data);altered['annotations'].pop();altered['participants'][-1]['completed']=65
    assert not study.report(altered,release=True,source='closed_export')['released']
    with pytest.raises(ValueError,match='test database'):create_app(password=PASSWORD,db_path=tmp_path/'evaluation_test.sqlite3')


def test_agreement_known_values():
    def values(vals):return {str(i):{'m':v} for i,v in enumerate(vals)}
    a=values([0,1,2,None,2]);b=values([0,1,2,None,None]);r=agreement_stats(a,b,'m')
    assert r['weighted_kappa']==pytest.approx(1) and r['numeric_pairs']==3 and r['both_na']==1 and r['applicability_mismatch']==1
    r=agreement_stats(values([0,2]),values([2,0]),'m');assert r['weighted_kappa']==-1 and r['exact_agreement_pct']==0
    assert agreement_stats(values([1,1]),values([1,1]),'m')['weighted_kappa'] is None
    assert agreement_stats(values([None]),values([None]),'m')['exact_agreement_pct'] is None


def test_evaluator_isolation(store,tmp_path):
    with TestClient(evaluator_app(store=store,db_path=tmp_path/'study.sqlite3',testing=True)) as c:
        for url in ('/api/report','/api/export/json','/analysis.js'):
            assert c.get(url).status_code==404
