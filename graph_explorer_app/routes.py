"""Graph Explorer: exact original graph records, never inferred triples or PPR.

Only selected passages from the 64 authorized questions are accessible. Display
selection is not the retrieval algorithm. No model or pickle is loaded.
"""
from collections import Counter
from pathlib import Path
from typing import Literal

from fastapi import HTTPException, Query, Request
from fastapi.responses import FileResponse
from studio_ui.shell import page_response

from rag_engine.config import SYSTEMS, GRAPH_RETRIEVAL_CONFIG
from rag_engine import frozen_core as core

WEB = Path(__file__).resolve().parent / 'web'
System = Literal['vector', 'rerank', 'graph', 'budget_only', 'router_only', 'adaptive_d2']
Selection = Literal['shared', 'relations']


def build_explorer(store, uid, system='adaptive_d2', max_entities=25, selection='shared'):
    if uid not in store.public_uids or system not in SYSTEMS:
        raise KeyError(uid)
    if not 1 <= max_entities <= 100 or selection not in ('shared', 'relations'):
        raise ValueError('Invalid display selection')
    q = store.questions[uid]
    sources = store.contexts[uid, system]['sources']
    records = [store.records[s['chunk_id']] for s in sources]
    graph = core.build_light_graph(records)
    entities = [n for n, d in graph.nodes(data=True) if d['kind'] == 'entity']
    chunks = [n for n, d in graph.nodes(data=True) if d['kind'] == 'chunk']
    mentions = {n: len({v for _, v, d in graph.out_edges(n, data=True)
                        if d['kind'] == 'mention'}) for n in entities}
    ordered = sorted(entities, key=lambda n: (-mentions[n], -graph.degree(n), n))
    # In relation mode, keep both endpoints of candidate relations together
    # where the budget permits. This is a deterministic visualization heuristic.
    chosen = set()
    if selection == 'relations':
        pairs = Counter((u, v) for u, v, d in graph.edges(data=True)
                        if d['kind'] == 'syntactic_relation')
        for u, v in sorted(pairs, key=lambda p: (-pairs[p], -mentions[p[0]]-mentions[p[1]], p)):
            missing = {u, v} - chosen
            if len(chosen) + len(missing) <= max_entities:
                chosen.update(missing)
            if len(chosen) >= max_entities:
                break
    for n in ordered:
        if len(chosen) >= max_entities:
            break
        chosen.add(n)
    view = graph.subgraph(chosen.union(chunks))
    original_counts = Counter(d['kind'] for _, _, d in graph.edges(data=True))
    shown_counts = Counter(d['kind'] for _, _, d in view.edges(data=True))
    chunk_membership = {s: {x['chunk_id'] for x in store.contexts[uid, s]['sources']} for s in SYSTEMS}
    source_data = [{**s, 'selected_by': [x for x in SYSTEMS if s['chunk_id'] in chunk_membership[x]]}
                   for s in sources]
    source_by_chunk = {s['chunk_id']: s for s in sources}
    generation = store.generations[uid, system]
    # Stable display IDs across processes despite NetworkX subgraph set order.
    ordered_edges = sorted(view.edges(data=True), key=lambda x: (x[0], x[1], x[2]['kind'], x[2]['chunk_id'], x[2]['start_char'], x[2]['end_char'], x[2]['relation'], x[2]['evidence']))
    return {
        'mode': 'archived_selected_passage_subgraph',
        'question': {k: q[k] for k in ('uid', 'domain', 'label', 'question')},
        'system': system, 'route': generation['route'], 'input_budget': generation['input_budget'],
        'selection': selection, 'max_entities': max_entities,
        'stats': {
            'full_graph': store.graph_stats,
            'context': {'entities': len(entities), 'chunks': len(chunks),
                        'mentions': original_counts['mention'], 'syntactic_relations': original_counts['syntactic_relation']},
            'visible': {'entities': len(chosen), 'chunks': len(chunks),
                        'mentions': shown_counts['mention'], 'syntactic_relations': shown_counts['syntactic_relation']},
            'truncated': len(chosen) < len(entities),
            'shared_with_vector': len(chunk_membership[system] & chunk_membership['vector']),
            'unique_vs_vector': len(chunk_membership[system] - chunk_membership['vector']),
        },
        'sources': source_data,
        'nodes': [{'id': n, **dict(d), **({'context_mention_chunks': mentions[n]} if d['kind']=='entity'
                   else {'source_id': source_by_chunk[d['chunk_id']]['source_id']})}
                  for n, d in sorted(view.nodes(data=True), key=lambda x:x[0])],
        'edges': [{'id': f'e{i}', 'from': u, 'to': v, **dict(d)}
                  for i, (u, v, d) in enumerate(ordered_edges)],
        'provenance': {
            'entity_scope': 'document', 'graph_extraction': store.graph_config['relation_method'],
            'spacy_model': store.graph_config['spacy_model'],
            'retrieval_parameters': GRAPH_RETRIEVAL_CONFIG,
            'ppr_scores_available': False, 'live_retrieval': False,
            'relation_validation': 'syntactic_candidate_not_verified_fact',
            'display_selection': 'shared_mentions_then_degree' if selection == 'shared' else 'relation_endpoints_then_shared_mentions',
        },
    }


def install_graph_explorer(app):
    @app.get('/graph-explorer', include_in_schema=False)
    def page():
        return page_response(WEB / 'index.html', 'explorer')

    @app.get('/graph-explorer.js', include_in_schema=False)
    def script():
        return FileResponse(WEB / 'explorer.js', media_type='application/javascript')

    @app.get('/graph-explorer.css', include_in_schema=False)
    def css():
        return FileResponse(WEB / 'explorer.css', media_type='text/css')

    @app.get('/api/graph-explorer/{uid}')
    def explorer(uid: str, request: Request, system: System = 'adaptive_d2',
                 max_entities: int = Query(default=25, ge=1, le=100), selection: Selection = 'shared'):
        try:
            return build_explorer(request.app.state.store, uid, system, max_entities, selection)
        except KeyError:
            raise HTTPException(404, 'Question not available in replay') from None
