"""Read-only topology summaries; only fixed, hashed assets are served."""
import csv
import hashlib
import json
from pathlib import Path
from fastapi import HTTPException
from fastapi.responses import FileResponse
from rag_engine.config import EXPECTED_BUNDLE_SHA256

HERE = Path(__file__).resolve().parent
WEB = HERE / 'web'
RESULTS = HERE / 'resultats'
FILES = frozenset(('summary.json','topology.csv','degree_distribution.csv','communities.csv','centralities.csv','robustness.csv','01_degres.png','02_robustesse.png','03_robustesse.png','04_modularite.png','05_clustering.png'))

def verified_results():
    manifest = json.loads((RESULTS/'manifest.json').read_text(encoding='utf-8'))
    if set(manifest) != FILES:
        raise ValueError('Invalid topology manifest inventory')
    for name in FILES:
        if hashlib.sha256((RESULTS/name).read_bytes()).hexdigest() != manifest[name]:
            raise ValueError('Topology output checksum mismatch: '+name)
    summary = json.loads((RESULTS/'summary.json').read_text(encoding='utf-8'))
    if summary['source_sha256'] != EXPECTED_BUNDLE_SHA256:
        raise ValueError('Topology bundle differs from Studio protocol')
    def read_csv(name):
        with (RESULTS/name).open(encoding='utf-8',newline='') as f:
            return list(csv.DictReader(f))
    return {'summary':summary,'communities':read_csv('communities.csv'),'robustness':read_csv('robustness.csv')}

def install_network_analysis(app):
    payload = verified_results()
    @app.get('/network-analysis',include_in_schema=False)
    def network_analysis_page():
        return FileResponse(WEB/'index.html',media_type='text/html')
    @app.get('/network-analysis.js',include_in_schema=False)
    def network_analysis_js():
        return FileResponse(WEB/'analysis.js',media_type='application/javascript')
    @app.get('/network-analysis.css',include_in_schema=False)
    def network_analysis_css():
        return FileResponse(WEB/'analysis.css',media_type='text/css')
    @app.get('/api/network-analysis')
    def network_analysis():
        return payload
    @app.get('/network-analysis/files/{name}',include_in_schema=False)
    def network_analysis_file(name: str):
        if name not in FILES:
            raise HTTPException(404,'Unknown topology file')
        path = RESULTS/name
        if name.endswith('.png'):
            return FileResponse(path,media_type='image/png')
        return FileResponse(path,filename=name,media_type='application/json' if name.endswith('.json') else 'text/csv')
