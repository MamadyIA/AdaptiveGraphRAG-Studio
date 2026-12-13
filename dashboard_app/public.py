"""Local preview of the topology results carried by the Git repository."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, RedirectResponse

from network_analysis_app.routes import install_network_analysis

ROOT = Path(__file__).resolve().parents[1]
app = FastAPI(title='AdaptiveGraphRAG Studio · Analyse du réseau', docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1', 'localhost', '[::1]'])
install_network_analysis(app, public=True)


@app.get('/')
def index():
    return RedirectResponse('/network-analysis')


@app.get('/dashboard.css')
def dashboard_css():
    return FileResponse(ROOT / 'dashboard_app/web/dashboard.css', media_type='text/css')


@app.get('/playground.css')
def playground_css():
    return FileResponse(ROOT / 'playground_app/web/playground.css', media_type='text/css')
