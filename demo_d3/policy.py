"""D3 routing and protected integration on the actual D2-rendered context."""

from math import isfinite
from time import perf_counter

from rag_engine import frozen_core as core
from rag_engine.information_gap import extract_targets, named_entity_targets

from . import protocol as rules
from .graph import common_relevance, g5_support, ppr, source_paths


def information_targets(question):
    literal = extract_targets(question)
    return literal if literal.relations else named_entity_targets(question, core.nlp, core.NAMED_ENTITY_TYPES)


def coverage(question, targets, sources):
    rendered = {s['chunk_id']: ' ' + ' '.join(core.d2_words(s['text'])) + ' ' for s in sources}
    output = []
    for target in targets.entities:
        literal = question[slice(*target.span)]
        words = ' '.join(core.d2_words(literal))
        known = target.reliable and bool(words)
        hits = [pid for pid, text in rendered.items() if known and f' {words} ' in text]
        state = ('covered' if hits else 'uncovered') if known else 'unknown'
        output.append(dict(target=target.key, kind='entity', text=literal, reliable=target.reliable,
                           state=state, passages=hits))
    for target in targets.relations:
        output.append(dict(target=target.key, kind='relation', text=question[slice(*target.span)],
                           reliable=target.reliable, state='unknown', passages=[],
                           reason='no_verified_relation_inventory_in_vector_context'))
    return output


def route(classification, risks, observations):
    entities = [t for t in observations if t['kind'] == 'entity' and t['reliable']]
    additions = []
    if any(t['state'] == 'uncovered' for t in entities):
        additions.append('missing_reliable_entity')
    covered = [set(t['passages']) for t in entities if t['state'] == 'covered']
    if (len(covered) >= 2 and not set.intersection(*covered)
            and classification['predicted_label'] in ('complex_reasoning', 'contextual_summarize')):
        additions.append('dispersed_reliable_entities')
    extra_risks = {
        'missing_reliable_entity': 'missing_entities',
        'dispersed_reliable_entities': 'low_term_coverage',
    }
    selected = core.select_d2_route(classification, [*risks, *(extra_risks[r] for r in additions)])
    return selected, additions


def _covered(observations):
    return {item['target'] for item in observations if item['state'] == 'covered'}


def _ids(context):
    return [item['chunk_id'] for item in context['sources']]


def protected_context(question, domain, initial, candidates, paths, targets, budget):
    base = initial['context_data']
    direct_ids = _ids(base)
    before = coverage(question, targets, base['sources'])
    unresolved_relation = any(t['kind'] == 'relation' and t['reliable'] and t['state'] == 'unknown' for t in before)
    direct_ranked = set(initial['passages'].chunk_id)
    relevance = common_relevance(question, domain, dict.fromkeys([*direct_ids, *candidates.chunk_id]))
    current = base
    accepted, events = [], []
    for pid in candidates.chunk_id:
        ids, source = _ids(current), core.chunk_lookup.loc[pid]
        current_rows = core.chunk_lookup.loc[ids]
        score = relevance.get(pid)
        novelty = 1 - max(core.d2_jaccard(core.d2_shingles(source.text), core.d2_shingles(s['text']))
                          for s in current['sources'])
        path = paths.get(pid, [])
        anchors = [step for step in path if step['passage_id'] == pid]
        observation = coverage(question, targets, current['sources'])
        new_targets = _covered(coverage(question, targets, [{'chunk_id': pid, 'text': source.text}])) - _covered(observation)
        new_anchor = any(not ((current_rows.source == step['document']) &
                              (current_rows.start_char <= step['start']) &
                              (current_rows.end_char >= step['end'])).any() for step in anchors)
        event = dict(passage_id=pid, relevance=score, novelty=novelty, new_targets=sorted(new_targets),
                     new_anchor=new_anchor, accepted=False, victim=None)
        events.append(event)
        if pid in direct_ranked or pid in ids:
            event['reason'] = 'duplicate_passage'
        elif not anchors:
            event['reason'] = 'no_traceable_candidate_anchor'
        elif novelty < rules.NOVELTY_FLOOR:
            event['reason'] = 'near_duplicate'
        elif score is None or not isfinite(score) or score < rules.RELEVANCE_FLOOR:
            event['reason'] = 'relevance_below_floor'
        elif not (new_targets or new_anchor):
            event['reason'] = 'no_new_target_or_anchor'
        elif len(accepted) == rules.MAX_COMPLEMENTS:
            event['reason'] = 'complement_limit'
        else:
            result, reason, victim = _place(
                question, targets, observation, current, pid, budget, accepted, relevance, unresolved_relation,
            )
            event.update(reason=reason, victim=victim, accepted=result is not None)
            if result is not None:
                current = result
                accepted.append(pid)
    return current, events


def _place(question, targets, observation, current, pid, budget, accepted, relevance, unresolved_relation):
    ids = _ids(current)
    prefix = ids[:rules.PROTECTED_PREFIX]

    def render(proposed):
        if len(proposed) > core.FINAL_TOP_K:
            return None
        ranked = core.chunk_lookup.loc[proposed].copy()
        ranked['rank'] = range(1, len(ranked) + 1)
        candidate = core.build_context(question, ranked, max_input_tokens=budget)
        def blocks(context):
            return [(s['source_id'], s['chunk_id'], s['source'], s['text']) for s in context['sources'][:len(prefix)]]

        if _ids(candidate) == proposed and blocks(candidate) == blocks(current):
            return candidate
        return None

    appended = render([*ids, pid])
    if appended is not None:
        return appended, 'appended', None
    if unresolved_relation:
        return None, 'budget_and_indeterminate_relation', None
    reason = 'budget_or_protected_slots'
    for victim in reversed(ids[len(prefix):]):
        if victim in accepted:
            continue
        if victim not in relevance or relevance[pid] < relevance[victim] + rules.REPLACEMENT_MARGIN:
            reason = 'replacement_margin'
            continue
        proposed = [pid if key == victim else key for key in ids]
        fitted = render(proposed)
        if fitted is None:
            reason = 'token_budget'
            continue
        if not _covered(observation) <= _covered(coverage(question, targets, fitted['sources'])):
            reason = 'unique_target_coverage'
            continue
        return fitted, 'replaced', victim
    return None, reason, None


class Retrieval:
    """Session-local graph cache and the common entry point for live use and evaluation."""

    def __init__(self, support):
        self.support = support
        self.g5 = {}

    def graph(self, question, domain, vector, name):
        if name == 'G1':
            ranking, timings = ppr(question, domain, vector)
            graph = self.support[domain]
        elif name == 'G5':
            if domain not in self.g5:
                self.g5[domain] = g5_support(domain)
            index, graph = self.g5[domain]
            ranking, timings = ppr(question, domain, vector, index=index)
        else:
            raise ValueError(f'Unknown D3 graph {name}')
        return ranking, timings, graph

    def retrieve(self, question, domain, *, arm='d3', graph_name='G1', progress=lambda _: None, rerank_replay=None):
        if arm not in (*rules.PRIMARY, *rules.CONTROLS):
            raise ValueError(f'Unknown D3 arm {arm}')
        start = perf_counter()
        adaptive = arm not in ('vector', 'rerank', 'graph')
        uses_d3 = adaptive and arm != 'd2'
        protected = arm in ('d3', 'd3_g5')
        if arm.endswith('_g5'):
            graph_name = 'G5'
        if arm in ('d2', 'graph', 'unprotected_g1'):
            graph_name = 'G1'

        decision = core.classify_complexity(question) if adaptive else None
        label = decision['predicted_label'] if decision else None
        budget = core.D2_BUDGETS[label] if adaptive else core.MAX_INPUT_TOKENS
        initial_budget = budget
        progress('vector')
        vector, vector_s = core.vector_retrieve(question, domain, top_k=core.FINAL_TOP_K)
        current_route, historical_route = arm, None
        signals, risks, observations, extra = None, [], [], []
        initial, targets = None, None
        if adaptive:
            initial = core.prepare_d2_context(question, vector, budget)
            features = core.extract_query_features(question)
            signals = core.d2_evidence_signals(features, vector, initial)
            risks = core.identify_retrieval_risks(signals, decision)
            historical_route = core.select_d2_route(decision, risks)
            current_route = historical_route
        if uses_d3:
            targets = information_targets(question)
            observations = coverage(question, targets, initial['context_data']['sources'])
            current_route, extra = route(decision, risks, observations)

        ranking, graph_rank, reranker, graph_info, paths, events = vector, None, None, None, {}, []
        replay_context = None
        progress(current_route)
        if current_route == 'rerank':
            if label == 'fact_retrieval':
                budget = core.D2_FACT_EXPANDED_BUDGET
            if rerank_replay is not None:
                replay_context = rerank_replay(adaptive, budget)
            if replay_context is None:
                ranking, reranker = core.vector_retrieve_reranked(
                    question, domain, candidate_k=core.CANDIDATE_K, top_k=core.FINAL_TOP_K,
                )
        elif current_route == 'graph':
            graph_rank, graph_info, graph = self.graph(question, domain, vector, graph_name)
            ranking = core.fuse_passages(vector, graph_rank, top_k=2 * core.FINAL_TOP_K) if adaptive else graph_rank
            if protected:
                paths = source_paths(graph, vector.chunk_id, graph_rank.chunk_id,
                                     set(graph_info['matched_entities']), rules.MAX_PATH_EDGES)
        if replay_context is not None:
            context, ranked_ids = replay_context, None
        elif current_route == 'graph' and protected:
            context, events = protected_context(question, domain, initial, graph_rank, paths, targets, budget)
            ranked_ids = list(dict.fromkeys([*_ids(context), *initial['passages'].chunk_id]))[:core.FINAL_TOP_K]
        elif adaptive:
            prepared = initial if current_route == 'vector' else core.prepare_d2_context(question, ranking, budget)
            context, ranked_ids = prepared['context_data'], list(prepared['passages'].chunk_id)
        else:
            context = core.build_context(question, ranking, max_input_tokens=budget)
            ranked_ids = list(ranking.chunk_id)
        paths = {pid: path for pid, path in paths.items() if path}
        return {
            'arm': arm, 'version': rules.VERSION, 'question': question, 'domain': domain,
            'classification': decision, 'initial_signals': signals, 'initial_risks': risks,
            'historical_route': historical_route, 'route': current_route,
            'route_reason': (
                'fixed_baseline' if not adaptive else
                'supplementary_signal_changed_route' if current_route != historical_route else
                'category_and_risks_triggered_escalation' if current_route != 'vector' else
                'no_escalation_signal_for_category'
            ),
            'supplementary_risks': extra, 'targets_initial': observations,
            'targets_final': coverage(question, targets, context['sources']) if uses_d3 else [],
            'initial_budget': initial_budget, 'budget': budget, 'retrieval_input_tokens': context['input_tokens'],
            'initial_sources': initial['context_data']['sources'] if adaptive else [],
            'initial_ranking': list(vector.chunk_id), 'ranking': ranked_ids,
            'graph': graph_name if graph_info else None, 'graph_metrics': graph_info,
            'graph_ranking': list(graph_rank.chunk_id) if graph_rank is not None else [],
            'paths': paths, 'admissions': events, 'reranker_metrics': reranker,
            'rerank_replayed': replay_context is not None,
            'sources': context['sources'], 'context': context['context'], 'messages': context['messages'],
            'model_calls': {'classifier': int(adaptive), 'embedding': 1,
                            'reranker': int(current_route == 'rerank'), 'llm': 0},
            'reranker_pairs': reranker['candidates_count'] if reranker else core.CANDIDATE_K if replay_context else 0,
            'ppr_calls': int(graph_info is not None), 'vector_time_s': vector_s,
            'retrieval_pipeline_s': perf_counter() - start,
        }
