import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from dashboard_app.server import create_app
from eval_app.server import create_app as create_eval_app
from rag_engine.resources import ResourceStore
from rag_engine.config import SYSTEMS

@pytest.fixture(scope='module')
def store():
    return ResourceStore(os.environ['STUDIO_RESOURCES'])

@pytest.fixture(scope='module')
def client(store):
    with TestClient(create_app(store=store, testing=True)) as c:
        yield c


def test_playground_assets_and_security(client):
    for path in ('/playground', '/playground.js', '/playground.css'):
        r = client.get(path)
        assert r.status_code == 200
        assert r.headers['Cache-Control'] == 'no-store'
        assert "script-src 'self'" in r.headers['Content-Security-Policy']
    assert '/playground' in client.get('/').text
    assert client.get('/playground', headers={'host': 'public.example'}).status_code == 400


def test_all_public_replays_exact(client, store):
    ids = client.get('/api/questions').json()['questions']
    assert len(ids) == 64
    assert set(q['uid'] for q in ids) == store.public_uids
    for q in ids:
        uid = q['uid']
        r = client.get('/api/playground/' + uid)
        assert r.status_code == 200
        data = r.json()
        original = store.replay(uid)
        assert data['question'] == original['question']
        assert data['benchmark_reference'] == original['benchmark_reference']
        assert data['benchmark_evidence'] == store.questions[uid]['evidence']
        assert data['classification_probabilities'] is None
        assert data['risk_signals'] is None
        assert data['trace_provenance']['category'] == 'benchmark_reference_not_prediction'
        assert data['trace_provenance']['live_inference'] is False
        assert data['trace_provenance']['semantic_scores_per_question'] == 'not_available_for_replay_questions'
        assert [x['system'] for x in data['systems']] == SYSTEMS
        for row, old in zip(data['systems'], original['systems']):
            assert {k: row[k] for k in old} == old
            assert len(row['sources']) == row['selected_chunks']
            assert row['input_tokens'] + row['output_tokens'] == row['total_tokens']
            assert row['input_tokens'] <= row['input_budget']
            assert row['valid_citation_count_archived'] == store.generations[uid, row['system']]['valid_citations']
        assert 'review_id' not in r.text and 'private_mapping' not in r.text


def test_no_reserved_question_leaks(client, store):
    for uid in store.reserved_uids:
        for endpoint in ('/api/playground/', '/api/replay/', '/api/graph/'):
            assert client.get(endpoint + uid).status_code == 404
    assert client.get('/api/playground/not-present').status_code == 404
    assert client.get('/api/playground/medical%3A000').status_code == 404
    for path in ('/api/private_mapping', '/api/annotations', '/data/AdaptiveGraphRAG_Studio_Resources.zip'):
        assert client.get(path).status_code == 404


def test_evaluator_has_no_playground(client, store, tmp_path):
    with TestClient(create_eval_app(store=store, db_path=tmp_path/'test.sqlite3', testing=True)) as e:
        for endpoint in ('/playground', '/playground.js', '/playground.css', '/api/playground/' + next(iter(store.public_uids))):
            assert e.get(endpoint).status_code == 404
        assert e.get('/api/cases/next').status_code == 401
