"""Private reproducible graph construction and paired exploratory retrieval.
Original bundle read-only; no model or answer/evidence reference used to build graph.
"""
from __future__ import annotations
import argparse,bisect,csv,io,json,sqlite3,time,zipfile
from collections import Counter
from pathlib import Path
import numpy as np
from scipy.sparse import coo_matrix,diags
from scipy.sparse.csgraph import connected_components
from .protocol import *
ROOT=Path(__file__).resolve().parents[1]
DEFAULT_BUNDLE=ROOT/'data'/'AdaptiveGraphRAG_Studio_Resources.zip'
DEFAULT_OUT=ROOT/'data'/'graph_lab_v1'
def require(ok,msg):
    if not ok:raise ValueError(msg)
def load_archive(bundle):
    raw=Path(bundle).read_bytes();require(sha(raw)==BUNDLE_SHA,'Archive Studio non conforme')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:raw=z.read('archives/AdaptiveGraphRAG_Resultats_Complets.zip')
    require(sha(raw)==ARCHIVE_SHA,'Archive récupération non conforme');return zipfile.ZipFile(io.BytesIO(raw))
def one(z,suffix):
    names=[n for n in z.namelist() if n.endswith(suffix)];require(len(names)==1,suffix);return z.read(names[0])
def load_corpus(z):
    import pyarrow.parquet as pq
    raw=one(z,'/02_vector_rag/chunks.parquet');require(sha(raw)==PARQUET_SHA,'Parquet non conforme');return pq.read_table(io.BytesIO(raw)).to_pylist()
def write_json(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')

def create_graph(z,rows,db,audit_path):
    require(sha(one(z,'/02_vector_rag/chunks.parquet'))==PARQUET_SHA,'Parquet non conforme')
    records=[r for n in sorted(z.namelist()) if '/shards/batch_' in n and n.endswith('.json') for r in json.loads(z.read(n))['records']]
    lookup={r['chunk_id']:r for r in rows};require(len(rows)==len(lookup)==len(records)==4319 and set(lookup)=={r['chunk_id'] for r in records},'Inventaire passages')
    counts=Counter();cmp_count=0
    for r in records:
        row=lookup[r['chunk_id']];text=row['text'];require((row['domain'],row['source'])==(r['domain'],r['source']) and len(text)==row['end_char']-row['start_char'],'Identité passage')
        for field,value in [('mentions','entity'),('relations','evidence')]:
            for m in r[field]:
                require(0<=m['start_char']<m['end_char']<=len(text) and text[m['start_char']:m['end_char']]==m[value],f'Offset {r["chunk_id"]} {field}');counts[field]+=1
    for n in z.namelist():
        if n.endswith('/contexts.json'):
            for c in json.loads(z.read(n)):
                for s in c['sources']:
                    require(lookup[s['chunk_id']]['text']==s['text'],'Divergence texte archivé');cmp_count+=1
    require(counts=={'mentions':274354,'relations':7939},'Inventaire liens')
    db.executescript('''
    PRAGMA journal_mode=DELETE; PRAGMA synchronous=OFF;
    CREATE TABLE nodes(id INTEGER PRIMARY KEY,key TEXT UNIQUE NOT NULL,kind TEXT,domain TEXT,source TEXT,label TEXT,mask INTEGER);
    CREATE TABLE chunks(id TEXT PRIMARY KEY,node INTEGER UNIQUE,domain TEXT,source TEXT,number INTEGER,start_char INTEGER,end_char INTEGER,token_count INTEGER,text TEXT);
    CREATE TABLE units(id INTEGER PRIMARY KEY,chunk_id TEXT,start_char INTEGER,end_char INTEGER);
    CREATE TABLE mentions(chunk_id TEXT,entity INTEGER,unit INTEGER,start_char INTEGER,end_char INTEGER,type TEXT);
    CREATE TABLE claims(id TEXT PRIMARY KEY,chunk_id TEXT,node INTEGER UNIQUE,subject INTEGER,object INTEGER,unit INTEGER,predicate TEXT,family TEXT,evidence TEXT,start_char INTEGER,end_char INTEGER,flags TEXT,active INTEGER);
    CREATE TABLE links(u INTEGER,v INTEGER,kind TEXT,mask INTEGER,forward REAL,reverse REAL,PRIMARY KEY(u,v,kind));
    CREATE TABLE audit(sample_id INTEGER PRIMARY KEY,claim_id TEXT UNIQUE,verdict TEXT,justification TEXT);
    CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);
    ''')
    nodes=[];ids={};edges={};chunk_rows=[];unit_rows=[];mention_rows=[];claims=[]
    def node(key,kind,d,s,label,mask):
        if key not in ids:ids[key]=len(nodes);nodes.append((len(nodes),key,kind,d,s,label,mask))
        return ids[key]
    def add(u,v,k,mask,fwd,rev):
        if u==v:return
        if k=='syntax' and u>v:u,v=v,u
        key=(u,v,k)
        if key in edges:
            old=edges[key];require(old[1:]==(fwd,rev),'Poids contradictoires');edges[key]=(old[0]|mask,fwd,rev)
        else:edges[key]=(mask,fwd,rev)
    def ent(r,m):return node('entity:'+json.dumps([r['domain'],r['source'],m['key']],ensure_ascii=False),'entity',r['domain'],r['source'],m['entity'],ALL)
    df=Counter();dn=Counter(r['domain'] for r in records)
    for r in records:
        for key in {m['key'] for m in r['mentions']}:df[r['domain'],key]+=1
    def idf(d,key):return float(1+np.log((dn[d]+1)/(df[d,key]+1)))
    flag_counts=Counter();families=Counter();retained=Counter();raw_counts=Counter()
    for r in sorted(records,key=lambda x:x['chunk_id']):
        cid,d,s=r['chunk_id'],r['domain'],r['source'];row=lookup[cid];text=row['text'];cn=node('chunk:'+cid,'chunk',d,s,cid,ALL)
        doc=node('doc:'+json.dumps([d,s]),'document',d,s,s,24);add(doc,cn,'containment',24,0.,0.)
        chunk_rows.append((cid,cn,d,s,row['chunk_number'],row['start_char'],row['end_char'],row['token_count'],text))
        protected=[(m['start_char'],m['end_char']) for f in ('mentions','relations') for m in r[f]]
        spans=units(text,protected);starts=[a for a,b in spans];un=[]
        for a,b in spans:
            u=node(f'unit:{cid}:{a}:{b}','unit',d,s,f'{cid} [{a}:{b}]',24);un.append(u);unit_rows.append((u,cid,a,b));add(u,cn,'unit_in',24,1.,.5)
        def unit(a,b):
            j=bisect.bisect_right(starts,a)-1;require(j>=0 and spans[j][0]<=a<b<=spans[j][1],'Unité ne contient pas la preuve');return un[j]
        entity={}
        for m in r['mentions']:
            a,b=m['start_char'],m['end_char'];e=ent(r,m);entity[m['key']]=e;u=unit(a,b);w=idf(d,m['key']);add(e,cn,'mention',ALL,1.,w);add(e,u,'unit_mention',24,.5,.5*w);mention_rows.append((cid,e,u,a,b,m['entity_type']))
        for i,m in enumerate(r['relations']):
            rid=f'{cid}#{i}';a,b=m['start_char'],m['end_char'];u=unit(a,b);sub,obj=entity[m['subject_key']],entity[m['object_key']];f=flags(m['evidence']);active=not f;fam=family(m['relation']);flag_counts.update(f.keys());families[fam]+=1;raw_counts[d]+=1;retained[d]+=int(active)
            claim=node('claim:'+rid,'claim',d,s,m['relation'],16 if active else 0)
            add(sub,obj,'syntax',2|(28 if active else 0),.25,.25)
            if active:
                add(sub,claim,'claim_subject',16,.25,.25);add(obj,claim,'claim_object',16,.25,.25);add(claim,u,'claim_evidence',16,.5,.25)
            claims.append((rid,cid,claim,sub,obj,u,m['relation'],fam,m['evidence'],a,b,json.dumps(f,ensure_ascii=False),int(active)))
    db.executemany('INSERT INTO nodes VALUES(?,?,?,?,?,?,?)',nodes)
    db.executemany('INSERT INTO chunks VALUES(?,?,?,?,?,?,?,?,?)',chunk_rows)
    db.executemany('INSERT INTO units VALUES(?,?,?,?)',unit_rows)
    db.executemany('INSERT INTO mentions VALUES(?,?,?,?,?,?)',mention_rows)
    db.executemany('INSERT INTO claims VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',claims)
    db.executemany('INSERT INTO links VALUES(?,?,?,?,?,?)',((u,v,k,*vdata) for (u,v,k),vdata in sorted(edges.items())))
    db.executescript('CREATE INDEX chunks_domain_source ON chunks(domain,source,number); CREATE INDEX mentions_chunk ON mentions(chunk_id); CREATE INDEX units_chunk ON units(chunk_id); CREATE INDEX claims_chunk ON claims(chunk_id); CREATE INDEX links_v ON links(v);')
    require(sum(n[2]=='entity' for n in nodes)==104080,'Nombre entités')
    audit=[];by_claim={c[0]:c for c in claims};audit_table=Counter()
    with open(audit_path,encoding='utf-8-sig',newline='') as f:
        for a in csv.DictReader(f):
            c=by_claim[a['id']];require(a['evidence']==c[8] and a['relation']==c[6] and a['label'] in ('S','A','I','U'),'Audit différent');audit.append((int(a['sample_id']),a['id'],a['label'],a['motif']));audit_table[(a['label'],'retained' if c[-1] else 'flagged')]+=1
    require(len(audit)==300 and len({a[1] for a in audit})==300,'Échantillon audit')
    db.executemany('INSERT INTO audit VALUES(?,?,?,?)',audit)
    p=protocol();p['fingerprint']=fingerprint(p);db.execute('INSERT INTO meta VALUES(?,?)',('protocol',json.dumps(p,ensure_ascii=False)));db.commit();require(db.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Intégrité SQLite')
    print('Graphe construit:',len(nodes),'noeuds catalogue;',len(edges),'liens typés; unités',len(unit_rows),flush=True)
    summary={'protocol':p,'integrity':{'chunks':4319,'documents':21,'mentions_verified':counts['mentions'],'relations_verified':counts['relations'],'archived_context_text_checks':cmp_count,'offset_errors':0,'entities':104080},'catalog':{'nodes':dict(Counter(n[2] for n in nodes)),'links':dict(Counter(k[2] for k in edges)),'raw_claims':len(claims),'retained_claims':sum(retained.values()),'flagged_claims':len(claims)-sum(retained.values()),'flags':dict(flag_counts),'families':dict(families),'retained_by_domain':dict(retained),'raw_by_domain':dict(raw_counts)},'audit':{'kind':'Annotation IA unique antérieure; descriptif, non indépendant','counts':[{'verdict':v,'retained':audit_table[v,'retained'],'flagged':audit_table[v,'flagged']} for v in ['S','A','I','U']]}}
    return nodes,edges,lookup,summary

def topology(adj):
    a=adj.copy();a.data[:]=1.;a=a.maximum(a.T).tocsr();a.setdiag(0);a.eliminate_zeros();deg=np.diff(a.indptr);n=len(deg);m=int(a.nnz//2);nc,labels=connected_components(a,directed=False);sizes=np.bincount(labels).astype('int64');pairs=int(np.sum(sizes*(sizes-1)))
    order=np.lexsort((np.arange(n),-deg));keep=np.ones(n,bool);keep[order[:int(n*.05)]]=False;_,labels2=connected_components(a[keep][:,keep],directed=False);s2=np.bincount(labels2).astype('int64');remaining=int(np.sum(s2*(s2-1)))
    return {'nodes':n,'simple_edges':m,'mean_degree':2*m/n,'density':2*m/(n*(n-1)) if n>1 else 0.,'components':int(nc),'largest_component':int(sizes.max()),'degree_one':int((deg==1).sum()),'isolates':int((deg==0).sum()),'max_degree':int(deg.max()),'pairs_retained_targeted_5pct':remaining/pairs if pairs else None}

def experiments(z,nodes,edges,lookup,summary):
    qrows=json.loads(one(z,'/final_retrieval_cpu_v1/test_questions.json'));contexts=json.loads(one(z,'/final_retrieval_cpu_v1/contexts.json'));archived={c['uid']:c for c in contexts if c['system']=='vector'};require(len(archived)==len(qrows)==80,'Rejeu graines');text_terms={k:terms(v['text']) for k,v in lookup.items()};raw=[];top=[]
    for d in ['novel','medical']:
        questions=[q for q in qrows if q['domain']==d];reference=[[terms(e) for e in q['evidence'] if terms(e)] for q in questions]
        for g,bit in BITS.items():
            active=[n for n in nodes if n[3]==d and n[2]!='document' and n[6]&bit];idx={n[0]:i for i,n in enumerate(active)};chunks=sorted((n[1][6:],i) for i,n in enumerate(active) if n[2]=='chunk');positions=dict(chunks);r=[];c=[];v=[];kinds=Counter()
            for (u,w,k),(mask,fwd,rev) in edges.items():
                if mask&bit and u in idx and w in idx and fwd>0:r.extend([idx[u],idx[w]]);c.extend([idx[w],idx[u]]);v.extend([fwd,rev]);kinds[k]+=1
            adj=coo_matrix((v,(r,c)),shape=(len(active),len(active)),dtype=np.float64).tocsr();adj.sum_duplicates();t=topology(adj);t.update({'domain':d,'variant':g,'node_types':dict(Counter(n[2] for n in active)),'typed_links':dict(kinds)});top.append(t)
            out=np.asarray(adj.sum(axis=1)).ravel();inv=np.divide(1,out,out=np.zeros_like(out),where=out>0);transition=(diags(inv)@adj).T.tocsr();dangling=out==0
            p=np.zeros((len(active),len(questions)),dtype=np.float64)
            for j,q in enumerate(questions):
                for s in archived[q['uid']]['sources']:p[positions[s['chunk_id']],j]+=1/int(s['rank'])
            p/=p.sum(axis=0);scores=p.copy()
            for step in range(1,151):
                new=.85*(transition@scores+p*scores[dangling].sum(axis=0))+.15*p;res=np.abs(new-scores).sum(axis=0);scores=new
                if np.all(res<=1e-7):break
            require(np.isfinite(scores).all() and np.allclose(scores.sum(axis=0),1),'Masse PPR')
            ci=np.array([i for _,i in chunks]);names=[cid for cid,_ in chunks]
            for j,q in enumerate(questions):
                ranking=np.argsort(-scores[ci,j],kind='stable');ids=[names[i] for i in ranking[:10] if scores[ci[i],j]>0];rr=next((1/(k+1) for k,cid in enumerate(ids) if lookup[cid]['source']==q['source']),0.);lex=[max((len(e&text_terms[cid])/len(e) for cid in ids),default=0.) for e in reference[j]];raw.append({'uid':q['uid'],'domain':d,'label':q['label'],'variant':g,'overlap':float(np.mean(lex)) if lex else None,'source_hit':int(rr>0),'mrr':rr,'count':len(ids),'new_passages':len(set(ids)-{s['chunk_id'] for s in archived[q['uid']]['sources']}),'converged':bool(res[j]<=1e-7)})
            print(d,g,'nodes',len(active),'edges',t['simple_edges'],'iterations',step,'converged',sum(res<=1e-7),'/',len(questions),flush=True)
            del adj,transition,p,scores,new
    groups=[];baseline={r['uid']:r for r in raw if r['variant']=='G1'}
    for d in ['all','novel','medical']:
        for label in ['all','fact_retrieval','complex_reasoning','contextual_summarize','creative_generation']:
            for g in VARIANTS:
                a=[r for r in raw if r['variant']==g and (d=='all' or r['domain']==d) and (label=='all' or r['label']==label)];over=[r['overlap'] for r in a if r['overlap'] is not None];deltas=[r['overlap']-baseline[r['uid']]['overlap'] for r in a if r['overlap'] is not None and baseline[r['uid']]['overlap'] is not None];groups.append({'domain':d,'label':label,'variant':g,'n':len(a),'overlap':float(np.mean(over)) if over else None,'paired_delta_vs_G1':float(np.mean(deltas)) if deltas else None,**{k:float(np.mean([r[k] for r in a])) for k in ['source_hit','mrr','count','new_passages']},'converged':sum(r['converged'] for r in a)})
    summary['topology']=top;summary['retrieval']=groups;summary['experiment']={'observations':len(raw),'questions':80,'variants':5,'mode':'exploratory_replayed_vector_seeds','all_converged':all(r['converged'] for r in raw),'new_generation':False};return summary

def build(bundle,out,audit,*,corpus_override=None):
    """Internal corpus_override is for verified recovery only; CLI uses PyArrow."""
    out=Path(out);out.mkdir(parents=True,exist_ok=True);tmp=out/'lab.sqlite.building';require(not tmp.exists(),'Construction incomplète: inspecter lab.sqlite.building');start=time.perf_counter()
    with load_archive(bundle) as z:
        rows=load_corpus(z) if corpus_override is None else corpus_override;db=sqlite3.connect(tmp)
        try:nodes,edges,lookup,s=create_graph(z,rows,db,audit)
        finally:db.close()
        s=experiments(z,nodes,edges,lookup,s)
    s['build_seconds']=round(time.perf_counter()-start,2);s['corpus_decoder']='pyarrow' if corpus_override is None else 'strict frozen Snappy/Parquet recovery; all offsets and archived texts checked';write_json(out/'summary.json.building',s);manifest={'version':VERSION,'source_sha256':BUNDLE_SHA,'protocol_sha256':s['protocol']['fingerprint'],'files':{'lab.sqlite':sha(tmp.read_bytes()),'summary.json':sha((out/'summary.json.building').read_bytes())}};write_json(out/'manifest.json.building',manifest)
    tmp.replace(out/'lab.sqlite');(out/'summary.json.building').replace(out/'summary.json');(out/'manifest.json.building').replace(out/'manifest.json');print('Construction terminée:',out,flush=True);return s

def main():
    p=argparse.ArgumentParser();p.add_argument('--bundle',type=Path,default=DEFAULT_BUNDLE);p.add_argument('--out',type=Path,default=DEFAULT_OUT);p.add_argument('--audit',type=Path,default=DEFAULT_OUT/'relations_annotees.csv');a=p.parse_args();build(a.bundle,a.out,a.audit)
if __name__=='__main__':main()
