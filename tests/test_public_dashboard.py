from zipfile import ZipFile

from fastapi.testclient import TestClient

from dashboard_app.demo_retrieval import ARCHIVE
from dashboard_app.public import app


def test_public_preview_uses_only_versioned_topology():
    with TestClient(app, base_url='http://localhost') as client:
        page = client.get('/network-analysis')
        assert page.status_code == 200
        assert page.url.path == '/network-analysis'
        assert 'Mode public' in page.text
        assert 'href="/"' in page.text
        assert 'href="/overview"' not in page.text
        assert 'href="/playground"' not in page.text
        assert 'href="/scientific-report"' not in page.text
        for path in ('/dashboard.css', '/playground.css', '/network-analysis.css', '/network-analysis.js',
                     '/network-analysis/files/01_degres.png'):
            assert client.get(path).status_code == 200
        topology = client.get('/api/network-analysis').json()
        assert topology['summary']['raw']['nodes'] > 0
        assert topology['communities'] and topology['robustness']
        assert client.get('/api/network-analysis/degrees').json()['points']
        assert client.get('/api/questions').status_code == 404


def test_demo_loads_the_redistributable_archive_and_propagates():
    with ZipFile(ARCHIVE) as data:
        assert data.namelist() == ['corpus.json']
        assert data.read('corpus.json') == ARCHIVE.with_name('corpus.json').read_bytes().replace(b'\r\n', b'\n')
    with TestClient(app, base_url='http://localhost') as client:
        page = client.get('/')
        assert page.status_code == 200
        assert 'Démonstration GraphRAG' in page.text
        assert client.get('/demo/archive').content == ARCHIVE.read_bytes()
        result = client.get('/api/demo/search', params={'q': 'marché Tilleuls'}).json()
        assert [r['id'] for r in result['lexical']] == ['S01', 'S02']
        assert [r['id'] for r in result['graph']] == ['S01', 'S02', 'S03']
        assert client.get('/api/demo/search', params={'q': 'xylophone'}).json()['graph'] == []
        escaped = client.get('/', params={'q': '\"><script>alert(1)</script>'})
        assert '<script>alert(1)' not in escaped.text
