"""Minimum checks for archived fidelity and the interactive boundary."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from demo_v2 import routes


def client():
    app = FastAPI()
    routes.install_demo_v2(app)
    return TestClient(app)


def test_archived_study_is_complete_and_has_no_reference_content():
    with client() as http:
        page = http.get('/v2')
        assert page.status_code == 200 and 'value="E" selected' in page.text
        archive = http.get('/api/v2/archive')
        data = archive.json()
        assert data['origin'] == 'archive' and len(data['rows']) == 276
        assert len(data['parameters']['evaluation']) == 46
        assert not set(data['parameters']['development']) & set(data['parameters']['evaluation'])
        assert data['summary']['contrasts'][0]['tie'] == 46
        assert all(row['semantic_missing'] and row['dcg_at_5'] is None for row in data['rows'])
        assert all(field not in archive.text for field in ('"question"', '"reference_answer"', 'private_mapping'))


def test_interactive_uses_an_allowlisted_case_and_defaults_to_et25(monkeypatch):
    stub = lambda selection: {'origin': 'interactive', 'case': selection.case, 'arm': selection.arm}
    monkeypatch.setattr(routes, 'live_requirements', lambda: [])
    monkeypatch.setattr(routes, 'execute_case', stub)
    with client() as http:
        alias = http.get('/api/v2/archive').json()['parameters']['evaluation'][0]
        assert http.post('/api/v2/run', json={'case': '0' * 16, 'arm': 'G'}).status_code == 404
        assert http.post('/api/v2/run', json={'case': alias, 'question': 'Free text'}).status_code == 422
        assert http.post('/api/v2/run', json={'case': alias, 'arm': 'D2'}).status_code == 422
        assert http.post('/api/v2/run', json={'case': alias}).json() == {'origin': 'interactive', 'case': alias, 'arm': 'E'}
        assert http.post('/api/v2/run', json={'case': alias, 'arm': 'G-noHub'}).json()['arm'] == 'G-noHub'


def test_missing_cpu_files_do_not_remove_archive(monkeypatch):
    monkeypatch.setattr(routes, 'live_requirements', lambda: ['Environnement CPU'])
    with client() as http:
        assert http.get('/api/v2/status').json()['interactive_available'] is False
        archive = http.get('/api/v2/archive')
        assert archive.status_code == 200
        alias = archive.json()['parameters']['evaluation'][0]
        assert http.post('/api/v2/run', json={'case': alias}).status_code == 503
