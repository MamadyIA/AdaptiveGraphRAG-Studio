"""Start local protected analysis, using only real data. Never expose externally."""
import argparse
import os
import secrets
from pathlib import Path
import uvicorn
from eval_app.server import DEFAULT_DB, DEFAULT_BUNDLE
from human_analysis_app.server import create_app

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group()
    source.add_argument('--db',type=Path,default=DEFAULT_DB,help='Real SQLite study database (not STUDIO_EVAL_DB)')
    source.add_argument('--export-file',type=Path,help='Verified phase 2 JSON export')
    parser.add_argument('--release-results',action='store_true',help='Owner confirms collection is closed; requires complete JSON export and >=2 participants')
    args=parser.parse_args()
    if args.release_results and not args.export_file: parser.error('--release-results requires --export-file')
    if args.export_file and not args.export_file.is_file(): parser.error('Export file not found')
    password=secrets.token_urlsafe(24)
    app=create_app(password=password,db_path=args.db,export_path=args.export_file,release=args.release_results,bundle_path=os.getenv('STUDIO_RESOURCES',str(DEFAULT_BUNDLE)))
    print('Analyse humaine privee : http://127.0.0.1:8002/',flush=True)
    print('Identifiant : admin\nMot de passe temporaire : '+password,flush=True)
    print('Source : '+str(args.export_file or args.db),flush=True)
    print('Ne pas partager ce mot de passe avec les evaluateurs. Usage local uniquement.',flush=True)
    uvicorn.run(app,host='127.0.0.1',port=8002,reload=False)

if __name__=='__main__': main()
