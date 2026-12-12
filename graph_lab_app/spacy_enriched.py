"""G5: deterministic rule-based enrichment with fixed archived mentions.
Run with the existing Studio .venv_live, no LLM or embedding download.
Only new private files are written; G0-G4 remain unchanged.
"""
from __future__ import annotations
import argparse, collections, hashlib, html, io, json, re, sqlite3, time, unicodedata, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'data' / 'graph_lab_v1'
OUT = ROOT / 'data' / 'graph_lab_spacy_v1'
BUNDLE = ROOT / 'data' / 'AdaptiveGraphRAG_Studio_Resources.zip'
BUNDLE_SHA = 'fbb022ba2ad8e5287e5f2da879415bb929ea0051c06ae48502d7328b1a40793a'
CORPUS_SHA = 'fceaee99095ce63d44fbb411bb780351e0670e8be5d5b3ba97870d8391c50ae3'
MODEL_VERSION = '3.8.0'
VERSION = 'G5-spacy-rules-v1'
SUBJECT = {'nsubj', 'csubj'}
PASSIVE = {'nsubjpass', 'nsubj:pass'}
OBJECT = {'dobj', 'obj'}
MODAL = {'can','could','may','might','must','shall','should','will','would'}
NEGATIVE = {'no','not','never','neither','nor','nothing','nobody','none'}
# Conservative predicate/preposition combinations, not arbitrary co-occurrence.
PREPOSITIONS = {
 'work':{'for','with','at','in','on'}, 'live':{'in','at','with'}, 'reside':{'in','at'},
 'belong':{'to'}, 'depend':{'on','upon'}, 'consist':{'of'}, 'refer':{'to'},
 'participate':{'in'}, 'contribute':{'to'}, 'lead':{'to'}, 'result':{'in','from'},
 'suffer':{'from'}, 'die':{'of','from','in'}, 'recover':{'from'}, 'respond':{'to'},
 'interact':{'with'}, 'associate':{'with'}, 'relate':{'to'}, 'differ':{'from'},
 'travel':{'to','from'}, 'go':{'to','from'}, 'come':{'to','from'}, 'arrive':{'at','in'},
 'move':{'to','from','into'}, 'return':{'to','from'}, 'leave':{'for'}, 'stay':{'in','at','with'},
 'talk':{'to','with','about'}, 'speak':{'to','with','about'}, 'listen':{'to'},
 'look':{'at','for','after'}, 'care':{'for','about'}, 'marry':{'to'},
 'fight':{'against','with','for'}, 'meet':{'with'}, 'collaborate':{'with'},
 'locate':{'in','at'}, 'base':{'in','on'}, 'include':{'in'}, 'contain':{'in'},
 'treat':{'with','for'}, 'diagnose':{'with','as'}, 'test':{'for'}, 'screen':{'for'},
 'recommend':{'for'}, 'prescribe':{'for','to'}, 'use':{'for','in'}, 'prevent':{'from'},
 'increase':{'in'}, 'decrease':{'in'}, 'reduce':{'by'}, 'spread':{'to','from'},
 'develop':{'in'}, 'form':{'in'}, 'occur':{'in'}, 'protect':{'from','against'},
 'compare':{'with','to'}, 'bind':{'to'}, 'convert':{'to','into'}, 'connect':{'to','with'},
 'divide':{'into'}, 'compose':{'of'}, 'provide':{'for'}, 'agree':{'with','on','to'}
}
NOMINAL_OF = {'part','member','cause','effect','result','risk','type','kind','symptom','sign','component','owner','brother','sister','son','daughter','father','mother','wife','husband','friend','leader','president','director','author','teacher','student','capital','city','treatment','diagnosis','history','stage','name'}
REPORTING = {'say','tell','report','believe','think','suppose','claim','allege','suspect','suggest','seem','appear'}
QUALIFIERS = {
 'conditional': re.compile(r'\b(if|unless|provided that|depending on|in case|as long as)\b',re.I),
 'uncertainty': re.compile(r'\b(may|might|could|possibly|possible|likely|unlikely|perhaps|probably|potentially|seem\w*|appear\w*)\b',re.I),
 'reported': re.compile(r'\b(said|says|told|believes?|believed|thinks?|thought|reports?|reported|claims?|claimed|suggests?|suggested)\b',re.I),
 'negation': re.compile(r"\b(no|not|never|neither|nor|without|cannot|none|nothing|nobody)\b|n['’]t\b",re.I),
}

def require(ok, msg):
    if not ok: raise ValueError(msg)

def sha_file(path):
    d=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): d.update(b)
    return d.hexdigest()

def norm(text): return ' '.join(unicodedata.normalize('NFKC',text).casefold().split())
def ro(path):
    c=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True); c.row_factory=sqlite3.Row; return c

def open_base(path):
    path=Path(path); m=json.loads((path/'manifest.json').read_text(encoding='utf-8'))
    require(m['source_sha256']==BUNDLE_SHA,'Source Graph Lab non conforme')
    for name in ('lab.sqlite','summary.json'):
        require(sha_file(path/name)==m['files'][name],f'Empreinte incorrecte: {name}')
    c=ro(path/'lab.sqlite')
    d=hashlib.sha256(); counts=collections.Counter()
    for row in c.execute('SELECT id,domain,source,text FROM chunks ORDER BY id'):
        d.update(json.dumps(list(row),ensure_ascii=False).encode()); d.update(b'\n');counts[row['domain']]+=1
    require(d.hexdigest()==CORPUS_SHA and counts=={'novel':3598,'medical':721},'Corpus différent du corpus historique')
    require(c.execute('SELECT count(*) FROM mentions').fetchone()[0]==274354,'Inventaire des mentions incorrect')
    require(c.execute('SELECT count(*) FROM claims').fetchone()[0]==7939,'Inventaire des relations historiques incorrect')
    return c,m

def lemma(t): return (t.lemma_ or t.lower_).casefold()
def children(t,deps): return [x for x in t.children if x.dep_ in deps]

def extract(doc, mentions):
    """Map archived exact spans to current parse heads. Ambiguous heads are skipped.
    Return candidate relations, not asserted facts, and mapping diagnostics.
    """
    by_head={}; bad=set(); diagnostics=collections.Counter(); rows=[]; seen=set()
    for m in mentions:
        a,b=m['start_char'],m['end_char']; require(doc.text[a:b]==m['text'],'Mention source incohérente')
        span=doc.char_span(a,b,alignment_mode='strict')
        if span is None or not len(span): diagnostics['unmapped_mentions']+=1;continue
        h=span.root.i
        if h in by_head:
            bad.add(h);diagnostics['ambiguous_heads']+=1
        else: by_head[h]=m
    for h in bad:by_head.pop(h,None)
    diagnostics['mapped_heads']=len(by_head)

    def conjunctions(t):
        # Only explicit 'and' coordinations: never assert every branch of an 'or'.
        if any(x.lower_ in {'or','nor'} for x in children(t,{'cc'}) + [z for y in children(t,{'conj'}) for z in children(y,{'cc'})]):return []
        group=[t]; queue=[t];visited={t.i}
        while queue:
            x=queue.pop()
            for y in children(x,{'conj'}):
                cc=[z.lower_ for z in children(x,{'cc'})+children(y,{'cc'})]
                if 'and' in cc and not set(cc)&{'or','nor','but'} and y.i not in visited:
                    visited.add(y.i);group.append(y);queue.append(y)
        return group

    def modifiers(v,s,o):
        modals=sorted({lemma(t) for t in v.children if t.tag_=='MD' or t.lower_ in MODAL and t.dep_.startswith('aux')})
        # Include a shared auxiliary only for an explicit verb coordination.
        if v.dep_=='conj' and v.head.pos_ in {'VERB','AUX'}:
            modals=sorted(set(modals)|{lemma(t) for t in v.head.children if t.tag_=='MD'})
        neg=any(x.dep_=='neg' for x in v.children)
        neg=neg or any(x.lower_ in NEGATIVE for arg in (s,o) for x in [arg,*list(arg.children)])
        if v.dep_=='conj' and any(x.dep_=='neg' for x in v.head.children):
            # Scope is ambiguous, avoid pretending to know the inherited polarity.
            return modals,neg,True
        return modals,neg,False

    def emit(s,v,o,predicate,rule):
        sm,om=by_head.get(s.i),by_head.get(o.i)
        if sm is None or om is None or sm['entity']==om['entity']: return
        sent=v.sent;a,b=sent.start_char,sent.end_char
        if not all(a<=m['start_char']<m['end_char']<=b for m in (sm,om)):return
        ev=doc.text[a:b]; quals={k:sorted({x.group().casefold() for x in p.finditer(ev)}) for k,p in QUALIFIERS.items() if p.search(ev)}
        modals,neg,ambiguous=modifiers(v,s,o)
        if modals:quals['modal_auxiliary']=modals
        if neg:quals['local_negation']=True
        if ambiguous:quals['ambiguous_negation_scope']=True
        pred=' '.join([*modals,*(['not'] if neg else []),predicate]).strip()
        if not pred: return
        key=(sm['entity'],om['entity'],pred,a,b)
        if key in seen:return
        seen.add(key);rows.append({'subject':sm['entity'],'object':om['entity'],'subject_text':sm['text'],'object_text':om['text'],'predicate':pred,'rule':rule,'evidence':ev,'start_char':a,'end_char':b,'subject_start':sm['start_char'],'subject_end':sm['end_char'],'object_start':om['start_char'],'object_end':om['end_char'],'qualifiers':quals})

    def pairs(ss,v,oo,pred,rule,expand=True):
        for s in ss:
            for o in oo:
                for a in conjunctions(s) if expand else [s]:
                    for b in conjunctions(o) if expand else [o]:
                        emit(a,v,b,pred,rule)

    for v in doc:
        if v.pos_ in {'VERB','AUX'}:
            p=lemma(v)
            pas=children(v,PASSIVE)
            subs=children(v,SUBJECT)
            inherited=False
            if not subs and not pas and v.dep_=='conj' and v.head.pos_ in {'VERB','AUX'} and v in conjunctions(v.head):
                subs=children(v.head,SUBJECT);inherited=bool(subs)
            if pas:
                agents=[a for t in v.children if t.dep_=='agent' or t.dep_=='prep' and t.lower_=='by' for a in children(t,{'pobj','obj'})]
                pairs(agents,v,pas,p,'passive_agent')
                for t in children(v,{'prep'}):
                    if t.lower_!='by' and t.lower_ in PREPOSITIONS.get(p,set()):
                        pairs(pas,v,children(t,{'pobj','obj'}),f'be {v.lower_} {t.lower_}','passive_preposition')
            elif subs:
                objs=children(v,OBJECT)
                particle=' '.join(t.lower_ for t in children(v,{'prt'}))
                predicate=' '.join(filter(None,[p,particle]))
                pairs(subs,v,objs,predicate,'coordinated_verb' if inherited else 'active_object')
                if p=='be':
                    pairs(subs,v,children(v,{'attr','oprd'}),'be','nominal_copula')
                    for t in children(v,{'prep'}):
                        if t.lower_ in {'in','at','from','of','with'}:pairs(subs,v,children(t,{'pobj','obj'}),f'be {t.lower_}','copula_preposition')
                # Direct-object plus preposition is often an n-ary assertion. Only
                # extract verb-to-prepositional object when no direct object exists.
                if not objs:
                    for t in children(v,{'prep'}):
                        if t.lower_ in PREPOSITIONS.get(p,set()):pairs(subs,v,children(t,{'pobj','obj'}),f'{p} {t.lower_}','verb_preposition')
        if v.pos_ in {'NOUN','PROPN'}:
            for x in children(v,{'appos'}):emit(v,v,x,'be','apposition')
            for x in children(v,{'poss','nmod:poss'}):emit(x,v,v,'possessive association','possessive')
            # Only nominal relations whose head itself expresses the relation;
            # the nominal head (e.g. 'brother') remains a concept node.
            if lemma(v) in NOMINAL_OF:
                for x in children(v,{'prep'}):
                    if x.lower_=='of':pairs([v],v,children(x,{'pobj','obj'}),'of','nominal_of',False)
    return rows,dict(diagnostics)


def sparse_analysis(c,new_pairs,bundle):
    """Same archived vector seeds and PPR as Graph Lab (not historical 65/35)."""
    import numpy as np
    from scipy.sparse import coo_matrix,diags
    from scipy.sparse.csgraph import connected_components
    from .protocol import terms
    require(sha_file(bundle)==BUNDLE_SHA,'Archive ressources modifiée')
    with zipfile.ZipFile(bundle) as z:
        with zipfile.ZipFile(io.BytesIO(z.read('archives/AdaptiveGraphRAG_Resultats_Complets.zip'))) as a:
            def load(suffix):
                names=[n for n in a.namelist() if n.endswith(suffix)];require(len(names)==1,suffix);return json.loads(a.read(names[0]))
            qs=load('/final_retrieval_cpu_v1/test_questions.json');contexts=load('/final_retrieval_cpu_v1/contexts.json')
    seed={x['uid']:x['sources'] for x in contexts if x['system']=='vector'}
    require(len(qs)==len(seed)==80,'80 graines archivées attendues')
    lookup={r['id']:(r['source'],terms(r['text'])) for r in c.execute('SELECT id,source,text FROM chunks')}
    top=[]; metrics=[]
    for domain in ('novel','medical'):
        nodes=list(c.execute("SELECT id,kind,key FROM nodes WHERE domain=? AND kind IN ('entity','chunk') ORDER BY id",(domain,)))
        ids={r['id']:i for i,r in enumerate(nodes)}; chunks=sorted((r['key'][6:],i) for i,r in enumerate(nodes) if r['kind']=='chunk');positions=dict(chunks)
        m=[];historic=[]
        for e in c.execute("SELECT u,v,kind,forward,reverse FROM links WHERE (mask & 2)!=0 AND kind IN ('mention','syntax')"):
            if e['u'] in ids and e['v'] in ids:
                (m if e['kind']=='mention' else historic).append((ids[e['u']],ids[e['v']],e['forward'],e['reverse']))
        enhanced=[(ids[u],ids[v],.25,.25) for u,v in sorted(new_pairs) if u in ids and v in ids]
        q=[x for x in qs if x['domain']==domain]; n=len(nodes); p=np.zeros((n,len(q)))
        for j,x in enumerate(q):
            for s in seed[x['uid']]:p[positions[s['chunk_id']],j]+=1/int(s['rank'])
        p/=p.sum(axis=0); ci=np.array([i for _,i in chunks]);names=[cid for cid,_ in chunks]
        for variant,relations in [('G1',historic),('G5',enhanced)]:
            r=[];col=[];val=[]
            for u,v,fw,rv in m+relations:r.extend([u,v]);col.extend([v,u]);val.extend([fw,rv])
            a=coo_matrix((val,(r,col)),shape=(n,n),dtype=np.float64).tocsr();a.sum_duplicates()
            simple=a.copy();simple.data[:]=1;simple=simple.maximum(simple.T).tocsr();simple.setdiag(0);simple.eliminate_zeros();degree=np.diff(simple.indptr)
            nc,lab=connected_components(simple,directed=False);sizes=np.bincount(lab);edges=int(simple.nnz//2)
            top.append({'domain':domain,'variant':variant,'nodes':n,'simple_edges':edges,'relation_pairs':len(relations),'mean_degree':2*edges/n,'density':2*edges/(n*(n-1)),'components':int(nc),'largest_component':int(sizes.max()),'max_degree':int(degree.max()),'degree_one':int((degree==1).sum())})
            outgoing=np.asarray(a.sum(axis=1)).ravel();inv=np.divide(1,outgoing,out=np.zeros_like(outgoing),where=outgoing>0);transition=(diags(inv)@a).T.tocsr();dangling=outgoing==0;scores=p.copy()
            for step in range(1,151):
                new=.85*(transition@scores+p*scores[dangling].sum(axis=0))+.15*p;res=np.abs(new-scores).sum(axis=0);scores=new
                if np.all(res<=1e-7):break
            require(np.isfinite(scores).all() and np.allclose(scores.sum(axis=0),1),'Masse PPR')
            for j,x in enumerate(q):
                ranking=np.argsort(-scores[ci,j],kind='stable');selected=[names[i] for i in ranking[:10] if scores[ci[i],j]>0];rr=next((1/(k+1) for k,cid in enumerate(selected) if lookup[cid][0]==x['source']),0.)
                refs=[terms(e) for e in x['evidence'] if terms(e)];cov=[max((len(e&lookup[cid][1])/len(e) for cid in selected),default=0.) for e in refs]
                metrics.append({'uid':x['uid'],'domain':domain,'label':x['label'],'variant':variant,'overlap':float(np.mean(cov)) if cov else None,'source_hit':int(rr>0),'mrr':rr,'converged':bool(res[j]<=1e-7),'selected':selected})
            print(domain,variant,edges,'arêtes;',sum(res<=1e-7),'/',len(q),'PPR convergées',flush=True)
    groups=[]
    for d in ('all','novel','medical'):
        for label in ('all','fact_retrieval','complex_reasoning','contextual_summarize','creative_generation'):
            for v in ('G1','G5'):
                rows=[x for x in metrics if x['variant']==v and (d=='all' or x['domain']==d) and (label=='all' or x['label']==label)]
                groups.append({'domain':d,'label':label,'variant':v,'n':len(rows),**{k:float(np.mean([x[k] for x in rows if x[k] is not None])) for k in ('overlap','source_hit','mrr')},'converged':sum(x['converged'] for x in rows)})
    # Independent check: exact reproduction of G1's stored aggregate.
    return top,groups,metrics


def write_json(path,obj):
    Path(path).write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')

def build(base=BASE,out=OUT,bundle=BUNDLE,check_only=False):
    c,m=open_base(base)
    try:
        if check_only:
            print('Corpus vérifié : 4319 passages, 274354 mentions, 7939 relations historiques.');return
        import spacy
        nlp=spacy.load('en_core_web_sm')
        require(nlp.meta['version']==MODEL_VERSION,'Modèle en_core_web_sm 3.8.0 requis, comme dans le notebook historique')
        require('parser' in nlp.pipe_names,'Analyseur de dépendances absent')
        out=Path(out);out.mkdir(parents=True,exist_ok=True)
        require(not any((out/n).exists() for n in ('graph.sqlite','graph.sqlite.building','summary.json','manifest.json')),'Résultats déjà présents: conserver ou renommer ce dossier avant reconstruction')
        dest=out/'graph.sqlite.building';db=sqlite3.connect(dest); start=time.perf_counter();counts=collections.Counter();rules=collections.Counter();diagnostics=collections.Counter();pairs=set();historical={};qual=collections.Counter()
        try:
            db.executescript('''CREATE TABLE relations(id INTEGER PRIMARY KEY,chunk_id TEXT,domain TEXT,source TEXT,subject INTEGER,object INTEGER,subject_text TEXT,object_text TEXT,predicate TEXT,rule TEXT,evidence TEXT,start_char INTEGER,end_char INTEGER,subject_start INTEGER,subject_end INTEGER,object_start INTEGER,object_end INTEGER,qualifiers TEXT); CREATE TABLE chunks(id TEXT PRIMARY KEY,domain TEXT,source TEXT,relations INTEGER);''')
            historical=dict(c.execute('SELECT domain,count(*) FROM claims JOIN chunks ON claims.chunk_id=chunks.id GROUP BY domain'))
            rows=[dict(r) for r in c.execute('SELECT id,domain,source,text FROM chunks ORDER BY id')]
            # Keep parser's prerequisites. NER is not needed: mentions are frozen.
            disabled=[x for x in ('ner','textcat') if x in nlp.pipe_names]
            with nlp.select_pipes(disable=disabled):
                for i,(doc,row) in enumerate(nlp.pipe(((r['text'],r) for r in rows),as_tuples=True,batch_size=32,n_process=1),1):
                    cid=row['id'];text=row['text'];require(doc.text==text,'Texte altéré')
                    mentions=[]
                    for a in c.execute('SELECT entity,start_char,end_char FROM mentions WHERE chunk_id=?',(cid,)):
                        a=dict(a);a['text']=text[a['start_char']:a['end_char']];mentions.append(a)
                    found,diag=extract(doc,mentions);diagnostics.update(diag);counts[row['domain']]+=len(found);rules.update(r['rule'] for r in found)
                    db.execute('INSERT INTO chunks VALUES(?,?,?,?)',(cid,row['domain'],row['source'],len(found)))
                    for r in found:
                        pairs.add(tuple(sorted((r['subject'],r['object']))));qual.update(r['qualifiers'].keys())
                        db.execute('INSERT INTO relations VALUES(NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(cid,row['domain'],row['source'],r['subject'],r['object'],r['subject_text'],r['object_text'],r['predicate'],r['rule'],r['evidence'],r['start_char'],r['end_char'],r['subject_start'],r['subject_end'],r['object_start'],r['object_end'],json.dumps(r['qualifiers'],ensure_ascii=False)))
                    if i%256==0 or i==len(rows):db.commit();print(f'{i}/{len(rows)} passages | {sum(counts.values())} relations candidates',flush=True)
            extraction_time=time.perf_counter()-start
            db.executescript('CREATE INDEX rel_domain ON relations(domain,rule); CREATE INDEX rel_chunk ON relations(chunk_id);')
            db.commit();require(db.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Base G5 corrompue');require(db.execute('SELECT count(*) FROM chunks').fetchone()[0]==4319,'Extraction incomplète')
        finally:db.close()
        topology,retrieval,metrics=sparse_analysis(c,pairs,bundle)
        old=json.loads((Path(base)/'summary.json').read_text(encoding='utf-8'))
        reference={(r['domain'],r['label']):r for r in old['retrieval'] if r['variant']=='G1'}
        require(all(abs(r[k]-reference[r['domain'],r['label']][k])<1e-10 for r in retrieval if r['variant']=='G1' for k in ('overlap','source_hit','mrr')),'Rejeu G1 différent de Graph Lab v1')
        summary={'version':VERSION,'corpus_sha256':CORPUS_SHA,'source_graph_sha256':m['files']['lab.sqlite'],'model':'en_core_web_sm','model_version':nlp.meta['version'],'spacy_version':spacy.__version__,'historical_spacy_version':'3.8.18','chunks':4319,'fixed_mentions':274354,'historical_relations':historical,'new_relations':dict(counts),'rule_counts':dict(rules),'qualifier_counts':dict(qual),'mapping':dict(diagnostics),'extraction_seconds':extraction_time,'total_seconds':time.perf_counter()-start,'topology':topology,'retrieval':retrieval,'observations':len(metrics),'all_converged':all(x['converged'] for x in metrics),'semantic_validation':False,'new_generation':False,'protocol':'Graph Lab G1 vector-only replay, fixed mentions and document scope; relation weight 0.25; alpha 0.85; top10; no gold input to extraction; benchmark labels only for evaluation'}
        write_json(out/'retrieval_private.json',metrics);write_json(out/'summary.json',summary);dest.replace(out/'graph.sqlite')
        write_json(out/'manifest.json',{'version':VERSION,'files':{n:sha_file(out/n) for n in ('graph.sqlite','summary.json','retrieval_private.json')}})
        print('G5 construit:',out,flush=True)
        return summary
    finally:c.close()


def install_ui(root=ROOT):
    """Explicit, additive registration; do not overwrite arbitrary Studio revisions."""
    root=Path(root);route=root/'graph_lab_app'/'routes.py';page=root/'graph_lab_app'/'web'/'index.html'
    old_r=route.read_text(encoding='utf-8');old_h=page.read_text(encoding='utf-8')
    anchor='    lab=Lab(data_path)'; registration=anchor+'\n    from .spacy_enriched import install_enriched\n    install_enriched(app, data_path=Path(data_path).parent / "graph_lab_spacy_v1")'
    link='<a href="/graph-lab-spacy">G5 · spaCy enrichi</a>'
    require(old_r.count(anchor)==1 and '<a href="#pilot">' in old_h,'Version Graph Lab non reconnue')
    new_r=old_r if 'install_enriched(app,' in old_r else old_r.replace(anchor,registration,1)
    new_h=old_h if link in old_h else old_h.replace('<a href="#pilot">',link+'<a href="#pilot">',1)
    compile(new_r,str(route),'exec')
    # Explicitly requested patch; Git tracks old source.
    route.write_text(new_r,encoding='utf-8');page.write_text(new_h,encoding='utf-8')
    print('Lien G5 enregistré dans Graph Lab. Redémarrer Studio.')


def install_enriched(app,data_path=OUT):
    from fastapi import Query
    from fastapi.responses import HTMLResponse
    data=Path(data_path)
    esc=lambda x:html.escape(str(x),quote=True)
    def table(headers,rows):
        return '<table><thead><tr>'+''.join(f'<th>{esc(x)}</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{esc(x)}</td>' for x in row)+'</tr>' for row in rows)+'</tbody></table>'
    @app.get('/graph-lab-spacy',response_class=HTMLResponse,include_in_schema=False)
    def page(domain:str='all',q:str=Query('',max_length=100)):
        prefix='''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>G5 | Graph Lab</title><link rel="stylesheet" href="/graph-lab.css"></head><body><main class="panel"><p><a href="/graph-lab">← Graph Lab</a></p><h1>G5 · spaCy enrichi</h1>'''
        if not (data/'manifest.json').is_file():return HTMLResponse(prefix+'<p>Construction complète non disponible. Exécuter le module spacy_enriched.</p></main></body></html>')
        try:
            manifest=json.loads((data/'manifest.json').read_text(encoding='utf-8'));require(manifest['version']==VERSION,'Version')
            require(all(sha_file(data/n)==manifest['files'][n] for n in ('summary.json','graph.sqlite')),'Intégrité')
            s=json.loads((data/'summary.json').read_text(encoding='utf-8'))
        except (OSError,KeyError,ValueError):return HTMLResponse(prefix+'<p>Résultats absents ou non conformes.</p></main></body></html>',status_code=503)
        if domain not in ('all','novel','medical'):domain='all'
        body='<p>Relations candidates, non validées sémantiquement. Mentions historiques fixes. Aucun LLM.</p><h2>Construction</h2>'
        body+=table(['Domaine','Relations G1','Relations G5'],[(d,s['historical_relations'].get(d,0),s['new_relations'].get(d,0)) for d in ('novel','medical')])
        body+='<h2>Règles utilisées</h2>'+table(['Règle','Occurrences'],sorted(s['rule_counts'].items()))
        body+='<h2>Topologie</h2>'+table(['Domaine','Graphe','Nœuds','Arêtes simples','Degré moyen','Composantes'],[(r['domain'],r['variant'],r['nodes'],r['simple_edges'],f"{r['mean_degree']:.3f}",r['components']) for r in s['topology']])
        body+='<h2>Récupération exploratoire · mêmes graines vectorielles</h2>'+table(['Domaine','Type','Graphe','N','Recouvrement lexical','Source hit','MRR'],[(r['domain'],r['label'],r['variant'],r['n'],f"{r['overlap']:.3f}",f"{r['source_hit']:.3f}",f"{r['mrr']:.3f}") for r in s['retrieval'] if r['domain']==domain])
        body+='<p>80 questions historiques. Pas de génération ni de rappel sémantique officiel. Les qualificatifs sont des indices linguistiques, pas des garanties de vérité.</p><h2>Explorer les relations</h2><form method="get" action="/graph-lab-spacy"><label>Domaine <select name="domain">'+''.join(f'<option value="{d}"'+(' selected' if d==domain else '')+f'>{d}</option>' for d in ('all','novel','medical'))+'</select></label><label> Recherche <input name="q" value="'+esc(q)+'" maxlength="100"></label><button>Rechercher</button></form>'
        c=ro(data/'graph.sqlite')
        try:
            rows=c.execute("SELECT * FROM relations WHERE (?='all' OR domain=?) AND instr(lower(subject_text||' '||predicate||' '||object_text||' '||chunk_id),lower(?))>0 ORDER BY id LIMIT 60",(domain,domain,q)).fetchall()
            for r in rows:
                body+='<article class="panel"><h3>'+esc(r['subject_text'])+' → '+esc(r['predicate'])+' → '+esc(r['object_text'])+'</h3><p>'+esc(r['chunk_id'])+' · '+esc(r['rule'])+' · '+esc(r['qualifiers'])+'</p><blockquote>'+esc(r['evidence'])+'</blockquote></article>'
        finally:c.close()
        return HTMLResponse(prefix+body+'</main></body></html>')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--check-only',action='store_true');p.add_argument('--install-ui',action='store_true');p.add_argument('--base',type=Path,default=BASE);p.add_argument('--out',type=Path,default=OUT);p.add_argument('--bundle',type=Path,default=BUNDLE);a=p.parse_args()
    if a.install_ui:install_ui()
    else:build(a.base,a.out,a.bundle,a.check_only)
if __name__=='__main__':main()
