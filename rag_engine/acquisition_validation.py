"""Structural checks for acquisitions issued by the experimental W/G runner."""

from collections import Counter
from math import isfinite

from .network_exploration import Acquisition, Request


class InvalidAcquisition(ValueError):
    pass


_ACCEPTED = frozenset({'admitted_trace_only', 'supporting_provenance'})
_GROUPED = _ACCEPTED | {'candidate_budget'}
_COLLECTED = _GROUPED | {'already_direct', 'duplicate_passage_or_anchor'}
_AUXILIARY_G = frozenset({'dominated_state', 'successor_cap', 'queue_cap'})
_REJECTED_G = frozenset({'outside_scope_or_document', 'incompatible_relation', 'policy_rejected'})


def _require(condition, reason):
    if not condition:
        raise InvalidAcquisition(reason)


def validate_acquisition(request: Request, arm: str, acquisition: Acquisition, w_row_limit: int):
    """Check completed/budget-censored outputs before any scoring or rendering."""
    a = acquisition
    b = request.budget
    _require(arm in ('W', 'G'), 'unknown_arm')
    counters = (a.visited, a.examined, a.evaluated, a.peak_queue, a.admissible, a.proofs_collected,
                a.proofs_rejected, a.states_dominated, a.states_admitted, a.distinct_passages, a.evaluations_completed)
    _require(all(type(n) is int and n >= 0 for n in counters), 'invalid_counter')
    _require(a.status in ('complete', 'budget_censored', 'no_neighbors'), 'acquisition_not_usable')
    _require(a.examined <= (min(600, b.arcs) if arm == 'G' else min(600, w_row_limit)), 'inspection_budget')
    _require(a.proofs_rejected <= a.proofs_collected == a.admissible <= a.examined, 'proof_budget_or_counts')
    _require(a.distinct_passages <= a.proofs_collected and
             len(a.candidates) == a.evaluations_completed == a.evaluated == min(40, b.candidates, a.distinct_passages),
             'passage_or_evaluation_budget')
    _require(len(a.events) <= 3*a.examined+4, 'event_budget')
    _require((a.status == 'budget_censored') == bool(a.limits_hit), 'inconsistent_censor_status')
    if a.status == 'no_neighbors':
        _require(not a.examined and not a.candidates and not a.events, 'neighbors_in_empty_trace')

    seeds = tuple(sorted(set(request.decision.eligible_seeds)))[:min(4, b.nodes)]
    if arm == 'G':
        effective_states = min(200, b.nodes)
        _require(a.w_index_receipt is None and len(seeds) <= a.peak_queue <= min(effective_states, a.states_admitted)
                 and a.visited <= min(effective_states, a.states_admitted)
                 and a.states_admitted <= len(seeds)+a.admissible and a.states_dominated <= a.admissible
                 and (a.visited or not a.examined), 'graph_state_budget_or_counts')
    else:
        _require(not any((a.visited, a.peak_queue, a.states_admitted, a.states_dominated)) and a.w_index_receipt is not None,
                 'graph_counters_in_w')

    counts = Counter(e.reason for e in a.events)
    auxiliary = _AUXILIARY_G if arm == 'G' else frozenset()
    rejected = _REJECTED_G if arm == 'G' else {'outside_scope'}
    _require(set(counts) <= _COLLECTED | auxiliary | rejected, 'invalid_or_late_trace_event')
    _require(sum(counts[key] for key in _COLLECTED) == a.proofs_collected
             and sum(counts[key] for key in _COLLECTED | rejected) == a.examined
             and counts['dominated_state'] <= a.states_dominated, 'inspection_event_counts')
    grouped = {event.passage.passage_id for event in a.events if event.reason in _GROUPED}
    _require(len(grouped) == a.distinct_passages, 'distinct_passage_count_mismatch')

    admitted_count = a.proofs_collected - a.proofs_rejected
    _require(sum(len(c.supporting_proofs) for c in a.candidates) == admitted_count, 'receipt_count_mismatch')
    _require(len({c.passage.passage_id for c in a.candidates}) == len(a.candidates), 'duplicate_candidate_passage')
    events = Counter(e for e in a.events if e.reason in _ACCEPTED)
    proofs, inspected_prefixes, expanded_parents = set(), set(), set()
    successors = {}
    for candidate in a.candidates:
        _require(candidate.relevance is None, 'scorer_must_run_only_in_integration')
        _require(bool(candidate.supporting_proofs), 'missing_primary_proof')
        first = candidate.supporting_proofs[0]
        _require((candidate.passage, candidate.evidence, candidate.channel, candidate.seed, candidate.path, candidate.cost)
                 == (first.passage, first.evidence, first.channel, first.seed, first.path, first.cost), 'primary_receipt_mismatch')
        for index, proof in enumerate(candidate.supporting_proofs):
            _require(proof.passage == candidate.passage and proof.evidence is not None and
                     proof.evidence.passage == candidate.passage.passage_id and
                     proof.reason == ('admitted_trace_only' if index == 0 else 'supporting_provenance'), 'invalid_proof_shape')
            identity = (proof.evidence, proof.channel)
            _require(identity not in proofs and events[proof] == 1, 'duplicate_or_missing_accepted_event')
            proofs.add(identity)
            del events[proof]
    _require(not events, 'unmatched_accepted_proof_event')
    for proof in (event for event in a.events if event.reason in _COLLECTED):
        if arm == 'G':
            path = proof.path
            _require(proof.channel == 'graph' and 1 <= len(path) <= min(2, b.depth)
                     and type(proof.cost) in (int, float) and isfinite(proof.cost) and proof.cost >= 0
                     and (proof.seed, request.graph.documents.get(proof.seed)) in seeds
                     and path[0].source == proof.seed and path[-1].evidence == proof.evidence
                     and path[-1].row_id == proof.identity
                     and all(first.target == second.source for first, second in zip(path, path[1:])), 'invalid_graph_path')
            for i, edge in enumerate(path):
                prefix = tuple(item.row_id for item in path[:i])
                inspected_prefixes.add((proof.seed, prefix, edge.row_id))
                expanded_parents.add((proof.seed, prefix))
                # Only intermediate edges imply admission to the exploration queue.
                if i < len(path)-1:
                    successors.setdefault((proof.seed, prefix), set()).add(edge.target)
        else:
            _require(proof.channel in ('vector', 'entity', 'triplet') and not proof.path
                     and proof.seed is None and proof.cost is None, 'graph_proof_in_w')
    _require(len(inspected_prefixes) <= a.examined and len(expanded_parents) <= a.visited
             and all(len(nodes) <= 12 for nodes in successors.values()), 'path_work_exceeds_trace')
