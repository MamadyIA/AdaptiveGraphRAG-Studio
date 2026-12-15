"""Project qualified D3 observations into a read-only replay view."""

from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from fastapi import HTTPException

from graph_lab_app.routes import DATA, Lab
from .protocol import CONTROLS, PRIMARY, PROTECTED_PREFIX

RESULTS = Path(__file__).resolve().parents[1] / 'docs/qualification/AGR-D3-FINAL/results'
PINS = {
    'question_results.json': '9907e1b58f4fbf4cd72b4b7f02f1fbb6222ba5f80a08fcc4eeef73f9406bc664',
    'retrieval_summary.json': '7e8ffbc91d557763b1a8ca0b9da2966811f0cb6e0d33f969fd896222410f94ce',
}
EXAMPLES = {
    'c74dc2cb1d320ca1': ('vector', False, 'Vector RAG'),
    '57493cae08c89c00': ('rerank', False, 'Reranking'),
    '6ec3c54e37e5f2a7': ('graph', True, 'GraphRAG avec complément'),
    '4f7c7661137e208f': ('graph', False, 'GraphRAG sans complément'),
}
LAB = Lab(DATA)


@lru_cache(maxsize=len(PINS))
def verified(name):
    try:
        raw = (RESULTS / name).read_bytes()
        if sha256(raw).hexdigest() != PINS[name]:
            raise ValueError('Empreinte D3 différente.')
        return json.loads(raw)
    except (OSError, ValueError) as error:
        raise HTTPException(503, 'Les résultats D3 qualifiés sont indisponibles.') from error


def observations(questions):
    rows = verified('question_results.json')
    index = {(row['case'], row['arm']): row for row in rows}
    if len(index) != len(rows) or index.keys() != {
        (alias, arm) for alias in questions for arm in (*PRIMARY, *CONTROLS)
    }:
        raise HTTPException(503, 'La cohorte D3 publiée diffère des observations qualifiées.')
    for alias, (route, accepted, _) in EXAMPLES.items():
        row = index[alias, 'd3']
        if row['route'] != route or any(e['accepted'] for e in row['admissions']) != accepted:
            raise HTTPException(503, 'Un cas de démonstration diverge de sa trace qualifiée.')
    return index


def public_metrics(row):
    fields = ('case', 'arm', 'domain', 'category', 'route', 'evidence_term_overlap', 'source_hit',
              'source_rr', 'prompt_tokens', 'budget', 'latency_s', 'rerank_replayed')
    return {**{key: row[key] for key in fields},
            'accepted': sum(e['accepted'] for e in row['admissions'])}


def _texts(ids, domain):
    try:
        with LAB.conn() as database:
            placeholders = ','.join('?' for _ in ids)
            rows = database.execute(
                f'SELECT id,source,text FROM chunks WHERE domain = ? AND id IN ({placeholders})', (domain, *ids),
            )
            return {row['id']: (row['source'], row['text']) for row in rows}
    except HTTPException:
        return {}


def trace(questions, alias, graph):
    case = questions.get(alias)
    if case is None:
        raise HTTPException(404, 'Cas indisponible dans la cohorte D3.')
    index = observations(questions)
    row = index[alias, 'd3_g5' if graph == 'G5' else 'd3']
    before = index[alias, 'd2']
    ids = dict.fromkeys([*row['initial_ranking'], *row['initial_context'], *row['rendered'],
                         *before['rendered'], *row['graph_ranking']])
    texts = _texts(ids, row['domain'])

    def sources(passage_ids):
        return [dict(chunk_id=pid, source_id=f'S{i}', source=texts.get(pid, (None, None))[0],
                     text=texts.get(pid, (None, None))[1]) for i, pid in enumerate(passage_ids, 1)]

    context = sources(row['rendered'])
    assembled = '\n\n'.join(
        f"[{s['source_id']}]\nDocument: {s['source']}\nPassage: {s['chunk_id']}\nText: {s['text']}"
        for s in context
    ) if all(s['text'] is not None for s in context) else None
    return {
        **public_metrics(row), 'origin': 'archive', 'question': case['question'],
        'translation': case.get('translation_fr'), 'classification': row['classification'],
        'initial_signals': row['signals'], 'initial_risks': row['risks'],
        'supplementary_risks': row['supplementary_risks'], 'historical_route': row['historical_route'],
        'route_reason': ('supplementary_signal_changed_route' if row['route'] != row['historical_route'] else
                         'no_escalation_signal_for_category' if row['route'] == 'vector' else
                         'category_and_risks_triggered_escalation'),
        'targets_initial': row['target_states_initial'], 'targets_final': row['target_states_final'],
        'initial_ranking': row['initial_ranking'], 'initial_sources': sources(row['initial_context']),
        'vector_sources': sources(row['initial_ranking']), 'sources': context, 'context': assembled,
        'retrieval_input_tokens': row['prompt_tokens'], 'graph': row['graph'], 'paths': row['paths'],
        'admissions': row['admissions'], 'graph_ranking': row['graph_ranking'], 'graph_metrics': row['ppr'],
        'protected': row['initial_context'][:PROTECTED_PREFIX] if row['graph'] else [],
        'd2': {**public_metrics(before), 'sources': sources(before['rendered'])},
    }
