"""Public demonstration and published topology results, served locally."""
from html import escape
from pathlib import Path
from string import Template

from fastapi import FastAPI, Query
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, HTMLResponse

from network_analysis_app.routes import install_network_analysis
from .demo_retrieval import ARCHIVE, EXAMPLE, DemoRetrieval

ROOT = Path(__file__).resolve().parents[1]
WEB = Path(__file__).resolve().parent / 'web'
app = FastAPI(title='AdaptiveGraphRAG Studio · Démonstration publique', docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1', 'localhost', '[::1]'])
install_network_analysis(app, public=True)
demo = DemoRetrieval()
template = Template((WEB / 'public_demo.html').read_text(encoding='utf-8'))


def passages_html(passages):
    if not passages:
        return '<p>Aucun passage du corpus de démonstration ne correspond à cette requête.</p>'
    items = ''.join(
        f'<li><h3>{escape(row["id"])} · {escape(row["title"])}</h3><p>{escape(row["text"])}</p></li>'
        for row in passages
    )
    return '<ol>' + items + '</ol>'


@app.get('/', response_class=HTMLResponse)
def index(q: str = Query(EXAMPLE, max_length=180)):
    result = demo.search(q)
    return template.substitute(query=escape(q), lexical=passages_html(result['lexical']), graph=passages_html(result['graph']))


@app.get('/api/demo/search')
def search(q: str = Query(max_length=180, min_length=1)):
    return demo.search(q)


@app.get('/demo/archive')
def archive():
    return FileResponse(ARCHIVE, filename=ARCHIVE.name, media_type='application/zip')


@app.get('/dashboard.css')
def dashboard_css():
    return FileResponse(ROOT / 'dashboard_app/web/dashboard.css', media_type='text/css')


@app.get('/playground.css')
def playground_css():
    return FileResponse(ROOT / 'playground_app/web/playground.css', media_type='text/css')
