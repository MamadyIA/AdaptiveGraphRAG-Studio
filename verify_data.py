"""Run private archive and original graph reconstruction checks on CPU."""
import argparse
import json
from pathlib import Path
from rag_engine.resources import ResourceStore

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('archive',nargs='?',default='data/AdaptiveGraphRAG_Studio_Resources.zip',type=Path)
    p.add_argument('--full-graph',action='store_true',help='Rebuild original full NetworkX graph; uses extra RAM')
    args=p.parse_args()
    store=ResourceStore(args.archive)
    full=store.verify_full_graph() if args.full_graph else None
    print(json.dumps({**store.audit(),'full_graph':full},indent=2,ensure_ascii=False))
