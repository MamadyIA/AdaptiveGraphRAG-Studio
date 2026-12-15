"""Run a private, short-lived llama.cpp instance. Never use an external LLM."""
import json, os, socket, subprocess, time, urllib.request, urllib.error
from contextlib import contextmanager
from . import settings as s

# Do not use proxy environment variables for loopback API traffic.
_opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))

def request(path,body=None,timeout=10):
    data=None if body is None else json.dumps(body).encode('utf-8')
    req=urllib.request.Request(s.LLAMA_URL+path,data=data,headers={'Content-Type':'application/json'})
    with _opener.open(req,timeout=timeout) as r:return json.load(r)

def port_busy():
    with socket.socket() as sock:
        sock.settimeout(.3)
        return sock.connect_ex(('127.0.0.1',8080))==0

def complete(result,limit,request_fn=request):
    prompt=result.pop('prompt')
    ids=request_fn('/tokenize',{'content':prompt,'add_special':False,'parse_special':True},timeout=30)['tokens']
    if not ids or not all(type(x)==int and x>=0 for x in ids):raise RuntimeError('Tokenisation llama.cpp invalide.')
    if len(ids)>result['budget'] or len(ids)+limit>s.CONTEXT_SIZE:
        raise RuntimeError('Le prompt GGUF depasse le budget D2. Generation refusee sans troncature.')
    start=time.perf_counter()
    generated=request_fn('/completion',{'prompt':ids,'n_predict':limit,'temperature':0.0,'seed':42,'stream':False,'cache_prompt':False},timeout=900)
    if generated.get('truncated') or generated.get('tokens_evaluated')!=len(ids):
        raise RuntimeError('Le serveur a modifie ou tronque le prompt; resultat refuse.')
    count=generated.get('tokens_predicted')
    if type(count)!=int or not 0<=count<=limit:raise RuntimeError('Compteur de generation invalide.')
    answer=generated.get('content')
    if not isinstance(answer,str) or not answer.strip():raise RuntimeError('Reponse vide du generateur.')
    import re
    citations=[]
    for group in re.findall(r'\[\s*S\d+(?:\s*[,;]\s*S\d+)*\s*\]',answer,re.I):
        for cid in re.findall(r'S\d+',group,re.I):
            cid=cid.upper()
            if cid not in citations:citations.append(cid)
    valid={x['source_id'] for x in result['sources']}
    result.update(answer=answer,input_tokens=len(ids),output_tokens=count,total_tokens=len(ids)+count,
        tokenizer_delta=len(ids)-result['retrieval_input_tokens'],generation_s=time.perf_counter()-start,
        citations=[cid for cid in citations if cid in valid],invalid_citations=[cid for cid in citations if cid not in valid],
        stop_type=generated.get('stop_type'),timings=generated.get('timings',{}),max_output_tokens=limit,
        mode='live_cpu_demonstration',generator='Qwen2.5-1.5B-Instruct GGUF Q4_K_M',generation_model_sha256=s.GGUF_SHA)
    return result

@contextmanager
def local_server(log_path,progress):
    if port_busy():raise RuntimeError('Le port 8080 est deja utilise. Arrete ton ancien llama-server avant le mode direct.')
    exe=s.executable()
    if not s.GGUF.is_file() or s.sha_file(s.GGUF)!=s.GGUF_SHA:raise RuntimeError('Fichier Qwen GGUF absent ou empreinte SHA-256 incorrecte.')
    args=[str(exe),'-m',str(s.GGUF),'--host','127.0.0.1','--port','8080','-c',str(s.CONTEXT_SIZE),'-t',str(s.THREADS),'-ngl','0','--parallel','1','-b','128','-ub','128']
    progress('llama_start')
    with open(log_path,'wb') as log:
        p=subprocess.Popen(args,cwd=exe.parent,stdout=log,stderr=subprocess.STDOUT)
        try:
            deadline=time.monotonic()+180
            while time.monotonic()<deadline:
                if p.poll() is not None:raise RuntimeError('llama-server a quitte avant le chargement du modele.')
                try:
                    if request('/health',timeout=2).get('status')=='ok':break
                except (OSError,ValueError,urllib.error.URLError):pass
                time.sleep(.6)
            else:raise RuntimeError('Delai de demarrage llama.cpp depasse.')
            if p.poll() is not None:raise RuntimeError('llama-server arrete.')
            yield
        finally:
            if p.poll() is None:
                p.terminate()
                try:p.wait(timeout=8)
                except subprocess.TimeoutExpired:p.kill();p.wait()

def generate(result,limit,log_path,progress):
    with local_server(log_path,progress):
        progress('generation')
        return complete(result,limit)
