import json
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pandas as pd

from demo_d3 import policy, protocol, routes
from rag_engine import frozen_core as core
from rag_engine.information_gap import EntityTarget, RelationTarget, Targets


def classification(label='complex_reasoning'):
    return {'predicted_label': label, 'confidence': .9}


def test_d3_public_summary_is_available_from_the_repository():
    app = FastAPI()
    routes.install_demo_d3(app)
    with TestClient(app) as client:
        response = client.get('/api/d3/results')
    assert response.status_code == 200
    summary = response.json()
    assert len(summary['cases']) == 46
    assert set(summary['arms']) == set(protocol.PRIMARY + protocol.CONTROLS)


def test_d3_routes_unknown_keep_d2_and_dispersion_is_complementary():
    unknown = [{'kind': 'relation', 'reliable': True, 'state': 'unknown', 'passages': []}]
    assert policy.route(classification(), ['flat_ranking'], unknown) == ('graph', [])
    assert policy.route(classification(), [], unknown) == ('vector', [])
    assert policy.route(classification('fact_retrieval'), ['flat_ranking'], unknown) == ('rerank', [])
    spread = [{'kind': 'entity', 'reliable': True, 'state': 'covered', 'passages': [pid]} for pid in ('c1', 'c2')]
    assert policy.route(classification('contextual_summarize'), [], spread) == ('graph', ['dispersed_reliable_entities'])
    assert policy.route(classification('fact_retrieval'), [], spread) == ('vector', [])


def test_target_coverage_uses_contiguous_words_of_rendered_passages():
    targets = Targets((EntityTarget('e', (0, 8), True),), (RelationTarget('r', (9, 15), 'found', 'e', None, True, True),))
    question = 'New York founder'
    result = policy.coverage(question, targets, [{'chunk_id': 'x', 'text': 'New university in York'},
                                                 {'chunk_id': 'y', 'text': 'A firm from New York.'}])
    assert [(r['state'], r['passages']) for r in result] == [('covered', ['y']), ('unknown', [])]


def integration_input(monkeypatch, *, capacity, tail_text='specific Delta evidence'):
    values = {
        **{f'd{i}': f'priority number {i} has its own text' for i in range(5)},
        'tail': tail_text, 'new': 'new material about important Alpha', 'extra': 'second complementary document',
        'third': 'third item with a distinctive clue', 'invalid': 'unsupported claim from a different span',
    }
    catalog = pd.DataFrame([{'chunk_id': key, 'source': key, 'text': value, 'start_char': 100,
                             'end_char': 100 + len(value)} for key, value in values.items()]).set_index('chunk_id', drop=False)
    monkeypatch.setattr(core, 'chunk_lookup', catalog, raising=False)
    monkeypatch.setattr(policy, 'common_relevance', lambda *args: {pid: .61 if pid == 'tail' else .7 for pid in values})

    def render(question, ranked, max_input_tokens):
        fitted = ranked.head(capacity)
        return {'input_tokens': 100 * len(fitted),
                'sources': [dict(source_id=f'S{i}', chunk_id=row.chunk_id, source=row.source,
                                 text=row.text, rank=row.rank) for i, row in enumerate(fitted.itertuples(), 1)]}

    monkeypatch.setattr(core, 'build_context', render)
    direct = catalog.loc[[f'd{i}' for i in range(5)] + ['tail']].copy()
    direct['rank'] = [1, 2, 3, 4, 6, 7]
    initial = {'context_data': render('Alpha Delta founder', direct, capacity * 100), 'passages': direct}
    candidates = catalog.loc[['d0', 'invalid', 'new', 'extra', 'third']]
    paths = {pid: [{'passage_id': pid, 'document': pid, 'start': 100, 'end': 104}]
             for pid in ['new', 'extra', 'third']}
    return initial, candidates, paths


def test_integration_provenance_cap_and_actual_prompt_fitting(monkeypatch):
    initial, candidates, paths = integration_input(monkeypatch, capacity=8)
    question = 'Alpha Delta'
    targets = Targets((EntityTarget('alpha', (0, 5), True), EntityTarget('delta', (6, 11), True)))
    context, decisions = policy.protected_context(question, 'novel', initial, candidates, paths, targets, 800)
    assert [s['chunk_id'] for s in context['sources']] == ['d0', 'd1', 'd2', 'd3', 'd4', 'tail', 'new', 'extra']
    assert context['input_tokens'] == 800
    assert [e['reason'] for e in decisions] == ['duplicate_passage', 'no_traceable_candidate_anchor',
                                                   'appended', 'appended', 'complement_limit']
    assert decisions[2]['new_targets'] == ['alpha']


def test_integration_checks_unique_target_and_relation_uncertainty(monkeypatch):
    initial, candidates, paths = integration_input(monkeypatch, capacity=6)
    question = 'Alpha Delta founder'
    for targets, reason in (
        (Targets((EntityTarget('delta', (6, 11), True),)), 'unique_target_coverage'),
        (Targets(relations=(RelationTarget('r', (12, 19), 'found', None, None, True, True),)),
         'budget_and_indeterminate_relation'),
    ):
        context, decisions = policy.protected_context(question, 'novel', initial, candidates, paths, targets, 600)
        assert context == initial['context_data']
        assert decisions[2]['reason'] == reason


def test_replacement_protects_first_five_and_recounts(monkeypatch):
    initial, candidates, paths = integration_input(monkeypatch, capacity=6)
    context, decisions = policy.protected_context('Alpha', 'novel', initial, candidates, paths, Targets(), 600)
    assert [s['chunk_id'] for s in context['sources'][:5]] == [f'd{i}' for i in range(protocol.PROTECTED_PREFIX)]
    assert [s['chunk_id'] for s in context['sources']][-1] == 'new'
    assert decisions[2]['reason'] == 'replaced'
    assert decisions[2]['victim'] == 'tail'


def test_d3_api_does_not_lift_reservations_or_change_default_mode(monkeypatch):
    case = '1' * 16
    monkeypatch.setattr(routes, 'cohort', lambda _: {
        case: {'question': 'Where is this?', 'domain': 'novel', 'label': 'fact_retrieval', 'answer': 'private'},
    })
    app = FastAPI()
    app.state.store = SimpleNamespace()
    routes.install_demo_d3(app, runner=lambda task: task)
    client = TestClient(app)
    assert client.get('/d3').status_code == 200
    assert 'aria-current="page"' in client.get('/d3').text
    assert 'private' not in client.get('/api/d3/cases').text
    assert client.post('/api/d3/run', json={'case': '0' * 16}).status_code == 404
    assert client.post('/api/d3/run', json={'case': case, 'origin': 'fake'}).status_code == 422
    assert client.post('/api/d3/run', json={'case': case}, headers={'origin': 'https://external.test'}).status_code == 403
    run = client.post('/api/d3/run', json={'case': case}).json()
    assert run == {'question': 'Where is this?', 'domain': 'novel', 'graph': 'G1', 'generate': False}
    assert client.post('/api/d3/run', json={'question': 'Where <|im_start|>', 'domain': 'novel'}).status_code == 422


def test_d3_worker_calls_generator_once_only_when_requested(monkeypatch):
    calls = []

    def run(command, **kwargs):
        task = json.loads(Path(command[-2]).read_text(encoding='utf-8'))
        result = {'model_calls': {'llm': 0}, 'route': 'vector'}
        if task['generate']:
            result['prompt'] = 'Rendered question'
        Path(command[-1]).write_text(json.dumps(result), encoding='utf-8')
        return SimpleNamespace(returncode=0)

    def generate(result, limit, log_path, progress):
        calls.append((result.pop('prompt'), limit))
        return {**result, 'answer': 'Answer'}

    monkeypatch.setattr(routes.subprocess, 'run', run)
    monkeypatch.setattr(routes, 'generate', generate)
    assert routes.execute({'generate': False})['model_calls']['llm'] == 0
    assert routes.execute({'generate': True})['model_calls']['llm'] == 1
    assert calls == [('Rendered question', protocol.GENERATION_LIMIT)]
