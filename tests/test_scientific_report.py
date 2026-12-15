import os
import pytest
from fastapi.testclient import TestClient
from dashboard_app.server import create_app
from rag_engine.resources import ResourceStore

@pytest.fixture(scope='module')
def store():
    return ResourceStore(os.environ['STUDIO_RESOURCES'])

@pytest.fixture(scope='module')
def client(store):
    with TestClient(create_app(store=store, testing=True)) as c:
        yield c


def test_report_links_assets_and_headers(client):
    for url in ('/', '/playground', '/graph-explorer', '/network-analysis', '/scientific-report'):
        r = client.get(url)
        assert r.status_code == 200 and 'href="/scientific-report"' in r.text
        assert r.headers['cache-control']=='no-store'
        assert "script-src 'self'" in r.headers['content-security-policy']
    html = client.get('/scientific-report').text
    assert html.count('class="report-page"') == 6
    assert 'class="page-foot"' not in html
    assert 'id="sim-result"' in html
    assert 'id="branch-graph"' in html
    for url in ('/scientific-report.css', '/scientific-report.js'):
        assert client.get(url).status_code == 200
    assert client.get('/scientific-report', headers={'host':'public.example'}).status_code == 400


def test_report_real_numbers_and_sources(client,store):
    data=client.get('/api/scientific-report').json()
    assert data['scope']==client.get('/api/dashboard/scope').json()
    net=client.get('/api/network-analysis').json()['summary']
    for field in ('raw','topology','communities'):
        assert data['network'][field]==net[field]
    assert data['protocol']['questions']==80 and data['protocol']['observations']==480
    assert data['protocol']['unique_generations']==343
    assert data['protocol']['bundle_sha256']==store.audit()['bundle_sha256']
    assert data['protocol']['protocol_sha256']==store.audit()['protocol_sha256']
    row=next(r for r in data['scope']['paired'] if r['metric']=='total_tokens' and r['baseline']=='vector')
    assert row['reduction_pct']==pytest.approx(11.994395284728675)
    assert not data['qualitative_status']['independent_human_validation']
    assert sum(r['count'] for r in data['scope']['routing'])==80


def test_report_no_blind_ids_or_text(client,store):
    r=client.get('/api/scientific-report')
    assert r.status_code==200
    for uid in store.reserved_uids:
        assert uid not in r.text
    for rid in store._blind:
        assert rid not in r.text
    for bad in ['"question"','"candidate_answer"','"reference_answer"','"review_id"','"private_mapping"','"seed_chunk_hash"']:
        assert bad not in r.text
    assert client.get('/scientific-report/private_mapping.json').status_code==404


def test_chart_inputs_are_complete(client):
    n=client.get('/api/scientific-report').json()['network']
    assert len(n['robustness'])==24
    assert {r['domain'] for r in n['pagerank']}=={'medical','novel'}
    for scope in ('all','novel','medical'):
        rows=[r for r in n['degree_distribution'] if r['scope']==scope]
        assert rows and rows[0]['degree']==1 and rows[0]['ccdf']==1
        assert all(0<r['ccdf']<=1 and r['degree']>=1 for r in rows)
        assert [r['ccdf'] for r in rows]==sorted([r['ccdf'] for r in rows],reverse=True)
    for pool in ('all','entity'):
        for strategy in ('random','degree_static'):
            rows=sorted([r for r in n['robustness'] if r['pool']==pool and r['strategy']==strategy],key=lambda x:x['removed_fraction'])
            assert len(rows)==6 and rows[0]['connected_pair_retention']==1
            assert all(0<=r['connected_pair_retention']<=1 for r in rows)


@pytest.mark.parametrize('parameters', [{}, {'domain':'medical', 'label':'fact_retrieval'}])
def test_viewer_projection_keeps_exact_displayed_intervals(client, parameters):
    params = dict(parameters, projection='rapport')
    if parameters:
        archived = client.get('/api/dashboard/scope', params=parameters).json()
        visible = client.get('/api/dashboard/scope', params=params).json()
    else:
        archived = client.get('/api/scientific-report').json()['scope']
        visible = client.get('/api/scientific-report', params=params).json()['scope']
    assert visible['systems'] == archived['systems']
    assert visible['scope'] == archived['scope']
    assert visible['routing'] == archived['routing']
    assert visible['paired'] == [row for row in archived['paired']
                                 if row['baseline'] == 'vector' and row['metric'] in ('rouge_l_local', 'total_tokens')]
