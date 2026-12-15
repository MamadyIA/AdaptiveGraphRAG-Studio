"""Recompute the paired D3 experiment and optional matched CPU generations."""

import argparse
from collections import Counter
from hashlib import sha256
import importlib.metadata as metadata
import json
from pathlib import Path
import random
from statistics import mean, median
from time import perf_counter, sleep

from live_app.settings import BUNDLE, HF, ROOT, sha_file
from demo_v2.archive import archived_study
from rag_engine.resources import ResourceStore

from . import protocol as rules


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    temporary.replace(path)


def alias(uid):
    return sha256(f'AGR-SCI-001:{uid}'.encode()).hexdigest()[:16]


def cohort(store):
    allowed = set(archived_study()['parameters']['evaluation'])
    questions = {alias(uid): uid for uid in store.public_uids if alias(uid) in allowed}
    if questions.keys() != allowed or len(questions) != 46:
        raise ValueError('Cohorte D3 historique incomplète ou avec réservation incompatible.')
    return {key: store.questions[uid] for key, uid in sorted(questions.items())}


def generation_cases(questions):
    first = {}
    for key, case in questions.items():
        first.setdefault((case['domain'], case['label']), key)
    return sorted(first.values())


def row_metrics(case, key, run):
    from rag_engine import frozen_core as core

    sources = run['sources']
    ids = [s['chunk_id'] for s in sources]
    initial = [s['chunk_id'] for s in run['initial_sources']]
    reference_ranks = [i for i, s in enumerate(sources, 1) if s['source'] == case['source']]
    ranking = run['ranking']
    ranked_sources = [dict(text=core.chunk_lookup.loc[pid].text) for pid in ranking[:10]] if ranking is not None else None
    return {
        'case': key, 'arm': run['arm'], 'domain': case['domain'], 'category': case['label'],
        'predicted': run['classification']['predicted_label'] if run['classification'] else None,
        'classification': run['classification'], 'signals': run['initial_signals'],
        'risks': run['initial_risks'], 'supplementary_risks': run['supplementary_risks'],
        'historical_route': run['historical_route'], 'route': run['route'], 'graph': run['graph'],
        'source_hit': int(bool(reference_ranks)), 'source_rr': 1 / reference_ranks[0] if reference_ranks else 0.0,
        'evidence_term_overlap': core.evidence_term_overlap(case['evidence'], sources),
        'evidence_term_overlap_at_10': core.evidence_term_overlap(case['evidence'], ranked_sources) if ranked_sources is not None else None,
        'budget': run['budget'], 'prompt_tokens': run['retrieval_input_tokens'],
        'output_tokens': 0, 'latency_s': run['retrieval_pipeline_s'],
        'observed_arm_s': run['observed_arm_s'], 'reused_stages': run['reused_stages'],
        'rerank_replayed': run['rerank_replayed'],
        'models': run['model_calls'], 'ppr_calls': run['ppr_calls'], 'reranker_pairs': run['reranker_pairs'],
        'initial_ranking': run['initial_ranking'], 'initial_context': initial, 'ranking': run['ranking'],
        'rendered': ids, 'added_to_initial_context': [i for i in ids if i not in initial] if initial else None,
        'removed_from_initial_context': [i for i in initial if i not in ids] if initial else None,
        'admissions': run['admissions'], 'graph_ranking': run['graph_ranking'],
        'ppr': run['graph_metrics'], 'reranker': run['reranker_metrics'],
        'target_states_initial': [{k: v for k, v in item.items() if k != 'text'} for item in run['targets_initial']],
        'target_states_final': [{k: v for k, v in item.items() if k != 'text'} for item in run['targets_final']],
        'paths': run['paths'],
    }


def paired(rows, reference, experiment, *, graph_only=False):
    before = {r['case']: r for r in rows if r['arm'] == reference}
    after = {r['case']: r for r in rows if r['arm'] == experiment}
    if before.keys() != after.keys():
        raise ValueError('Unpaired experimental arms')
    pairs = [(a, after[key]) for key, a in before.items() if not graph_only or after[key]['route'] == 'graph']
    differences = []
    for a, b in pairs:
        x, y = a['evidence_term_overlap'], b['evidence_term_overlap']
        differences.extend([y - x] if x is not None and y is not None else [])
    return {
        'reference': reference, 'experiment': experiment, 'n': len(pairs), 'lexical_n': len(differences),
        'lexical_delta': mean(differences) if differences else None,
        'lexical_improved_tied_degraded': [sum(condition(x) for x in differences) for condition in
                                         (lambda x: x > 0, lambda x: x == 0, lambda x: x < 0)],
        'route_changed': sum(a['route'] != b['route'] for a, b in pairs),
        'rank_observed_n': sum(a['ranking'] is not None and b['ranking'] is not None for a, b in pairs),
        'rank_changed': sum(a['ranking'] != b['ranking'] for a, b in pairs
                            if a['ranking'] is not None and b['ranking'] is not None),
        'rendered_order_changed': sum(a['rendered'] != b['rendered'] for a, b in pairs),
        'rendered_set_changed': sum(set(a['rendered']) != set(b['rendered']) for a, b in pairs),
        'mean_input_token_delta': mean(b['prompt_tokens'] - a['prompt_tokens'] for a, b in pairs) if pairs else None,
    }


def summary(rows):
    output = {}
    for arm in (*rules.PRIMARY, *rules.CONTROLS):
        current = [r for r in rows if r['arm'] == arm]
        if not current:
            continue
        values = {key: [r[key] for r in current if r[key] is not None] for key in
                  ('evidence_term_overlap', 'evidence_term_overlap_at_10', 'source_hit', 'source_rr', 'prompt_tokens')}
        latencies = [r['latency_s'] for r in current if r['latency_s'] is not None]
        output[arm] = {
            'n': len(current), **{k: mean(v) if v else None for k, v in values.items()},
            'lexical_at_10_n': len(values['evidence_term_overlap_at_10']),
            'latency_n': len(latencies),
            'latency_median_s': median(latencies) if latencies else None,
            'latency_mean_s': mean(latencies) if latencies else None,
            'rerank_replayed': sum(r['rerank_replayed'] for r in current),
            'routes': dict(Counter(r['route'] for r in current)),
            'model_calls': {m: sum(r['models'][m] for r in current) for m in current[0]['models']},
            'ppr_calls': sum(r['ppr_calls'] for r in current),
            'reranker_pairs': sum(r['reranker_pairs'] for r in current),
            'reasons': dict(Counter(e['reason'] for r in current for e in r['admissions'])),
            'accepted': sum(e['accepted'] for r in current for e in r['admissions']),
        }
    contrasts = [paired(rows, 'd2', 'd3'), paired(rows, 'd2', 'unprotected_g1'),
                 paired(rows, 'unprotected_g1', 'd3', graph_only=True)]
    if 'd3_g5' in output:
        contrasts.extend(paired(rows, x, y, graph_only=True) for x, y in (
            ('unprotected_g5', 'd3_g5'), ('unprotected_g1', 'unprotected_g5'), ('d3', 'd3_g5')))
    return dict(arms=output, paired=contrasts)


def validate_retrieval(output, pilot=None):
    """Check pairing, controls and the realized context in the saved scientific export."""
    rows = json.loads((output / 'question_results.json').read_text(encoding='utf-8'))
    report = json.loads((output / 'retrieval_summary.json').read_text(encoding='utf-8'))
    by_pair = {(r['case'], r['arm']): r for r in rows}
    arms = set(report['arms'])
    expected = {(key, arm) for key in report['cases'] for arm in arms}
    if set(by_pair) != expected or len(rows) != len(expected) or len(report['cases']) != 46:
        raise ValueError('Incomplete or duplicate paired retrieval observations.')
    physical = Counter()
    for row in rows:
        key, arm = row['case'], row['arm']
        if not 0 < row['prompt_tokens'] <= row['budget'] or len(set(row['rendered'])) != len(row['rendered']):
            raise ValueError(f'Invalid rendered context for {key}/{arm}.')
        if row['ppr_calls'] != int(row['route'] == 'graph') or row['models']['llm'] != 0:
            raise ValueError(f'Unexpected model or PPR calls for {key}/{arm}.')
        physical['classifier'] += row['models']['classifier']
        physical['embedding'] += row['models']['embedding'] - int('embedding' in row['reused_stages'])
        physical['reranker'] += row['models']['reranker'] - int(row['rerank_replayed'] or 'rerank' in row['reused_stages'])
        physical['ppr'] += row['ppr_calls']
        if arm in rules.CONTROLS:
            d3 = by_pair[key, 'd3']
            if (row['route'], row['budget'], row['initial_context']) != (d3['route'], d3['budget'], d3['initial_context']):
                raise ValueError(f'Control route or starting context changed for {key}/{arm}.')
            if arm in ('unprotected_g1', 'unprotected_g5') and row['route'] == 'graph':
                graph_arm = 'd3' if arm == 'unprotected_g1' else 'd3_g5'
                if row['graph_ranking'] != by_pair[key, graph_arm]['graph_ranking']:
                    raise ValueError(f'Control PPR ranking changed for {key}/{arm}.')
        if arm not in ('d3', 'd3_g5') or row['route'] != 'graph':
            continue
        initial, rendered = row['initial_context'], row['rendered']
        prefix = initial[:rules.PROTECTED_PREFIX]
        accepted = {event['passage_id'] for event in row['admissions'] if event['accepted']}
        before = {item['target'] for item in row['target_states_initial'] if item['state'] == 'covered'}
        after = {item['target'] for item in row['target_states_final'] if item['state'] == 'covered'}
        if (rendered[:len(prefix)] != prefix or len(accepted) > rules.MAX_COMPLEMENTS
                or accepted != set(rendered) - set(initial) or not accepted <= row['paths'].keys() or not before <= after):
            raise ValueError(f'Protected integration contract failed for {key}/{arm}.')
    stats = {'rows': len(rows), 'questions': len(report['cases']), 'arms': sorted(arms),
             'physical_calls': {**physical, 'llm': 0}, 'budgets_and_controls_verified': True}
    if pilot is not None:
        live = json.loads(pilot.read_text(encoding='utf-8'))['rows']
        stats['live_cpu_pilot'] = [{
            'case': r['case'], 'arm': r['arm'], 'route': r['route'], 'observed_arm_s': r['observed_arm_s'],
            'prompt_tokens': r['prompt_tokens'], 'equal_rendered_order': r['rendered'] == by_pair[r['case'], r['arm']]['rendered'],
        } for r in live]
    write_json(output / 'checks.json', stats)


def execute(output, scratch, include_g5, *, archived_rerank=False):
    from live_app.worker import retrieval_runtime
    from rag_engine import frozen_core as core
    from .graph import g5_support
    from .policy import Retrieval

    store = ResourceStore(BUNDLE)
    questions = cohort(store)
    generation = generation_cases(questions)
    arms = (*rules.PRIMARY, *rules.CONTROLS) if include_g5 else (*rules.PRIMARY, 'unprotected_g1')
    rows, inputs, setup, historical = [], [], {}, Counter()
    started = perf_counter()
    for domain in ('novel', 'medical'):
        start = perf_counter()
        graphs = {}
        with retrieval_runtime(domain, lambda _: None, graph_support=graphs, reuse_models=True) as tokenizer:
            engine = Retrieval(graphs)
            core.graph_indexes[domain]
            if include_g5:
                engine.g5[domain] = g5_support(domain)
            setup[domain] = perf_counter() - start
            print(f'{domain}: ressources et modèles chargés ({setup[domain]:.1f} s)', flush=True)
            for key, case in questions.items():
                if case['domain'] != domain:
                    continue
                order = list(arms)
                random.Random(key).shuffle(order)
                replay = None
                if archived_rerank:
                    replay = lambda adaptive, budget: replay_rerank(store, case, adaptive, budget)
                results = measure_arms(engine, case['question'], domain, order, rerank_replay=replay)
                for arm in arms:
                    run = results[arm]
                    row = row_metrics(case, key, run)
                    rows.append(row)
                    if arm in (*rules.PRIMARY[:3], 'd2'):
                        name = 'adaptive_d2' if arm == 'd2' else arm
                        archived = store.contexts[case['uid'], name]
                        historical[f'{arm}_same_rendered_order'] += row['rendered'] == [
                            s['chunk_id'] for s in archived['sources']]
                    if key in generation and arm in rules.PRIMARY:
                        inputs.append({
                            'case': key, 'arm': arm, 'budget': run['budget'],
                            'retrieval_input_tokens': run['retrieval_input_tokens'], 'sources': run['sources'],
                            'prompt': tokenizer.apply_chat_template(run['messages'], tokenize=False, add_generation_prompt=True),
                        })
                print(f'{len(rows) // len(arms)}/{len(questions)} {key} {results["d3"]["route"]}', flush=True)
                write_json(scratch / 'retrieval_progress.json', {'rows': rows, 'generation_inputs': inputs})
    write_json(scratch / 'generation_inputs.json', inputs)
    write_json(output / 'question_results.json', rows)
    write_json(output / 'retrieval_summary.json', {
        **summary(rows), 'version': rules.VERSION, 'setup_s': setup,
        'campaign_elapsed_s': perf_counter() - started,
        'latency_method': ('Observed arm time adjusted for reuse of measured embedding and rerank durations. '
                           'Shared graph/index/model instances; first model use includes model loading. '
                           'Arm latency is unavailable when historical reranking was replayed.'),
        'rerank_mode': 'verified_rendered_archive' if archived_rerank else 'recomputed',
        'cases': list(questions), 'generation_cases': generation, 'historical_exact_order_matches': dict(historical),
        'manifest_sha256': sha_file(HF / 'manifest.json'), 'bundle_sha256': sha_file(BUNDLE),
        'packages': {n: metadata.version(n) for n in (
            'torch', 'transformers', 'sentence-transformers', 'faiss-cpu', 'numpy', 'pandas', 'spacy',
            'en-core-web-sm', 'scikit-learn', 'pyarrow',
        )},
    })


def replay_rerank(store, case, adaptive, budget):
    from rag_engine import frozen_core as core

    source = store.contexts[case['uid'], 'adaptive_d2' if adaptive else 'rerank']
    if source['route'] != 'rerank' or source['input_budget'] != budget:
        return None
    rows = core.chunk_lookup.loc[[s['chunk_id'] for s in source['sources']]].copy()
    rows['rank'] = [s['rank'] for s in source['sources']]
    context = core.build_context(case['question'], rows, max_input_tokens=budget)
    if context['sources'] != source['sources'] or context['input_tokens'] != source['prompt_tokens']:
        raise ValueError('Le contexte de reranking rejoué diffère du contexte scellé.')
    return context


def measure_arms(engine, question, domain, order, *, rerank_replay=None):
    """Share identical model work within a question and retain measured stage costs."""
    from rag_engine import frozen_core as core

    rerank = core.vector_retrieve_reranked
    cached = None
    encode = core.embedding_model.encode
    first_encoding = None
    embedding_used = False
    reused, results = [], {}

    def shared_rerank(*args, **kwargs):
        nonlocal cached
        start = perf_counter()
        if cached is None:
            cached = result, duration = rerank(*args, **kwargs), perf_counter() - start
            return result
        result, duration = cached
        reused.append(('rerank', duration - (perf_counter() - start)))
        return result

    def shared_encode(*args, **kwargs):
        nonlocal first_encoding, embedding_used
        use_cached_cost = not embedding_used and first_encoding is not None
        embedding_used = True
        if first_encoding is None:
            start = perf_counter()
            value = encode(*args, **kwargs)
            first_encoding = value, perf_counter() - start
            return value
        value, duration = first_encoding
        # Both reranking and PPR scores use the same question embedding.
        if use_cached_cost:
            reused.append(('embedding', duration))
        return value.copy()

    with core.temporary_globals({'vector_retrieve_reranked': shared_rerank}):
        core.embedding_model.encode = shared_encode
        core.embedding_model.key = None
        try:
            for arm in order:
                reused.clear()
                embedding_used = False
                result = engine.retrieve(question, domain, arm=arm, rerank_replay=rerank_replay)
                result['observed_arm_s'] = result['retrieval_pipeline_s']
                result['retrieval_pipeline_s'] += sum(cost for _, cost in reused)
                if result['rerank_replayed']:
                    result['retrieval_pipeline_s'] = None
                result['reused_stages'] = dict(reused)
                results[arm] = result
        finally:
            del core.embedding_model.encode
    return results


def available_generation_inputs(scratch, expected, *, follow=False):
    final = scratch / 'generation_inputs.json'
    progress = scratch / 'retrieval_progress.json'
    seen = set()
    deadline = perf_counter() + 900
    while seen != expected:
        complete = final.is_file()
        if complete:
            inputs = json.loads(final.read_text(encoding='utf-8'))
        elif follow and progress.is_file():
            inputs = json.loads(progress.read_text(encoding='utf-8'))['generation_inputs']
        elif follow:
            inputs = []
        else:
            raise FileNotFoundError(final)
        pairs = {(r['case'], r['arm']) for r in inputs}
        if len(inputs) != len(pairs) or not pairs <= expected or (complete and pairs != expected):
            raise ValueError('Comparative generation inputs do not match the frozen paired cohort.')
        for item in inputs:
            key = item['case'], item['arm']
            if key not in seen:
                seen.add(key)
                yield item
        if seen != expected:
            if perf_counter() > deadline:
                raise TimeoutError('Les contextes manquants ne sont pas arrivés dans les 15 minutes.')
            sleep(3)


def summarize_generation(output, keys, rows, failures, *, interrupted=False):
    from live_app.settings import GGUF_SHA

    complete_keys = [key for key, count in Counter(r['case'] for r in rows).items() if count == len(rules.PRIMARY)]
    complete_rows = [r for r in rows if r['case'] in complete_keys]
    write_json(output / 'generation_results.json', rows)
    write_json(output / 'generation_summary.json', {
        'planned_cases': keys, 'cases': sorted(complete_keys), 'failures': failures, 'interrupted': interrupted,
        'model_sha256': GGUF_SHA, 'output_limit': rules.GENERATION_LIMIT,
        'arms': {arm: {metric: mean(r[metric] for r in complete_rows if r['arm'] == arm) for metric in
                       ('input_tokens', 'output_tokens', 'total_tokens', 'generation_s', 'rouge_l', 'llm_calls')}
                 for arm in rules.PRIMARY} if complete_rows else {},
    })


def generate_comparison(output, scratch, *, follow=False):
    from live_app.generator import complete, local_server
    from rag_engine.frozen_core import rouge_l_local

    questions = cohort(ResourceStore(BUNDLE))
    keys = generation_cases(questions)
    expected = {(key, arm) for key in keys for arm in rules.PRIMARY}
    inputs = available_generation_inputs(scratch, expected, follow=follow)
    first = next(inputs)
    from itertools import chain

    rows, responses, failures = [], [], []
    with local_server(scratch / 'llama.log', lambda stage: print(stage, flush=True)):
        for index, item in enumerate(chain((first,), inputs), 1):
            case = questions[item['case']]
            row = {'case': item['case'], 'arm': item['arm'], 'domain': case['domain'], 'category': case['label']}
            prompt_digest = sha256(item['prompt'].encode()).hexdigest()
            try:
                result = complete(item, rules.GENERATION_LIMIT)
            except (OSError, RuntimeError, ValueError) as exc:
                failures.append({**row, 'error': str(exc)})
                write_json(scratch / 'generation_failures.json', failures)
                print(f'{index}/{len(expected)} {item["case"]} {item["arm"]} échec : {exc}', flush=True)
                continue
            row.update({k: result[k] for k in ('input_tokens', 'output_tokens', 'total_tokens', 'generation_s',
                                               'tokenizer_delta', 'stop_type', 'citations', 'invalid_citations')})
            row.update(rouge_l=rouge_l_local(case['answer'], result['answer']), prompt_sha256=prompt_digest,
                       answer_sha256=sha256(result['answer'].encode()).hexdigest(), llm_calls=1)
            rows.append(row)
            responses.append({**row, 'answer': result['answer']})
            write_json(scratch / 'generation_responses.json', responses)
            print(f'{index}/{len(expected)} {item["case"]} {item["arm"]} {result["generation_s"]:.1f} s', flush=True)
    summarize_generation(output, keys, rows, failures)


def export_partial_generation(output, scratch):
    inputs = json.loads((scratch / 'generation_inputs.json').read_text(encoding='utf-8'))
    planned = {(r['case'], r['arm']): sha256(r['prompt'].encode()).hexdigest() for r in inputs}
    responses = json.loads((scratch / 'generation_responses.json').read_text(encoding='utf-8'))
    failures_file = scratch / 'generation_failures.json'
    failures = json.loads(failures_file.read_text(encoding='utf-8')) if failures_file.exists() else []
    rows, seen = [], set()
    for entry in responses:
        row = dict(entry)
        key = row['case'], row['arm']
        if (key in seen or planned.get(key) != row['prompt_sha256']
                or sha256(row.pop('answer').encode()).hexdigest() != row['answer_sha256']):
            raise ValueError('The generation checkpoint cannot be linked to the frozen retrieval prompts.')
        seen.add(key)
        rows.append(row)
    summarize_generation(output, sorted({key for key, _ in planned}), rows, failures, interrupted=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('freeze', 'retrieve', 'generate', 'validate', 'export-partial-generation'))
    parser.add_argument('--output', type=Path, default=ROOT / 'docs/qualification/AGR-D3-FINAL/results')
    parser.add_argument('--scratch', type=Path, default=ROOT / '.runtime/agr-d3-final')
    parser.add_argument('--g1-only', action='store_true')
    parser.add_argument('--archived-rerank', action='store_true')
    parser.add_argument('--follow', action='store_true')
    parser.add_argument('--pilot', type=Path)
    args = parser.parse_args()
    freeze = args.output.parent / 'FROZEN_PARAMETERS.json'
    expected = json.loads(json.dumps(rules.parameters()))
    if args.phase == 'freeze':
        if freeze.exists():
            raise ValueError('Le protocole est déjà figé.')
        write_json(freeze, expected)
    elif json.loads(freeze.read_text(encoding='utf-8')) != expected:
        raise ValueError('Le protocole courant diverge du protocole figé.')
    elif args.phase == 'retrieve':
        execute(args.output, args.scratch, not args.g1_only, archived_rerank=args.archived_rerank)
    elif args.phase == 'validate':
        validate_retrieval(args.output, args.pilot)
    elif args.phase == 'export-partial-generation':
        export_partial_generation(args.output, args.scratch)
    else:
        generate_comparison(args.output, args.scratch, follow=args.follow)


if __name__ == '__main__':
    main()
