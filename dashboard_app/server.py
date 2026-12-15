"""Extend phase 1 without changing the evaluator service or original engine."""
from pathlib import Path
from typing import Literal
from fastapi import Request
from fastapi.responses import FileResponse
from backend.app.main import create_app as create_replay_app
from .analytics import build_home_scope, cached_scope, build_overview
from .overview import install_overview
from playground_app.routes import install_playground
from graph_explorer_app.routes import install_graph_explorer
from network_analysis_app.routes import install_network_analysis
from scientific_report_app.routes import install_scientific_report
from graph_lab_app.routes import install_graph_lab
from demo_v2.routes import install_demo_v2
from demo_d3.routes import install_demo_d3
from studio_ui.d3_flow import d2_diagram
from studio_ui.shell import install_assets, page_response
from studio_ui.system import catalog_summary, install_system

WEB = Path(__file__).resolve().parent / 'web'

def create_app(bundle_path=None, *, store=None, testing=False):
    app = create_replay_app(bundle_path,store=store,testing=testing,api_reference=False)
    app.title = 'AdaptiveGraphRAG Studio - dashboard scientifique'
    app.version = '0.10.0'
    app.state.dashboard_cache = {}

    @app.middleware('http')
    async def headers(request,call_next):
        response = await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['X-Frame-Options']='DENY'
        response.headers['Referrer-Policy']='no-referrer'
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        return response

    @app.get('/',include_in_schema=False)
    def index(vue: str = 'overview'):
        views = {'overview', 'performance', 'routing', 'statistics', 'classification', 'semantic', 'method'}
        template = (WEB / 'index.html').read_text(encoding='utf-8')
        return page_response(template.replace('<!-- dashboard:d2-flow -->', d2_diagram()),
                             vue if vue in views else 'overview')

    @app.get('/dashboard.js',include_in_schema=False)
    def script():
        return FileResponse(WEB/'dashboard.js',media_type='application/javascript')

    @app.get('/dashboard.css',include_in_schema=False)
    def css():
        return FileResponse(WEB/'dashboard.css',media_type='text/css')

    @app.get('/api/dashboard/overview')
    def overview(request:Request):
        return build_overview(request.app.state.store)

    @app.get('/api/dashboard/home')
    def home_summary(request: Request, domain: Literal['novel', 'medical'] | None = None,
                     label: Literal['fact_retrieval', 'complex_reasoning', 'contextual_summarize', 'creative_generation'] | None = None):
        store = request.app.state.store
        return {
            **build_home_scope(store, domain, label),
            'audit': store.audit(),
            'classification': store.summaries['classification_validation'],
            'catalog': catalog_summary(store),
        }

    @app.get('/api/dashboard/scope')
    def scope(request: Request, domain: Literal['novel', 'medical'] | None = None,
              label: Literal['fact_retrieval', 'complex_reasoning', 'contextual_summarize', 'creative_generation'] | None = None,
              projection: Literal['complete', 'rapport'] = 'complete'):
        return cached_scope(request.app.state.store, request.app.state.dashboard_cache, domain, label,
                            report=projection == 'rapport')
    install_playground(app)
    install_graph_explorer(app)
    install_network_analysis(app)
    install_scientific_report(app)
    install_graph_lab(app)
    install_demo_v2(app)
    install_demo_d3(app)
    install_overview(app)
    install_assets(app)
    install_system(app)
    return app

app=create_app()
