"""Presentation acceptance tests against the qualified resources."""

from pathlib import Path
import re

from fastapi.testclient import TestClient
import pytest

from dashboard_app.server import create_app
from demo_d3.archive import EXAMPLES
from rag_engine.resources import ResourceStore

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def client():
    store = ResourceStore(ROOT / 'data/AdaptiveGraphRAG_Studio_Resources.zip')
    with TestClient(create_app(store=store, testing=True)) as session:
        yield session, store


def test_entry_assets_and_data_counts(client):
    session, _ = client
    page = session.get('/overview')
    assert page.status_code == 200
    assert page.text.count('class="ov-section') == 7
    assert 'data-destination="overview" aria-current="page"' in page.text
    primary = re.search(r'<ul class="stu-nav-primary".*?</ul>', page.text).group()
    assert re.findall(r'<span class="stu-nav-label">([^<]+)</span>', primary) == [
        'Accueil', 'Article', 'Architectures', 'Réseaux', 'Résultats', 'Démonstration', 'Conclusion',
    ]
    assert '<details class="stu-advanced"><summary>Outils avancés</summary>' in page.text
    assert '<section id="methodologie" aria-labelledby="ov-method-title">' in page.text
    assert '<progress id="ov-progress" value="1" max="7">' in page.text
    assert page.text.count('data-architecture=') == 10
    assert page.text.count('data-lane="rerank"') >= 3
    assert all(f'data-variant="G{i}"' in page.text for i in range(6))
    for path in ('/', '/?vue=performance', '/d3', '/v2', '/graph-lab', '/graph-explorer', '/network-analysis',
                 '/overview.js', '/overview.css', '/studio/d3-flow.js'):
        assert session.get(path).status_code == 200, path
    assert session.get('/api/overview/method').json()['corpus'] == {'chunks': 4319, 'entities': 104080}
    g5 = [row for row in session.get('/api/overview/graphs').json()['topology'] if row['variant'] == 'G5']
    assert [sum(row[key] for row in g5) for key in ('nodes', 'simple_edges', 'components')] == [108399, 260023, 21]


def test_archive_four_cases_checked_without_worker(client, monkeypatch):
    from demo_d3 import worker

    def forbidden(*args, **kwargs):
        pytest.fail('Archive replay must not load retrieval resources.')

    monkeypatch.setattr(worker, 'retrieval_runtime', forbidden)
    session, store = client
    public_cases = {row['case']: row for row in session.get('/api/d3/cases').json()}
    for alias, (route, accepted, _) in EXAMPLES.items():
        result = session.get(f'/api/d3/archive/{alias}').json()
        assert result['origin'] == 'archive'
        assert result['question'] == public_cases[alias]['question']
        assert result['route'] == route
        assert result['d2']['route'] == route
        assert result['translation'] is None
        assert any(r['accepted'] for r in result['admissions']) == accepted
        assert len(result['sources']) and all(s['text'] for s in result['sources'])
        assert 0 < result['retrieval_input_tokens'] <= result['budget']
        assert 'answer' not in result
    actual = session.get('/api/d3/archive/6ec3c54e37e5f2a7').json()
    assert actual['paths']['medical:Medical:375'][0]['from_label'] == 'CNB'
    g5 = session.get('/api/d3/archive/6ec3c54e37e5f2a7?graph=G5').json()
    assert g5['paths']['medical:Medical:375'][0]['from_label'] == 'core needle biopsy'
    from demo_d3.evaluate import alias
    for reserved in store.reserved_uids:
        assert session.get(f'/api/d3/archive/{alias(reserved)}').status_code == 404


def test_observations_only_project_public_pairs(client):
    session, _ = client
    observed = session.get('/api/d3/observations').json()
    assert len(observed) == len({(row['case'], row['arm']) for row in observed}) == 368
    assert sum(row['latency_s'] is None for row in observed if row['arm'] == 'rerank') == 46
    assert 'question' not in observed[0] and 'references' not in observed[0]


def test_bounded_authenticated_neighborhoods(client):
    session, _ = client
    for graph in ('G0', 'G1', 'G2', 'G3', 'G4', 'G5'):
        result = session.get('/api/overview/neighbors', params={'graph': graph, 'q': 'CNB', 'domain': 'medical'})
        assert result.status_code == 200
        entity = next(row for row in result.json()['entities'] if row['label'] == 'CNB')
        near = session.get('/api/overview/neighbors', params={'graph': graph, 'entity': entity['id']}).json()
        assert near['center']['label'] == 'CNB' and near['center']['degree'] > 0
        assert 0 < len(near['neighbors']) <= 50
        if graph == 'G0':
            assert {neighbor['edge'] for neighbor in near['neighbors']} == {'mention'}
