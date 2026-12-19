import io
import json
from pathlib import Path
import re
import subprocess
import sys

root = Path.cwd()
sys.path.insert(0,str(root))
sys.path.insert(0,str(root/'.cache/agr-ux-r1/python-audit'))

from pypdf import PdfReader
from rag_engine.resources import ResourceStore

def git(*args):
    return subprocess.check_output(['git',*args])

def normalized(text):
    return ' '.join(re.findall(r'\w+',text.casefold()))

store=ResourceStore(root/'data/AdaptiveGraphRAG_Studio_Resources.zip')
secrets = re.compile(
    rb'gh[pousr]_[0-9A-Za-z]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|hf_[A-Za-z0-9]{24,}|'
    rb'AKIA[A-Z0-9]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|https?://[^/\s:@]+:[^/\s@]+@')
private_paths = re.compile(r'(^|/)(models|llama_cpp|human_exports|secrets)/|\.(sqlite[^/]*|db|gguf|parquet|zip|pem|key)$|'
                           r'(^|/)(private_mapping|retrieval_private)\.json$|(^|/)human_blind_sample')
text_types={'.md','.txt','.json','.tsv','.csv','.py','.js','.cjs','.html','.css','.yml','.yaml','.cmd'}
reserved_ids=tuple(item.encode() for item in store.reserved_uids if len(item)>=8)
blind_ids=tuple(item.encode() for item in store._blind if len(item)>=8)
reference_answers=tuple(
    normalized(item['answer']) for item in store.questions.values()
    if isinstance(item.get('answer'),str) and len(normalized(item['answer']))>=32
)
reserved_prompts=tuple(
    normalized(store.questions[key]['question']) for key in store.reserved_uids
    if len(normalized(store.questions[key]['question']))>=24
)

commits = git('rev-list','--all').decode().splitlines()
objects = {}
for commit in commits:
    for row in git('ls-tree','-rz',commit).split(b'\x00'):
        if not row:
            continue
        spec,path=row.split(b'\t',1)
        mode,typ,sha=spec.decode().split()
        if typ=='blob':
            objects.setdefault(sha,set()).add(path.decode('utf-8'))
result={'commits':len(commits),'blobs':len(objects),'files':{},'pdfs':{},'images':[],'findings':{}}

def record(text, binary, name, category):
    plain = normalized(text)
    flags = []
    if secrets.search(binary):
        flags.append('credential-pattern')
    if any(key in binary for key in reserved_ids):
        flags.append('reserved-id')
    if any(key in binary for key in blind_ids):
        flags.append('blind-id')
    if any(prompt in plain for prompt in reserved_prompts):
        flags.append('reserved-prompt-exact')
    if any(answer in plain for answer in reference_answers):
        flags.append('reference-answer-exact')
    if flags:
        for flag in flags:
            result['findings'].setdefault(flag,[]).append({'path':name,'source':category})

for sha,paths in sorted(objects.items()):
    for name in sorted(paths):
        suffix=Path(name).suffix.lower() or '(none)'
        result['files'].setdefault(suffix,[]).append(name)
        if private_paths.search(name):
            result['findings'].setdefault('restricted-path',[]).append({'path':name,'source':'git'})
        if suffix in {'.png','.webp','.jpg','.jpeg'}:
            result['images'].append(name)
            continue
        if suffix not in text_types and suffix != '.pdf':
            continue
        raw=git('cat-file','blob',sha)
        if suffix == '.pdf':
            reader=PdfReader(io.BytesIO(raw))
            text=' '.join(page.extract_text() for page in reader.pages)
            labels=[link.get_object().get('/A',{}).get('/URI','') for page in reader.pages for link in page.get('/Annots',[]) if getattr(link,'get_object',None)]
            text+=' '+' '.join(str(value) for value in labels)
            result['pdfs'][name]={'pages':len(reader.pages),'extracted_characters':len(text),'annotations':len(labels)}
            raw=text.encode()
        else:
            text=raw.decode('utf-8',errors='replace')
        record(text,raw,name,'git')

ocr = root/'.cache/agr-ux-r1/evidence/image-ocr'
for path in ocr.glob('*.txt'):
    text=path.read_text(encoding='utf-8-sig')
    record(text,text.encode(),path.name.removesuffix('.txt').replace('__','/'),'image-ocr')
result['ocr_images']=len(list(ocr.glob('*.txt')))
result['files']={kind:len(set(names)) for kind,names in result['files'].items()}
result['images']=sorted(set(result['images']))
for name,findings in result['findings'].items():
    result['findings'][name]=sorted({item['path']+' ['+item['source']+']' for item in findings})
target=root/'.cache/agr-ux-r1/evidence/history-review.json'
target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('Commit(s), blobs, PDF, images, OCR:',result['commits'],result['blobs'],len(result['pdfs']),len(result['images']),result['ocr_images'])
print('Indicateurs:', {name:len(items) for name,items in result['findings'].items()})
