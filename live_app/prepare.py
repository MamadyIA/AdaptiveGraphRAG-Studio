"""Explicit, selective download. No generation weights are downloaded."""
import os
os.environ.setdefault('HF_HUB_DISABLE_XET','1')
os.environ.setdefault('HF_HUB_DISABLE_TELEMETRY','1')
from pathlib import Path
import json
import shutil
from .settings import HF, ROOT, sha_file, BUNDLE, BUNDLE_SHA
from rag_engine.config import BASE

SPECS = {
 'embedding': (BASE['embedding_model'], BASE['embedding_revision'], ['*.json','vocab.txt','1_Pooling/config.json','model.safetensors'], ['config.json','model.safetensors','modules.json','1_Pooling/config.json','tokenizer.json']),
 'reranker': (BASE['reranker_model'], BASE['reranker_revision'], ['*.json','sentencepiece.bpe.model','model.safetensors'], ['config.json','model.safetensors','tokenizer.json']),
 'tokenizer': (BASE['llm_model'], BASE['llm_revision'], ['config.json','tokenizer.json','tokenizer_config.json','vocab.json','merges.txt','chat_template.jinja','special_tokens_map.json'], ['tokenizer.json','tokenizer_config.json']),
}

def verify_prepared():
    manifest = json.loads((HF/'manifest.json').read_text(encoding='utf-8'))
    for key,(repo,rev,_,required) in SPECS.items():
        desc=manifest[key]
        if desc['repo']!=repo or desc['revision']!=rev or not set(required)<=set(desc['files']):
            raise RuntimeError('Manifeste des modeles incompatible: '+key)
        for name,d in desc['files'].items():
            path=HF/key/name
            if not path.is_file() or path.stat().st_size!=d['bytes'] or sha_file(path)!=d['sha256']:
                raise RuntimeError('Fichier modele absent ou modifie: '+key+'/'+name)
    return manifest

def main():
    from huggingface_hub import snapshot_download
    if not BUNDLE.is_file() or sha_file(BUNDLE)!=BUNDLE_SHA:
        raise RuntimeError('Archive de ressources originale absente ou modifiee.')
    HF.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(ROOT).free < 3*1024**3:
        raise RuntimeError('Moins de 3 Gio libres. Libere de la place avant le telechargement.')
    manifest={}
    for key,(repo,revision,patterns,required) in SPECS.items():
        folder=HF/key
        print(f'Preparation {key}: {repo}@{revision}',flush=True)
        snapshot_download(repo_id=repo,revision=revision,local_dir=folder,allow_patterns=patterns,max_workers=2)
        for name in required:
            if not (folder/name).is_file(): raise RuntimeError('Fichier requis absent: '+key+'/'+name)
        # No model weights in tokenizer directory; only one safetensors copy per BGE.
        paths=[p for p in folder.rglob('*') if p.is_file() and '.cache' not in p.parts]
        if key=='tokenizer' and any(p.suffix in ('.safetensors','.bin','.gguf','.pt') for p in paths):
            raise RuntimeError('Poids de generation inattendus dans le dossier tokenizer.')
        manifest[key]={'repo':repo,'revision':revision,'files':{p.relative_to(folder).as_posix():{'bytes':p.stat().st_size,'sha256':sha_file(p)} for p in paths}}
    tmp=HF/'manifest.tmp';tmp.write_text(json.dumps(manifest,indent=2),encoding='utf-8');tmp.replace(HF/'manifest.json')
    verify_prepared()
    print('Modeles de recherche verifies. Aucun poids Qwen 7B telecharge.')

if __name__=='__main__': main()
