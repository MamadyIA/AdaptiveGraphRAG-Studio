"""Evaluator-only local app, isolated from the original replay API."""
from __future__ import annotations
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
from typing import Annotated
import zipfile
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt
from rag_engine.resources import ResourceStore, SEM
from .db import EvaluationDB, METRICS, CONSENT_VERSION, SESSION_SECONDS, Conflict

ROOT=Path(__file__).resolve().parents[1]
WEB=Path(__file__).resolve().parent/'web'
DEFAULT_BUNDLE=ROOT/'data'/'AdaptiveGraphRAG_Studio_Resources.zip'
DEFAULT_DB=ROOT/'data'/'evaluation.sqlite3'
COOKIE='agrag_eval_session'


def load_resources(bundle_path=None,store=None):
    store=store or ResourceStore(bundle_path or os.getenv('STUDIO_RESOURCES',str(DEFAULT_BUNDLE)))
    with zipfile.ZipFile(store.path) as z:
        manifest=json.loads(z.read(SEM+'manifest.json'))
        rubrics=json.loads(z.read(SEM+'rubrics.json'))
    # Explicit public allowlist, never expose private mapping or original annotations.
    fields=('task_type','question','reference_answer','reference_evidence','retrieved_passages','candidate_answer','bracketed_citations')
    cases={rid:{k:case['payload'][k] for k in fields} for rid,case in store._blind.items()}
    return cases,manifest['sample_sha256'],rubrics


class StrictModel(BaseModel):
    model_config=ConfigDict(extra='forbid')

class Login(StrictModel):
    code: str=Field(min_length=16,max_length=100)

class Consent(StrictModel):
    accept: StrictBool

Score=Annotated[StrictInt,Field(ge=0,le=2)]

class Scores(StrictModel):
    correctness: Score
    faithfulness: Score|None
    evidence_sufficiency: Score
    citation_correctness: Score|None

class Annotation(StrictModel):
    review_id: str=Field(pattern=r'^H[0-9a-f]{12}$')
    scores: Scores
    comments: str=Field(default='',max_length=4000)


def create_app(bundle_path=None,db_path=None,*,store=None,testing=False):
    @asynccontextmanager
    async def lifespan(app):
        cases,sample_hash,rubrics=load_resources(bundle_path,store)
        app.state.cases=cases
        app.state.rubrics=rubrics
        app.state.db=EvaluationDB(db_path or os.getenv('STUDIO_EVAL_DB',str(DEFAULT_DB)),sample_hash,cases)
        yield
    app=FastAPI(title='AdaptiveGraphRAG — annotation',version='0.2.0',lifespan=lifespan,
                docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost','[::1]']+(['testserver'] if testing else []))

    @app.middleware('http')
    async def private_headers(request, call_next):
        # No cross-origin writes. SameSite strict cookies are an additional protection.
        if request.method not in ('GET','HEAD','OPTIONS'):
            origin=request.headers.get('origin')
            if (origin and origin != f'{request.url.scheme}://{request.headers.get("host")}') or request.headers.get('sec-fetch-site')=='cross-site':
                return JSONResponse({'detail':'Cross-origin request rejected'},status_code=403)
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['X-Frame-Options']='DENY'
        response.headers['Referrer-Policy']='no-referrer'
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        return response

    def db(request):
        return request.app.state.db

    def user(request,consent=False):
        row=db(request).authenticate(request.cookies.get(COOKIE))
        if not row:
            raise HTTPException(401,'Connecte-toi avec ton code individuel.')
        if consent and row['consent_version']!=CONSENT_VERSION:
            raise HTTPException(403,'Consentement requis.')
        return row

    @app.get('/',include_in_schema=False)
    def index():
        return FileResponse(WEB/'index.html',media_type='text/html')

    @app.get('/app.js',include_in_schema=False)
    def script():
        return FileResponse(WEB/'app.js',media_type='application/javascript')

    @app.get('/style.css',include_in_schema=False)
    def style():
        return FileResponse(WEB/'style.css',media_type='text/css')

    @app.post('/api/login')
    def login(body:Login,request:Request,response:Response):
        token=db(request).login(body.code.strip())
        if not token:
            raise HTTPException(401,'Code incorrect.')
        response.set_cookie(COOKIE,token,max_age=SESSION_SECONDS,httponly=True,samesite='strict',
                            secure=False,path='/') # HTTP loopback only; use Secure for future HTTPS deployment.
        return {'ok':True}

    @app.post('/api/logout')
    def logout(request:Request,response:Response):
        db(request).logout(request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE,path='/',httponly=True,samesite='strict')
        return {'ok':True}

    @app.get('/api/session')
    def session(request:Request):
        u=user(request)
        return {'evaluator_code':u['label'],'consented':u['consent_version']==CONSENT_VERSION,
                'consent_version':CONSENT_VERSION,**db(request).progress(u['id'])}

    @app.post('/api/consent')
    def consent(body:Consent,request:Request):
        u=user(request)
        if not body.accept:
            raise HTTPException(400,'Le consentement doit être explicite.')
        db(request).consent(u['id'])
        return {'ok':True}

    @app.get('/api/rubrics')
    def rubrics(request:Request):
        user(request,True)
        return request.app.state.rubrics

    @app.get('/api/cases/next')
    def next_case(request:Request):
        u=user(request,True)
        current=db(request).next_case(u['id'])
        progress=db(request).progress(u['id'])
        if current is None:
            return {'case':None,**progress}
        return {'case':{'review_id':current['review_id'],'position':current['position'],
                        'payload':request.app.state.cases[current['review_id']]},**progress}

    @app.post('/api/annotations')
    def annotate(body:Annotation,request:Request):
        u=user(request,True)
        p=request.app.state.cases.get(body.review_id)
        if not p:
            raise HTTPException(404,'Dossier indisponible.')
        scores=body.scores.model_dump()
        if (scores['citation_correctness'] is None) != (not p['bracketed_citations']):
            raise HTTPException(422,'Citation : N/A uniquement en absence de citations.')
        try:
            created=db(request).submit(u['id'],body.review_id,scores,body.comments.strip())
        except Conflict as exc:
            raise HTTPException(409,str(exc)) from None
        except PermissionError:
            raise HTTPException(403,'Consentement requis.') from None
        return {'saved':True,'created':created,**db(request).progress(u['id'])}
    return app

app=create_app()
