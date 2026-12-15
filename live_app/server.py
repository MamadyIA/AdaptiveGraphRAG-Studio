"""Standalone local demo to avoid loading the archived dashboard in memory."""
from pathlib import Path
from typing import Literal
import json, os, subprocess, threading, time, tempfile, uuid
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field
from . import settings as s
from .generator import generate,port_busy
from studio_ui.shell import install_assets, page_response
from studio_ui.system import install_api_reference
WEB=Path(__file__).parent/'web'
class Query(BaseModel):
    question:str=Field(min_length=3,max_length=1600)
    domain:Literal['novel','medical']
    max_output_tokens:Literal[128,256,512]=256

def run_pipeline(task,progress):
    start=time.perf_counter()
    if not s.LIVE_PYTHON.is_file():raise RuntimeError('Environnement .venv_live absent. Suis docs/history/README_PHASE7.md.')
    if not (s.HF/'manifest.json').is_file():raise RuntimeError('Modeles de recherche non prepares. Lance live_app.prepare.')
    if port_busy():raise RuntimeError('Arrete le serveur llama.cpp actuel (port 8080). Studio le demarrera apres la recherche.')
    if not s.GGUF.is_file():raise RuntimeError('GGUF Qwen introuvable dans models/.')
    s.executable()
    with tempfile.TemporaryDirectory(prefix='studio_live_') as tmp:
        tmp=Path(tmp); task_file=tmp/'task.json'; out=tmp/'result.json'; status=tmp/'status.txt'; log=tmp/'worker.log'
        task_file.write_text(json.dumps(task,ensure_ascii=False),encoding='utf-8')
        progress('worker_start')
        with log.open('wb') as f:
            p=subprocess.Popen([str(s.LIVE_PYTHON),'-m','live_app.worker',str(task_file),str(out),str(status)],cwd=s.ROOT,stdout=f,stderr=subprocess.STDOUT)
            deadline=time.monotonic()+900
            try:
                while p.poll() is None:
                    if status.exists():
                        try:progress(status.read_text(encoding='utf-8'))
                        except OSError:pass
                    if time.monotonic()>deadline:raise RuntimeError('Delai de recherche depasse (900 s).')
                    time.sleep(.3)
                if p.returncode!=0 or not out.is_file():
                    # Private local console only. Never expose arbitrary logs via the web.
                    print(log.read_text(encoding='utf-8',errors='replace')[-6000:],flush=True)
                    raise RuntimeError('Echec du processus de recherche. Consulte la fin du terminal Studio.')
            finally:
                if p.poll() is None:p.kill();p.wait()
        result=json.loads(out.read_text(encoding='utf-8'))
        # Retrieval child has exited: its memory is reclaimed before generation.
        try:result=generate(result,task['max_output_tokens'],tmp/'llama.log',progress)
        except Exception:
            lp=tmp/'llama.log'
            if lp.exists():print(lp.read_text(encoding='utf-8',errors='replace')[-6000:],flush=True)
            raise
        result['wall_time_s']=time.perf_counter()-start
        return result

def create_app(*,pipeline=run_pipeline,testing=False):
    app=FastAPI(title='AdaptiveGraphRAG Studio - live CPU',version='0.7.0',docs_url=None,redoc_url=None)
    install_assets(app)
    install_api_reference(app, live=True)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost']+(['testserver'] if testing else []))
    lock=threading.Lock(); state={'stage':'idle','busy':False}
    @app.middleware('http')
    async def headers(req,call_next):
        r=await call_next(req);r.headers['Cache-Control']='no-store';r.headers['X-Content-Type-Options']='nosniff';r.headers['X-Frame-Options']='DENY'
        r.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        return r
    @app.get('/',include_in_schema=False)
    def index():return page_response(WEB / 'index.html', 'live', live=True)
    @app.get('/live.js',include_in_schema=False)
    def js():return FileResponse(WEB/'live.js',media_type='application/javascript')
    @app.get('/live.css',include_in_schema=False)
    def css():return FileResponse(WEB/'live.css',media_type='text/css')
    @app.get('/dashboard.css',include_in_schema=False)
    def dashboard_css():return FileResponse(s.ROOT/'dashboard_app/web/dashboard.css',media_type='text/css')
    @app.get('/api/live/status')
    def status():return dict(state)
    @app.get('/api/live/ready')
    def ready():
        try:exe=s.executable().is_file()
        except RuntimeError:exe=False
        return {'worker_environment':s.LIVE_PYTHON.is_file(),'retrieval_models':(s.HF/'manifest.json').is_file(),'resource_bundle':s.BUNDLE.is_file(),'gguf':s.GGUF.is_file(),'llama_executable':exe,'port_8080_free':not port_busy()}
    @app.post('/api/live/query')
    def query(q:Query,request:Request):
        origin=request.headers.get('origin')
        allowed={'http://127.0.0.1:8003','http://localhost:8003'}
        if testing:allowed.add('http://testserver')
        if origin and origin not in allowed:raise HTTPException(403,'Origine non autorisee.')
        question=q.question.strip()
        if len(question)<3 or '<|im_' in question or '<|endoftext|>' in question:raise HTTPException(422,'Question vide ou contenant un token de controle.')
        if not lock.acquire(blocking=False):raise HTTPException(409,'Une requete est deja en cours.')
        state.update(stage='worker_start',busy=True)
        def progress(stage):state['stage']=stage
        try:
            return pipeline({'question':question,'domain':q.domain,'max_output_tokens':q.max_output_tokens},progress)
        except RuntimeError as e:raise HTTPException(503,str(e)) from None
        except Exception as e:
            print(f'Erreur du mode direct: {type(e).__name__}: {e}',flush=True)
            raise HTTPException(503,'Echec de la generation locale. Consulte le terminal.') from None
        finally:
            state.update(stage='idle',busy=False);lock.release()
    return app
app=create_app()
