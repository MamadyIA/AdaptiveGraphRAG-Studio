from fastapi.testclient import TestClient

from dashboard_app.public import app


def test_public_preview_uses_only_versioned_topology():
    with TestClient(app, base_url='http://localhost') as client:
        page = client.get('/')
        assert page.status_code == 200
        assert page.url.path == '/network-analysis'
        assert 'Mode public' in page.text
        assert 'href="/playground"' not in page.text
        assert 'href="/scientific-report"' not in page.text
        for path in ('/dashboard.css', '/playground.css', '/network-analysis.css', '/network-analysis.js',
                     '/network-analysis/files/01_degres.png'):
            assert client.get(path).status_code == 200
        topology = client.get('/api/network-analysis').json()
        assert topology['summary']['raw']['nodes'] > 0
        assert topology['communities'] and topology['robustness']
        assert client.get('/api/questions').status_code == 404
