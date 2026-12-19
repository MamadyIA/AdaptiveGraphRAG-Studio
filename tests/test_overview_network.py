from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from dashboard_app.network_view import install_network_view
from graph_lab_app.comparison import Comparison
from graph_lab_app.enriched_web import EnrichedGraph
from graph_lab_app.protocol import BITS
from graph_lab_app.routes import DATA, Lab


@pytest.fixture(scope='module')
def graph_client():
    lab = Lab(DATA)
    enriched = EnrichedGraph(DATA.parent / 'graph_lab_spacy_v1')
    app = FastAPI()
    install_network_view(app, lab, enriched, Comparison(lab, enriched))
    with TestClient(app) as client:
        yield client, lab, enriched


@pytest.mark.parametrize('domain', ['medical', 'novel'])
@pytest.mark.parametrize('variant', ['G0', 'G1', 'G2', 'G3', 'G4', 'G5'])
def test_real_neighborhood_for_every_variant_and_corpus(graph_client, domain, variant):
    client, lab, enriched = graph_client
    response = client.get('/api/overview/subgraph', params={'graph': variant, 'domain': domain})
    assert response.status_code == 200
    data = response.json()
    nodes = {node['id']: node for node in data['nodes']}
    assert len(nodes) == 50
    assert data['center']['kind'] == 'entity'
    assert {node['domain'] for node in nodes.values()} == {domain}
    assert {node['source'] for node in nodes.values()} == {data['center']['source']}
    assert {node['level'] for node in nodes.values()} == {0, 1, 2}
    assert data['edges']
    with lab.conn() as database:
        if variant == 'G5':
            uri = (enriched.folder / 'graph.sqlite').resolve().as_uri() + '?mode=ro'
            database.execute('ATTACH DATABASE ? AS g5', (uri,))
        for edge in data['edges']:
            u, v, kind = edge['u'], edge['v'], edge['kind']
            assert u in nodes and v in nodes and kind != 'containment'
            if variant == 'G5' and kind == 'syntax':
                assert database.execute('''
                  SELECT 1 FROM g5.relations WHERE (subject=? AND object=?) OR (subject=? AND object=?) LIMIT 1
                ''', (u, v, v, u)).fetchone()
            else:
                assert variant != 'G5' or kind == 'mention'
                mask = BITS['G1' if variant == 'G5' else variant]
                assert database.execute('SELECT 1 FROM links WHERE u=? AND v=? AND kind=? AND mask & ? != 0',
                                        (u, v, kind, mask)).fetchone()


def test_limits_filters_passages_and_evidence(graph_client):
    client, _, _ = graph_client
    search = client.get('/api/overview/subgraph/search', params={
        'graph': 'G4', 'domain': 'medical', 'source': 'Medical', 'q': 'medical:Medical:375',
    }).json()
    passage = next(node for node in search if node['label'] == 'medical:Medical:375')
    data = client.get('/api/overview/subgraph', params={
        'graph': 'G4', 'domain': 'medical', 'source': 'Medical', 'seed': passage['id'],
        'limit': 25, 'depth': 1, 'kind': 'unit', 'relation': 'unit_in',
    }).json()
    assert data['center']['id'] == passage['id']
    assert 1 < len(data['nodes']) <= 25
    assert {node['kind'] for node in data['nodes']} == {'chunk', 'unit'}
    assert {node['level'] for node in data['nodes']} == {0, 1}
    assert {edge['kind'] for edge in data['edges']} == {'unit_in'}
    edge = data['edges'][0]
    details = client.get('/api/overview/subgraph/edge', params={'graph': 'G4', **edge}).json()
    assert details['proof'][0]['passage'] == passage['label']
    assert all(node['degree'] > 0 for node in details['endpoints'])
    assert client.get('/api/overview/subgraph', params={'limit': 51}).status_code == 422
    assert len(client.get('/api/overview/subgraph', params={'graph': 'G4', 'limit': 200}).json()['nodes']) <= 200


def test_comparison_retains_seed_and_checks_variant_membership(graph_client):
    client, _, _ = graph_client
    params = {'domain': 'medical', 'seed': 917}
    enriched = client.get('/api/overview/subgraph', params={**params, 'graph': 'G5', 'compare': 'G0'}).json()
    base = client.get('/api/overview/subgraph', params={**params, 'graph': 'G0', 'compare': 'G5'}).json()
    assert enriched['center']['id'] == base['center']['id'] == 917
    assert enriched['changes']['added_nodes'] == []
    assert enriched['changes']['added_edges']
    assert enriched['changes']['added_edges'] == base['changes']['removed_edges']
    assert {edge['kind'] for edge in base['changes']['removed_edges']} == {'syntax'}
    selected = enriched['changes']['added_edges'][0]
    proof = client.get('/api/overview/subgraph/edge', params={'graph': 'G5', **selected}).json()['proof']
    assert proof and proof[0]['rule'] and proof[0]['passage']
    assert client.get('/api/overview/subgraph/edge', params={'graph': 'G0', **selected}).status_code == 404
    novel = client.get('/api/overview/subgraph', params={'domain': 'novel', 'graph': 'G5', 'compare': 'G4'}).json()
    assert {node['kind'] for node in novel['changes']['previous_nodes'] if node['removed']} == {'unit', 'claim'}
