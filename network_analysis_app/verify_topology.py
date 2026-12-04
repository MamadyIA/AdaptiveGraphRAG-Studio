"""Independent parity checks against the exact functions from the phase-1 ZIP."""
import argparse, ast, json, zipfile
from collections import defaultdict, Counter
from pathlib import Path
import networkx as nx
import numpy as np
import unicodedata
from scipy.sparse import coo_matrix, diags
from . import analyse_reseaux as a

p=argparse.ArgumentParser();p.add_argument('--resources',type=Path,required=True);p.add_argument('--phase1',type=Path,required=True);args=p.parse_args()
records,cfg,_=a.read_records(args.resources)
with zipfile.ZipFile(args.phase1) as z:
    text=z.read(next(n for n in z.namelist() if n.endswith('/rag_engine/frozen_core.py'))).decode()
funcs={'make_entity_id','normalize_entity','build_light_graph','build_graph_index','personalized_pagerank'}
module=ast.Module(body=[n for n in ast.parse(text).body if isinstance(n,ast.FunctionDef) and n.name in funcs],type_ignores=[])
ns=dict(json=json,unicodedata=unicodedata,np=np,nx=nx,defaultdict=defaultdict,Counter=Counter,coo_matrix=coo_matrix,diags=diags,GRAPH_REL_WEIGHT=cfg['relation_weight'],PPR_ALPHA=cfg['alpha'],PPR_MAX_ITER=cfg['max_iter'],PPR_TOL=cfg['tolerance'])
exec(compile(module,'original_frozen_core','exec'),ns)
G=ns['build_light_graph'](records);ns['G_full']=G
ids,attrs,domain,source,kind,M,R=a.reconstruct(records);del records
assert sorted(G)==ids and G.number_of_edges()==int((M+R).sum())
pos={node:i for i,node in enumerate(ids)}
for layer,A in [('mention',M),('syntactic_relation',R)]:
    edges=Counter((pos[u],pos[v]) for u,v,vdata in G.edges(data=True) if vdata['kind']==layer)
    m=A.tocoo();assert edges==Counter({(int(i),int(j)):int(v) for i,j,v in zip(m.row,m.col,m.data)})
print('PASS: exact node IDs and both directed edge multiplicities',flush=True)
U=a.simple(M+R)
assert len(a.components(U))==nx.number_weakly_connected_components(G)==21
assert nx.number_strongly_connected_components(G)==108394
print('PASS: exact weak/strong components',flush=True)
for d in ['novel','medical']:
    ix=np.flatnonzero(domain==d);reference=ns['build_graph_index'](d);assert reference['nodes']==[ids[i] for i in ix]
    W=a.propagation(M[ix][:,ix],R[ix][:,ix],[attrs[i][3] for i in ix],int(np.sum(kind[ix]=='chunk')),cfg['relation_weight'])
    sums=np.asarray(W.sum(axis=1)).ravel();T=(diags(1/sums)@W).T.tocsr();delta=T-reference['transition'];err=float(np.max(np.abs(delta.data))) if delta.nnz else 0.
    assert err<1e-14
    for p in [np.ones(len(ix)),np.eye(1,len(ix),0).ravel()]:
        got,st=a.pagerank(W,p,cfg);old,old_st=ns['personalized_pagerank'](reference,p);assert np.allclose(got,old,rtol=0,atol=1e-14);assert st['iterations']==old_st['iterations']
    print('PASS:',d,'original transition max error',err,'and PPR score parity',flush=True)
# Hand-checkable 3-node triangle and bipartite path.
A=coo_matrix(np.ones((3,3))-np.eye(3)).tocsr();s,deg=a.stats(A,'full_simple','all',np.array(['entity','entity','chunk']))
assert s['edges']==3 and s['triangles']==1 and s['average_clustering']==1 and s['transitivity']==1
B=coo_matrix(np.array([[0,0,1],[0,0,1],[1,1,0]])).tocsr();s,deg=a.stats(B,'mentions','all',np.array(['entity','entity','chunk']))
assert s['edges']==2 and s['triangles']==0 and s['average_clustering']==0 and s['bipartite_density']==1
print('PASS: analytical triangle and bipartite tests',flush=True)
