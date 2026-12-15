"""Frozen AdaptiveGraphRAG topology audit; CPU only; no model or evaluation data."""
import argparse, csv, hashlib, io, json, platform, time, unicodedata, zipfile
from collections import Counter
from pathlib import Path
import networkx as nx
import numpy as np
import scipy
from scipy.sparse import coo_matrix, diags
from scipy.sparse.csgraph import connected_components
from scipy.stats import spearmanr

BUNDLE='fbb022ba2ad8e5287e5f2da879415bb929ea0051c06ae48502d7328b1a40793a'
RETRIEVAL='2def97ea59de266d75a38134a2b85dd8136826b5b10151915fc6640c1e025482'
SEED=42
FRACTIONS=[0,.01,.05,.10,.20,.30]
REPEATS=10

def check(ok,msg):
    if not ok: raise ValueError(msg)
def sha(x): return hashlib.sha256(x).hexdigest()
def read_records(path):
    raw=path.read_bytes();h=sha(raw)
    if h==BUNDLE:
        with zipfile.ZipFile(io.BytesIO(raw)) as z: raw=z.read('archives/AdaptiveGraphRAG_Resultats_Complets.zip')
    check(sha(raw)==RETRIEVAL,'Incorrect frozen resource SHA-256')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=sorted(n for n in z.namelist() if '/03_graph_rag/lightweight_v1/full_v1/shards/' in n and n.endswith('.json'))
        check(len(names)==17,'Expected 17 shards')
        rec=[r for name in names for r in json.loads(z.read(name))['records']]
        cfg=json.loads(z.read(next(n for n in z.namelist() if n.endswith('/full_v1/retrieval_config.json'))))
    check(len(rec)==len({r['chunk_id'] for r in rec})==4319,'Incorrect chunk inventory')
    return rec,cfg,h

def entity_id(d,s,k):return 'entity:'+json.dumps([d,s,k],ensure_ascii=False)
def norm(s):return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def reconstruct(records, frozen=True):
    nodes={};mentions=[];relations=[]
    for r in records:
        c,d,s='chunk:'+r['chunk_id'],r['domain'],r['source'];nodes[c]=(d,s,'chunk',r['chunk_id'])
        for m in r['mentions']:
            e=entity_id(d,s,m['key']);nodes.setdefault(e,(d,s,'entity',norm(m['entity'])));mentions.append((e,c))
        for rel in r['relations']:
            u,v=entity_id(d,s,rel['subject_key']),entity_id(d,s,rel['object_key']);check(u in nodes and v in nodes,'Missing relation endpoint');relations.append((u,v))
    ids=sorted(nodes);attrs=[nodes[x] for x in ids];pos={x:i for i,x in enumerate(ids)};n=len(ids)
    def sparse(edges):
        i=np.fromiter((pos[u] for u,v in edges),dtype=np.int32,count=len(edges));j=np.fromiter((pos[v] for u,v in edges),dtype=np.int32,count=len(edges))
        return coo_matrix((np.ones(len(edges),dtype=np.int32),(i,j)),shape=(n,n)).tocsr()
    if frozen:check((n,len(mentions),len(relations))==(108399,274354,7939),'Graph inventory mismatch')
    return ids,attrs,*(np.array([a[i] for a in attrs]) for i in range(3)),sparse(mentions),sparse(relations)
def simple(A):
    B=(A+A.T).tocsr();B.setdiag(0);B.eliminate_zeros();B.data[:]=1;B.sort_indices();return B
def components(A):
    if not A.shape[0]:return np.array([],dtype=np.int64)
    n,l=connected_components(A,directed=False);return np.bincount(l,minlength=n).astype(np.int64)
def stats(A,layer,scope,kind):
    n=A.shape[0];m=A.nnz//2;deg=np.diff(A.indptr);sizes=components(A);r,c=A.nonzero()
    assort=float(np.corrcoef(deg[r],deg[c])[0,1]) if len(r)>1 and np.ptp(deg[r])>0 and np.ptp(deg[c])>0 else None
    if layer=='mentions':tri=np.zeros(n,dtype=np.int64)
    else:
        t=nx.triangles(nx.from_scipy_sparse_array(A));tri=np.fromiter((t[i] for i in range(n)),dtype=np.int64,count=n)
    wedges=deg.astype(np.int64)*(deg-1)//2;local=np.divide(tri,wedges,out=np.zeros(n),where=wedges>0)
    ne=int(np.sum(kind=='entity'));nc=int(np.sum(kind=='chunk'))
    return dict(layer=layer,scope=scope,nodes=n,edges=m,density=2*m/(n*(n-1)) if n>1 else 0,bipartite_density=m/(ne*nc) if layer=='mentions' and ne and nc else None,mean_degree=2*m/n,median_degree=float(np.median(deg)),max_degree=int(deg.max()),degree_one_fraction=float(np.mean(deg==1)),isolates=int(np.sum(deg==0)),components=len(sizes),largest_component=int(sizes.max()),largest_fraction=float(sizes.max()/n),triangles=int(tri.sum()//3),average_clustering=float(local.mean()),transitivity=float(tri.sum()/wedges.sum()) if wedges.sum() else 0,degree_assortativity=assort,entity_nodes=ne,chunk_nodes=nc),deg
def hist(deg,layer,scope,kind):
    rows=[]
    for typ in ['all','entity','chunk']:
        v=deg if typ=='all' else deg[kind==typ]
        if not len(v):continue
        remaining=len(v)
        for k,c in sorted(Counter(map(int,v)).items()):
            rows.append(dict(layer=layer,scope=scope,node_type=typ,degree=k,count=c,ccdf=remaining/len(v)));remaining-=c
    return rows
def community_analysis(U,domain,source):
    G=nx.from_scipy_sparse_array(U);rows=[];parts=[];docs=[]
    for d,s in sorted(set(zip(domain,source))):
        ix=np.flatnonzero((domain==d)&(source==s));sub=G.subgraph(ix).copy();docs.append(set(ix))
        comm=nx.community.louvain_communities(sub,weight=None,resolution=1,seed=SEED);parts.extend(comm)
        sizes=sorted(map(len,comm),reverse=True);q=nx.community.modularity(sub,comm,weight=None);nc=nx.number_connected_components(sub);check(nc==1,'Document disconnected in full projection')
        rows.append(dict(domain=d,document=s,nodes=len(ix),edges=sub.number_of_edges(),components=nc,communities=len(comm),largest_community=sizes[0],median_community=float(np.median(sizes)),modularity=q))
    return rows,dict(document_partition_modularity=nx.community.modularity(G,docs,weight=None),union_local_louvain_modularity=nx.community.modularity(G,parts,weight=None),total_local_communities=len(parts),edge_weighted_within_document_modularity=sum(r['edges']*r['modularity'] for r in rows)/(U.nnz//2),seed=SEED,resolution=1.)
def pagerank(A,p,cfg):
    out=np.asarray(A.sum(axis=1)).ravel();inv=np.divide(1.,out,out=np.zeros_like(out,dtype=float),where=out>0);T=(diags(inv)@A).T.tocsr();dangling=out==0
    p=np.asarray(p,dtype=float);p=p/p.sum();x=p.copy();a=cfg['alpha']
    for it in range(1,cfg['max_iter']+1):
        y=(1-a)*p+a*(T@x+x[dangling].sum()*p);res=float(np.abs(y-x).sum());x=y
        if res<=cfg['tolerance']:break
    check(np.isclose(x.sum(),1) and np.all(np.isfinite(x)),'Invalid PPR probability mass')
    return x,dict(iterations=it,residual=res,converged=res<=cfg['tolerance'],mass=float(x.sum()))
def propagation(M,R,keys,n_chunks,rel_weight):
    m=M.tocoo();freq=Counter(keys[i] for i in m.row);idf=np.array([1+np.log((n_chunks+1)/(freq[keys[i]]+1)) for i in m.row])
    W=coo_matrix((np.ones(len(m.row)),(m.row,m.col)),shape=M.shape).tocsr()+coo_matrix((idf,(m.col,m.row)),shape=M.shape).tocsr()
    return W+simple(R).astype(float)*rel_weight
def centralities(ids,attrs,domain,source,kind,M,R,U,cfg):
    rows=[];summ=[]
    for d in sorted(set(domain)):
        ix=np.flatnonzero(domain==d);kd=kind[ix];sd=source[ix];S=U[ix][:,ix];degree=np.diff(S.indptr)
        W=propagation(M[ix][:,ix],R[ix][:,ix],[attrs[i][3] for i in ix],int(np.sum(kd=='chunk')),cfg['relation_weight'])
        pr,st=pagerank(W,np.ones(len(ix)),cfg);doc=sorted(Counter(sd).items(),key=lambda x:(-x[1],x[0]))[0][0]
        c=np.flatnonzero((kd=='chunk')&(sd==doc));c=c[np.lexsort((c,degree[c]))];j=int(c[len(c)//2]);p=np.zeros(len(ix));p[j]=1
        pp,ps=pagerank(W,p,cfg);check(pp[sd!=doc].sum()<1e-12,'PPR crossed source boundary')
        top=np.argsort(-pp,kind='stable')[:20];loc=np.flatnonzero(sd==doc);sub=nx.from_scipy_sparse_array(S[loc][:,loc]);k=min(32,len(loc))
        bc=nx.betweenness_centrality(sub,k=k,normalized=True,weight=None,seed=SEED);b=np.array([bc[i] for i in range(len(loc))])
        summ.append(dict(domain=d,nodes=len(ix),uniform_status=st,personalized_status=ps,seed_document=doc,seed_chunk_hash=sha(ids[ix[j]].encode())[:16],seed_degree=int(degree[j]),uniform_seed_document_mass=float(pr[sd==doc].sum()),personalized_seed_document_mass=float(pp[sd==doc].sum()),personalized_top20_mass=float(pp[top].sum()),personalized_seed_score=float(pp[j]),degree_pagerank_spearman=float(spearmanr(degree,pr).statistic),betweenness_document=doc,betweenness_nodes=len(loc),betweenness_sources=k))
        for metric,vals,scope in [('degree',degree,np.arange(len(ix))),('pagerank_uniform',pr,np.arange(len(ix))),('ppr_controlled',pp,np.arange(len(ix))),('betweenness_approx_local',b,loc)]:
            for typ in ['entity','chunk']:
                eligible=np.flatnonzero(kd[scope]==typ)
                if metric=='ppr_controlled':eligible=eligible[vals[eligible]>0]
                for rank,jj in enumerate(eligible[np.argsort(-vals[eligible],kind='stable')[:10]],1):
                    local=scope[jj];gi=ix[local];rows.append(dict(domain=d,document=sd[local],node_type=typ,node_id_hash=sha(ids[gi].encode())[:16],metric=metric,rank=rank,score=float(vals[jj]),degree=int(degree[local])))
    return rows,summ
def robustness(A,kind):
    n=A.shape[0];orig=components(A);pair0=int(np.sum(orig*(orig-1)));largest0=int(orig.max());degree=np.diff(A.indptr);rows=[]
    def measure(removed):
        keep=np.ones(n,dtype=bool);keep[removed]=False;sizes=components(A[keep][:,keep]);pairs=int(np.sum(sizes*(sizes-1)))
        return [sizes.max()/largest0 if len(sizes) else 0,pairs/pair0 if pair0 else 0,len(sizes),np.sum(kind[removed]=='chunk')]
    for pool in ['all','entity']:
        eligible=np.arange(n) if pool=='all' else np.flatnonzero(kind=='entity');order=eligible[np.lexsort((eligible,-degree[eligible]))];perms=[np.random.default_rng(SEED+i).permutation(eligible) for i in range(REPEATS)]
        for f in FRACTIONS:
            count=round(f*len(eligible))
            for strategy in ['degree_static','random']:
                a=np.asarray([measure(order[:count])] if strategy=='degree_static' else [measure(p[:count]) for p in perms],dtype=float);m=a.mean(axis=0);sd=a.std(axis=0,ddof=1) if len(a)>1 else np.zeros(4)
                rows.append(dict(pool=pool,strategy=strategy,removed_fraction=f,removed_count=count,replications=len(a),lcc_retention=m[0],lcc_sd=sd[0],connected_pair_retention=m[1],connected_pair_sd=sd[1],components_mean=m[2],chunks_removed_mean=m[3]))
    return rows
def write_csv(path,rows):
    with path.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def plots(out,hist,robust,docs,stats):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'figure.dpi':150})
    fig,ax=plt.subplots(figsize=(8,4.8))
    for typ,label in [('entity','Entites'),('chunk','Passages'),('all','Ensemble')]:
        h=[r for r in hist if r['layer']=='full_simple' and r['scope']=='all' and r['node_type']==typ and r['degree']>0];ax.step([r['degree'] for r in h],[r['ccdf'] for r in h],where='pre',label=label)
    ax.set(xscale='log',yscale='log',xlabel='Degre k (voisins distincts)',ylabel='P(K >= k)',title='Distribution cumulative des degres - graphe simple');ax.legend();ax.grid(alpha=.2);fig.tight_layout();fig.savefig(out/'01_degres.png');plt.close(fig)
    for pool,num,title in [('all','02','Tous les noeuds'),('entity','03','Entites uniquement')]:
        fig,ax=plt.subplots(figsize=(8,4.8))
        for strategy,label in [('degree_static','Ciblee : degre initial decroissant'),('random','Aleatoire : 10 repetitions')]:
            rr=[r for r in robust if r['pool']==pool and r['strategy']==strategy];x=np.array([r['removed_fraction'] for r in rr])*100;y=np.array([r['connected_pair_retention'] for r in rr])*100;s=np.array([r['connected_pair_sd'] for r in rr])*100;ax.plot(x,y,marker='o',label=label)
            if strategy=='random':ax.fill_between(x,np.maximum(0,y-s),np.minimum(100,y+s),alpha=.18,label='+/- 1 ecart-type')
        ax.set(xlabel='% des noeuds du groupe retires',ylabel='% de paires initialement connectees\nencore connectees',title=f'Robustesse - {title}',ylim=(0,105));ax.legend();ax.grid(alpha=.2);fig.tight_layout();fig.savefig(out/f'{num}_robustesse.png');plt.close(fig)
    fig,ax=plt.subplots(figsize=(9,6));rr=sorted(docs,key=lambda r:r['modularity']);ax.barh([r['document'] for r in rr],[r['modularity'] for r in rr]);ax.set(xlabel='Modularite Q (Louvain local)',title='Communautes detectees dans chaque document',xlim=(0,1));fig.tight_layout();fig.savefig(out/'04_modularite.png');plt.close(fig)
    fig,ax=plt.subplots(figsize=(8,4.8));rr=[r for r in stats if r['scope']=='all'];ax.bar(['Graphe simple','Mentions','Relations seules'],[r['average_clustering'] for r in rr]);ax.set(ylabel='Coefficient de clustering moyen',title='Effet des types de liens sur les triangles');ax.grid(axis='y',alpha=.2);fig.tight_layout();fig.savefig(out/'05_clustering.png');plt.close(fig)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--resources',type=Path,default=Path('data/AdaptiveGraphRAG_Studio_Resources.zip'));p.add_argument('--out',type=Path,default=Path('topology_results'));p.add_argument('--plots',action='store_true');a=p.parse_args();start=time.perf_counter();out=a.out;out.mkdir(parents=True,exist_ok=True)
    records,cfg,source_hash=read_records(a.resources);print('SHA-256 verified; 17 shards',flush=True);ids,attrs,domain,source,kind,M,R=reconstruct(records);del records
    D=M+R;U=simple(D);B=simple(M);S=simple(R);n=len(ids);sn,sl=connected_components(D,directed=True,connection='strong')
    raw=dict(nodes=n,entities=int(np.sum(kind=='entity')),chunks=int(np.sum(kind=='chunk')),mention_edges=int(M.sum()),syntactic_edges=int(R.sum()),raw_edges=int(D.sum()),unique_directed_pairs=int(D.nnz),unique_mention_pairs=int(M.nnz),unique_directed_syntactic_pairs=int(R.nnz),raw_self_loops=int(D.diagonal().sum()),distinct_self_loops=int(np.count_nonzero(D.diagonal())),extra_parallel_edges=int(D.sum()-D.nnz),weak_components=len(components(U)),strong_components=int(sn),largest_strong_component=int(np.bincount(sl).max()),mean_in_degree=float(D.sum()/n),mean_out_degree=float(D.sum()/n),mean_total_degree=float(2*D.sum()/n),directed_simple_density=float((D.nnz-np.count_nonzero(D.diagonal()))/(n*(n-1))))
    check(raw['weak_components']==21 and len(set(zip(domain,source)))==21,'Unexpected components')
    for A in [M,R]:
        i,j=A.nonzero();check(np.all(domain[i]==domain[j]) and np.all(source[i]==source[j]),'Cross-document edge')
    i,j=M.nonzero();check(np.all(kind[i]=='entity') and np.all(kind[j]=='chunk'),'Wrong mention endpoints')
    print('Raw verified:',raw,flush=True);rows=[];degree_hist=[]
    for layer,A in [('full_simple',U),('mentions',B),('syntax_only',S)]:
        active=(np.asarray(R.sum(axis=0)).ravel()+np.asarray(R.sum(axis=1)).ravel())>0 if layer=='syntax_only' else np.ones(n,dtype=bool)
        for scope in ['all','novel','medical']:
            mask=active if scope=='all' else active&(domain==scope);ix=np.flatnonzero(mask);s,deg=stats(A[ix][:,ix],layer,scope,kind[ix]);rows.append(s);degree_hist+=hist(deg,layer,scope,kind[ix]);print(layer,scope,s['nodes'],s['edges'],s['components'],flush=True)
    write_csv(out/'topology.csv',rows);write_csv(out/'degree_distribution.csv',degree_hist)
    print('Louvain per document...',flush=True);docs,comm=community_analysis(U,domain,source);write_csv(out/'communities.csv',docs)
    print('PageRank / betweenness...',flush=True);cent,ppr=centralities(ids,attrs,domain,source,kind,M,R,U,cfg);write_csv(out/'centralities.csv',cent)
    print('Robustness...',flush=True);robust=robustness(U,kind);write_csv(out/'robustness.csv',robust)
    if a.plots:plots(out,degree_hist,robust,docs,rows)
    summary=dict(source_sha256=source_hash,retrieval_sha256=RETRIEVAL,seed=SEED,raw=raw,topology=rows,communities=comm,pagerank=ppr,robustness_repetitions=REPEATS,parameters=cfg,limitations=['Simple graph ignores multiplicity, direction and self-loops.','Syntax layer restricted to endpoints of archived candidate relations, including nodes incident only to self-loops.','Louvain per document; communities are structural, not validated topics.','Betweenness approximate: 32 sampled sources within largest document of each domain.','Controlled PPR single passage seed, not actual query retrieval.','Robustness attacks static degree ranking; random SD, not confidence intervals.','No power-law fit; no claims of small-world, scale-free or clinical correctness.'],environment=dict(python=platform.python_version(),networkx=nx.__version__,numpy=np.__version__,scipy=scipy.__version__),elapsed_seconds=round(time.perf_counter()-start,2))
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8');print('Completed',out,summary['elapsed_seconds'],'seconds',flush=True)
if __name__=='__main__':main()
