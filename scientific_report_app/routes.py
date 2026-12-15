"""Read-only report using existing verified data; no question or annotation IDs."""
import csv
from pathlib import Path
from typing import Literal
from fastapi import Request
from fastapi.responses import FileResponse
from studio_ui.shell import page_response
from dashboard_app.analytics import cached_scope
from network_analysis_app.routes import verified_results, RESULTS
from rag_engine.config import BASE, D2_BASE

WEB = Path(__file__).resolve().parent / 'web'


def install_scientific_report(app):
    network = verified_results()
    summary = network['summary']
    # Only aggregate degree distributions, not individual nodes or text.
    with (RESULTS/'degree_distribution.csv').open(encoding='utf-8', newline='') as f:
        degrees = [dict(scope=r['scope'], degree=int(r['degree']), ccdf=float(r['ccdf']))
                   for r in csv.DictReader(f)
                   if r['layer']=='full_simple' and r['node_type']=='all']
    raw = summary['raw']
    topology = summary['topology']
    communities = summary['communities']
    pagerank = [{k:r[k] for k in ('domain','uniform_seed_document_mass',
        'personalized_seed_document_mass','personalized_top20_mass',
        'degree_pagerank_spearman','uniform_status','personalized_status',
        'betweenness_sources','betweenness_nodes')} for r in summary['pagerank']]
    robustness = [{k:r[k] if k in ('pool','strategy') else float(r[k])
                    for k in ('pool','strategy','removed_fraction','connected_pair_retention',
                              'connected_pair_sd','chunks_removed_mean','replications')}
                  for r in network['robustness']]

    @app.get('/scientific-report', include_in_schema=False)
    def report_page():
        return page_response(WEB / 'index.html', 'report')

    @app.get('/scientific-report.css', include_in_schema=False)
    def report_css():
        return FileResponse(WEB/'report.css', media_type='text/css')

    @app.get('/scientific-report.js', include_in_schema=False)
    def report_js():
        return FileResponse(WEB/'report.js', media_type='application/javascript')

    @app.get('/api/scientific-report')
    def report_data(request: Request, projection: Literal['complete', 'rapport'] = 'complete'):
        store = request.app.state.store
        scope = cached_scope(store, request.app.state.dashboard_cache, report=projection == 'rapport')
        a = store.audit()
        return {
            'scope': scope,
            'classification': [{k:r[k] for k in ('model','split','n','accuracy','macro_f1')}
                               for r in store.summaries['classification_validation']],
            'protocol': {'questions':a['questions'], 'observations':a['generations'],
                         'unique_generations':a['unique_generations'],
                         'bundle_sha256':a['bundle_sha256'], 'protocol_sha256':a['protocol_sha256'],
                         'generator':BASE['llm_model'], 'quantization':BASE['quantization'],
                         'chunk_size':BASE['chunk_size'], 'chunk_overlap':BASE['chunk_overlap'],
                         'top_k':BASE['top_k'], 'candidate_k':BASE['candidate_k'],
                         'max_new_tokens':BASE['max_new_tokens'],
                         'budgets':D2_BASE['budgets'], 'fact_expanded_budget':D2_BASE['fact_expanded_budget'],
                         'graph_config':D2_BASE['graph_config'], 'thresholds':D2_BASE['thresholds']},
            'network': {'raw':raw,'topology':topology,'communities':communities,
                        'pagerank':pagerank,'degree_distribution':degrees,'robustness':robustness},
            'qualitative_status': {'independent_human_validation':False,
                                   'description':'Annotations IA exploratoires archivées; aucune validation humaine dans ce rapport.'},
        }
