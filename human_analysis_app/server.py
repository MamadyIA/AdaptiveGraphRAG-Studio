"""Local owner-only, read-only analysis. No endpoints on the evaluator server."""
from contextlib import asynccontextmanager
import csv
import io
import json
import secrets
import sqlite3
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.responses import FileResponse, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from eval_app.server import DEFAULT_DB, DEFAULT_BUNDLE
from rag_engine.resources import ResourceStore, sha
from .analysis import Study

WEB=Path(__file__).resolve().parent/'web'

def create_app(*, password, db_path=DEFAULT_DB, export_path=None, release=False, bundle_path=DEFAULT_BUNDLE, store=None, testing=False):
    if len(password)<16: raise ValueError('Admin password must be at least 16 characters')
    if release and export_path is None: raise ValueError('Release requires an explicit closed JSON export')
    if export_path is None and any(x in Path(db_path).stem.lower() for x in ('test','demo','simul','fake')):
        raise ValueError('Do not analyze a test database')
    @asynccontextmanager
    async def lifespan(app):
        app.state.study=Study(store or ResourceStore(bundle_path))
        app.state.snapshot=None
        if export_path is not None:
            raw=Path(export_path).read_bytes()
            snapshot=json.loads(raw)
            app.state.snapshot=app.state.study.report(snapshot,release=release,source='closed_export' if release else 'export',export_sha256=sha(raw))
        yield
    app=FastAPI(title='AdaptiveGraphRAG - analyse humaine privée',version='0.6.0',lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost','[::1]']+(['testserver'] if testing else []))
    auth=HTTPBasic(realm='AdaptiveGraphRAG administrator')
    def owner(credentials:HTTPBasicCredentials=Depends(auth)):
        valid_name=secrets.compare_digest(credentials.username.encode('utf-8'),b'admin')
        valid_password=secrets.compare_digest(credentials.password.encode('utf-8'),password.encode('utf-8'))
        if not (valid_name and valid_password):
            raise HTTPException(401,'Accès administrateur requis',headers={'WWW-Authenticate':'Basic realm="AdaptiveGraphRAG administrator"'})
    @app.middleware('http')
    async def headers(request,call_next):
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['X-Frame-Options']='DENY'
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='no-referrer'
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
        return response
    def report(request):
        if request.app.state.snapshot is not None:
            return request.app.state.snapshot
        study=request.app.state.study
        try:
            return study.report(study.read_db(db_path),source='database' if Path(db_path).is_file() else 'database_missing')
        except (ValueError,KeyError,TypeError,sqlite3.Error):
            raise HTTPException(409,'Base incompatible ou données invalides. Vérifier le protocole et utiliser exclusivement la base réelle.') from None
    @app.get('/',dependencies=[Depends(owner)],include_in_schema=False)
    def index(): return FileResponse(WEB/'index.html',media_type='text/html')
    @app.get('/analysis.css',dependencies=[Depends(owner)],include_in_schema=False)
    def css(): return FileResponse(WEB/'analysis.css',media_type='text/css')
    @app.get('/analysis.js',dependencies=[Depends(owner)],include_in_schema=False)
    def script(): return FileResponse(WEB/'analysis.js',media_type='application/javascript')
    @app.get('/api/report',dependencies=[Depends(owner)])
    def data(request:Request): return report(request)
    @app.get('/api/export/{kind}',dependencies=[Depends(owner)])
    def export(kind:str,request:Request):
        data=report(request)
        if not data['released']: raise HTTPException(409,'Collecte non clôturée ou incomplète')
        if kind=='json':
            return Response(json.dumps(data,ensure_ascii=False,indent=2),media_type='application/json',headers={'Content-Disposition':'attachment; filename="human_analysis.json"'})
        if kind not in ('scores','agreement','human_ai'): raise HTTPException(404)
        rows=data['results'][kind]; output=io.StringIO()
        writer=csv.DictWriter(output,fieldnames=list(rows[0]));writer.writeheader()
        # Pseudonyms can start with a spreadsheet formula prefix. Escape strings only.
        for row in rows:
            writer.writerow({k:("'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@','\t','\r')) else v) for k,v in row.items()})
        return Response('\ufeff'+output.getvalue(),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':f'attachment; filename="human_{kind}.csv"'})
    return app
