"""Isolated process: verified inputs, lazy models, exits before llama starts."""
import os
os.environ.setdefault('HF_HUB_OFFLINE','1')
os.environ.setdefault('TRANSFORMERS_OFFLINE','1')
os.environ.setdefault('HF_HUB_DISABLE_TELEMETRY','1')
os.environ['TOKENIZERS_PARALLELISM']='false'
for name in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[name]='4'
import sys, json, io, zipfile, hashlib, gc, warnings, time
from contextlib import contextmanager
from pathlib import Path
from .settings import HF, BUNDLE, BUNDLE_SHA, RETRIEVAL_ZIP, RETRIEVAL_SHA, sha_file
from .prepare import verify_prepared

def read_archive():
    if sha_file(BUNDLE)!=BUNDLE_SHA:raise RuntimeError('Archive Studio modifiee.')
    with zipfile.ZipFile(BUNDLE) as outer: raw=outer.read(RETRIEVAL_ZIP)
    if hashlib.sha256(raw).hexdigest()!=RETRIEVAL_SHA:raise RuntimeError('Archive de recherche modifiee.')
    return zipfile.ZipFile(io.BytesIO(raw))

@contextmanager
def retrieval_runtime(domain, progress, *, graph_support=None, reuse_models=False):
    import numpy as np, pandas as pd, torch, faiss, joblib, spacy, sklearn
    from sklearn.exceptions import InconsistentVersionWarning
    from sentence_transformers import SentenceTransformer, CrossEncoder
    from transformers import AutoTokenizer
    from rag_engine import frozen_core as c
    torch.set_num_threads(4)
    if torch.get_num_interop_threads()!=1:torch.set_num_interop_threads(1)
    faiss.omp_set_num_threads(4)
    if sklearn.__version__!='1.6.1':raise RuntimeError('scikit-learn 1.6.1 requis pour le classificateur archive.')
    progress('integrity')
    verify_prepared()
    with read_archive() as z:
        base=next(n for n in z.namelist() if n.endswith('/runtime.json')).removesuffix('runtime.json')
        chunks=pd.read_parquet(io.BytesIO(z.read(base+'02_vector_rag/chunks.parquet')))
        if len(chunks)!=4319 or not chunks.chunk_id.is_unique:raise RuntimeError('Corpus incompatible.')
        rows=np.load(io.BytesIO(z.read(base+f'02_vector_rag/faiss_rows_{domain}.npy')),allow_pickle=False)
        index=faiss.deserialize_index(np.frombuffer(z.read(base+f'02_vector_rag/faiss_{domain}.index'),dtype=np.uint8).copy())
        if not (index.d==768 and index.ntotal==len(rows) and np.array_equal(rows,np.flatnonzero(chunks.domain.to_numpy()==domain))):
            raise RuntimeError('Index FAISS/alignement invalide.')
        with warnings.catch_warnings():
            warnings.simplefilter('error',InconsistentVersionWarning)
            # Only deserialize the exact trusted, SHA-256 checked project archive.
            classifier=joblib.load(io.BytesIO(z.read(base+'01_complexity/classifier.joblib')))
    nlp=spacy.load('en_core_web_sm')
    if nlp.meta['version']!='3.8.0':raise RuntimeError('en_core_web_sm 3.8.0 requis.')
    tokenizer=AutoTokenizer.from_pretrained(str(HF/'tokenizer'),local_files_only=True,trust_remote_code=False)
    class EmbedOnce:
        model=None
        def __init__(self):self.key=None;self.value=None
        def encode(self,texts,**kwargs):
            key=tuple(texts)
            if key!=self.key:
                model=self.model or SentenceTransformer(str(HF/'embedding'),device='cpu',local_files_only=True,trust_remote_code=False,model_kwargs={'use_safetensors':True})
                if reuse_models:self.model=model
                model.eval()
                try:self.value=model.encode(texts,**kwargs);self.key=key
                finally:
                    del model
                    if not reuse_models:gc.collect()
            return self.value.copy()
    class RerankOnce:
        model=None
        def predict(self,pairs,**kwargs):
            model=self.model or CrossEncoder(str(HF/'reranker'),device='cpu',max_length=512,activation_fn=torch.nn.Identity(),local_files_only=True,trust_remote_code=False,model_kwargs={'use_safetensors':True})
            if reuse_models:self.model=model
            model.eval()
            try:return model.predict(pairs,**kwargs)
            finally:
                del model
                if not reuse_models:gc.collect()
    class LazyGraph(dict):
        def __contains__(self,key):return key==domain
        def __getitem__(self,key):
            if key!=domain:raise KeyError(key)
            if not dict.__contains__(self,key):
                progress('graph_index')
                with read_archive() as z:
                    names=sorted(n for n in z.namelist() if '/full_v1/shards/' in n and n.endswith('.json'))
                    if len(names)!=17:raise RuntimeError('Shards du graphe incompatibles.')
                    records=[r for name in names for r in json.loads(z.read(name))['records'] if r['domain']==domain]
                if len(records)!=len(rows):raise RuntimeError('Graphe et index non alignes.')
                g=c.build_light_graph(records);del records
                with c.temporary_globals({'G_full':g}):self[key]=c.build_graph_index(key)
                if graph_support is not None:graph_support[key]=g
                del g;gc.collect()
            return dict.__getitem__(self,key)
    patch={'torch':torch,'classifier':classifier,'chunks_df':chunks,'chunk_lookup':chunks.set_index('chunk_id',drop=False),'embedding_model':EmbedOnce(),'faiss_indexes':{domain:index},'index_rows':{domain:rows},'nlp':nlp,'llm_tokenizer':tokenizer,'reranker':RerankOnce(),'graph_indexes':LazyGraph(),'RERANK_BATCH_SIZE':1}
    with c.temporary_globals(patch):
        yield tokenizer

def run(question,domain,progress):
    from .policy import retrieve
    from rag_engine.config import BASE
    with retrieval_runtime(domain,progress) as tokenizer:
        result=retrieve(question,domain,progress)
        result['prompt']=tokenizer.apply_chat_template(result.pop('messages'),tokenize=False,add_generation_prompt=True)
    result['retrieval_model_revisions']={'embedding':BASE['embedding_revision'],'reranker':BASE['reranker_revision'],'tokenizer':BASE['llm_revision']}
    import importlib.metadata as md
    result['versions']={name:md.version(name) for name in ('torch','sentence-transformers','transformers','faiss-cpu','spacy','scikit-learn')}
    return result

def main():
    task_path,out_path,status_path=map(Path,sys.argv[1:4])
    task=json.loads(task_path.read_text(encoding='utf-8'))
    def progress(stage):
        temp=status_path.with_suffix('.tmp');temp.write_text(stage,encoding='utf-8');temp.replace(status_path)
    start=time.perf_counter()
    result=run(task['question'],task['domain'],progress)
    result['worker_s']=time.perf_counter()-start
    out_path.write_text(json.dumps(result,ensure_ascii=False,allow_nan=False),encoding='utf-8')
if __name__=='__main__':main()
