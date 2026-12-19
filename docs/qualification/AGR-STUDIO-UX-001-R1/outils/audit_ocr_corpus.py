import collections
import json
from pathlib import Path
import re
import sqlite3
from contextlib import closing

root=Path.cwd()
out=root/'.cache/agr-ux-r1/evidence'
index=collections.defaultdict(set)

def windows(text, width=9):
    words=re.findall(r'\w+',text.casefold())
    for i in range(len(words)-width+1):
        yield tuple(words[i:i+width])

for image in (out/'image-ocr').glob('*.txt'):
    for window in windows(image.read_text(encoding='utf-8-sig')):
        if sum(map(len,window)) >= 32:
            index[window].add(image.name.removesuffix('.txt').replace('__','/'))

matches=collections.defaultdict(set)
for folder,db,sql,kind in [
    ('graph_lab_v1','lab.sqlite','SELECT domain,text FROM chunks','corpus'),
    ('graph_lab_spacy_v1','graph.sqlite','SELECT domain,evidence FROM relations','preuves G5'),
]:
    path=root/'data'/folder/db
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as database:
        for domain,text in database.execute(sql):
            for window in windows(text):
                for image in index.get(window, ()):
                    matches[image].add(f'{kind} · {domain}')
summary={image:sorted(categories) for image,categories in sorted(matches.items())}
(out/'ocr-corpus-matches.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
print('Captures avec au moins un rapprochement textuel exact de neuf mots :',len(summary))
for key,values in summary.items():
    print(key,' • '.join(values))
