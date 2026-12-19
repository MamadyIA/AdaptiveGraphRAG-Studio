from pathlib import Path
import hashlib,json,subprocess,sys
from importlib import metadata
root = Path.cwd()
files = [
    root/'data/AdaptiveGraphRAG_Studio_Resources.zip',
    *sorted((root/'network_analysis_app/resultats').glob('*')),
    *sorted((root/'rag_engine').glob('*.py')),
    root/'dashboard_app/analytics.py',
    root/'graph_lab_app/build.py', root/'graph_lab_app/protocol.py',
]
for folder in ('graph_lab_v1','graph_lab_spacy_v1'):
    directory=root/'data'/folder
    manifest=directory/'manifest.json'
    files.extend([manifest, *(directory/key for key in json.loads(manifest.read_text(encoding='utf-8'))['files'])])
def digest(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle,'sha256').hexdigest()
result={path.relative_to(root).as_posix():digest(path) for path in files}
for folder in ('data/graph_lab_v1','data/graph_lab_spacy_v1','network_analysis_app/resultats'):
    manifest=json.loads((root/folder/'manifest.json').read_text(encoding='utf-8'))
    for name,sha in manifest.get('files',manifest).items():
        assert result[f'{folder}/{name}']==sha,(folder,name)
assert result['data/AdaptiveGraphRAG_Studio_Resources.zip']=='fbb022ba2ad8e5287e5f2da879415bb929ea0051c06ae48502d7328b1a40793a'
versions={}
for name in ('fastapi','uvicorn','httpx','pytest','numpy','scipy','pandas','networkx'):
    versions[name] = metadata.version(name)
evidence=root/'.cache/agr-ux-r1/evidence'
(evidence/f'integrity-{sys.argv[1]}.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
(evidence/f'environment-{sys.argv[1]}.json').write_text(json.dumps({'python':sys.version,'packages':versions},indent=2)+'\n',encoding='utf-8')
print(len(result),'fichiers empreintes; manifestes et bundle conformes')
