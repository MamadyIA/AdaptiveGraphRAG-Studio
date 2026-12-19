import hashlib
import json
from pathlib import Path
import sys
from itertools import product
from urllib.parse import urlencode

sys.path.insert(0,str(Path.cwd()))

from fastapi.testclient import TestClient
from dashboard_app.server import create_app
from rag_engine.config import LABELS

target = Path('.cache/agr-ux-r1/evidence')
paths = ['/api/dashboard/overview','/api/experiments','/api/scientific-report','/api/network-analysis',
         '/api/graph-lab/summary','/api/graph-lab/g5/summary','/api/graph-lab/results.csv']
for domain,label in product([None,'novel','medical'],[None,*LABELS]):
    query = urlencode({k:v for k,v in (('domain',domain),('label',label)) if v})
    paths.append('/api/dashboard/scope' + ('?' + query if query else ''))

with TestClient(create_app(testing=True)) as client:
    hashes={}
    for path in paths:
        response=client.get(path)
        assert response.status_code==200,(path,response.status_code)
        body=(json.dumps(response.json(),sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
              if not path.endswith('.csv') else response.content)
        hashes[path]=hashlib.sha256(body).hexdigest()
    aggregate=client.get('/api/dashboard/scope').json()
    systems={item['system']:item for item in aggregate['systems']}
    d2, v=systems['adaptive_d2'],systems['vector']
    validation=next(item for item in client.get('/api/dashboard/overview').json()['classification'] if item['model']=='tfidf_logreg')
    overview={
        **aggregate['scope'],
        'token_savings_pct':100*(1-d2['total_tokens']/v['total_tokens']),
        'd2_rouge_l_pct':d2['rouge_l_local'],'vector_rouge_l_pct':v['rouge_l_local'],
        'validation_n':validation['n'],'accuracy_pct':100*validation['accuracy'],'macro_f1_pct':100*validation['macro_f1'],
    }
(target/f'api-hashes-{sys.argv[1]}.json').write_text(json.dumps(hashes,indent=2)+'\n',encoding='utf-8')
(target/f'reference-metrics-{sys.argv[1]}.json').write_text(json.dumps(overview,indent=2)+'\n',encoding='utf-8')
print(len(hashes), 'réponses archivées empreintées')
