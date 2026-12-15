"""Phase 1: local administrator-only read-only API. No public deployment."""
from __future__ import annotations
from contextlib import asynccontextmanager
import os
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from rag_engine.resources import ResourceStore

DEFAULT_BUNDLE = Path(__file__).resolve().parents[2] / 'data' / 'AdaptiveGraphRAG_Studio_Resources.zip'


def create_app(bundle_path=None, *, store=None, testing=False, api_reference=True):
    @asynccontextmanager
    async def lifespan(app):
        app.state.store = store or ResourceStore(bundle_path or os.environ.get('STUDIO_RESOURCES',str(DEFAULT_BUNDLE)))
        yield

    app=FastAPI(title='AdaptiveGraphRAG Studio',version='0.1.0',lifespan=lifespan,
                docs_url='/docs' if api_reference else None,
                redoc_url='/redoc' if api_reference else None,
                description='Private local replay API. No live generation, no evaluator access yet.')
    hosts=['localhost','127.0.0.1','[::1]'] + (['testserver'] if testing else [])
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=hosts)

    def data(request:Request):
        return request.app.state.store

    @app.get('/api/health')
    def health(request:Request):
        return {'status':'ok','mode':'local_archived_replay','live':False,'evaluation_collection':False,
                'audit':data(request).audit()}

    @app.get('/api/experiments')
    def experiments(request:Request):
        return data(request).summaries

    @app.get('/api/questions')
    def questions(request:Request, domain:Literal['novel','medical']|None=None,
                  label:Literal['fact_retrieval','complex_reasoning','contextual_summarize','creative_generation']|None=None):
        rows=data(request).list_questions(domain,label)
        return {'count':len(rows),'questions':rows}

    @app.get('/api/replay/{uid}')
    def replay(uid:str,request:Request):
        try:
            return data(request).replay(uid)
        except KeyError:
            raise HTTPException(404,'Question not available in replay') from None

    @app.get('/api/graph/{uid}')
    def graph(uid:str,request:Request,
              system:Literal['vector','rerank','graph','budget_only','router_only','adaptive_d2']='adaptive_d2',
              max_entities:int=Query(default=35,ge=1,le=100)):
        try:
            return data(request).subgraph(uid,system,max_entities)
        except KeyError:
            raise HTTPException(404,'Question not available in replay') from None

    return app


app=create_app()
