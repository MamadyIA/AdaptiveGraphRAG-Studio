"""Local owner-only CLI: create pseudonymous codes, progress, blind export."""
import argparse
import csv
import json
import os
import sqlite3
from pathlib import Path
from eval_app.server import load_resources,DEFAULT_DB
from eval_app.db import EvaluationDB


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    create=commands.add_parser('create'); create.add_argument('label')
    commands.add_parser('status')
    export=commands.add_parser('export'); export.add_argument('--out',default='data/human_exports')
    args=parser.parse_args()
    cases,sample_hash,_=load_resources()
    db=EvaluationDB(os.getenv('STUDIO_EVAL_DB',str(DEFAULT_DB)),sample_hash,cases)
    if args.command=='create':
        try:
            code=db.create_evaluator(args.label)
        except (sqlite3.IntegrityError,ValueError) as exc:
            parser.exit(1,f'Impossible de creer ce code: {exc}\n')
        print(f'Evaluateur: {args.label}\nCode individuel (a conserver, affiche une seule fois): {code}')
        print('66 dossiers, ordre aleatoire persistant. Ne partager que ce code avec son titulaire.')
        return
    data=db.export()
    if args.command=='status':
        print(json.dumps(data['participants'],indent=2,ensure_ascii=False));return
    target=Path(args.out);target.mkdir(parents=True,exist_ok=True)
    # Timestamped files, never overwrite an earlier export.
    from datetime import datetime, timezone
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    dest=target/('human_'+stamp+'.json')
    dest.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    # JSON is authoritative. CSV comments are escaped against spreadsheet formula execution.
    csvpath=dest.with_suffix('.csv')
    fields=['evaluator_code','review_id','position','correctness','faithfulness','evidence_sufficiency','citation_correctness','comments','submitted_at']
    with csvpath.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
        for row in data['annotations']:
            cleaned=dict(row)
            for key,value in cleaned.items():
                if isinstance(value,str) and value.lstrip().startswith(('=','+','-','@','\t','\r')):
                    cleaned[key]="'"+value
            writer.writerow(cleaned)
    print(f"Participants: {len(data['participants'])}; annotations: {len(data['annotations'])}")
    print(dest);print(csvpath)

if __name__=='__main__':main()
