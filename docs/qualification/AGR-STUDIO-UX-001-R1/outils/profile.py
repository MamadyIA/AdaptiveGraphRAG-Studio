import json
from pathlib import Path
import runpy
import sys
from time import perf_counter

root=Path.cwd()
sys.path.insert(0,str(root))
from dashboard_app.analytics import build_home_scope, cached_scope
from rag_engine.resources import ResourceStore

store=ResourceStore(root/'data/AdaptiveGraphRAG_Studio_Resources.zip')
archived_scope=runpy.run_path(str(root/'.cache/agr-ux-r1/backup/dashboard_app/analytics.py'))['build_scope']
data={'before_ms':[],'after_ms':[],'report_ms':[]}
for _ in range(5):
    start=perf_counter()
    before=archived_scope(store)
    data['before_ms'].append(round((perf_counter()-start)*1000,2))
    start=perf_counter()
    after=build_home_scope(store)
    data['after_ms'].append(round((perf_counter()-start)*1000,2))
    assert before['systems']==after['systems'] and before['scope']==after['scope']
    start=perf_counter()
    report=cached_scope(store,{},report=True)
    data['report_ms'].append(round((perf_counter()-start)*1000,2))
    assert report['paired']==[row for row in before['paired']
                              if row['baseline']=='vector' and row['metric'] in ('rouge_l_local','total_tokens')]
(root/'.cache/agr-ux-r1/evidence/cpu-home.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
print('Mesure Python du calcul accueil/intervalle archivé terminée.')
