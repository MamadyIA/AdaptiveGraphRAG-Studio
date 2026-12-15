from math import log, log1p
from hashlib import sha256
import json
from random import Random

import pytest
import rag_engine.network_exploration as network

from rag_engine.et25 import Passage, PassageCatalog, QuerySignals, VectorHit, retrieve
from rag_engine.information_gap import DirectContext, EntityMatch, EntityTarget, ExplorationBudget, RelationTarget, Status, Targets, extract_targets
from rag_engine.network_exploration import (DirectCandidate, Evidence, Incidence, acquire_wider_direct, build_index,
                                            explore, prepare_request)
from rag_engine.w_provenance import WIndexBinding, WSourceIndex


def w_fixture(rows, corpus='corpus'):
    versions = {'entity': 'e1', 'triplet': 't1', 'vector': 'v1'}
    contents = json.dumps({'corpus_version': corpus, 'index_version': 'i1', 'channel_versions': versions,
                           'rows': [dict(source=r.evidence.source, channel=r.channel, passage=r.evidence.passage,
                                         document='outside' if r.evidence.passage == 'p70' else 'doc',
                                         start=r.evidence.start, end=r.evidence.end) for r in rows]}).encode()
    digest = sha256(contents).hexdigest()
    return {'source_index': WSourceIndex(contents, trusted_sha256=digest),
            'binding': WIndexBinding(digest, 'i1', tuple(sorted(versions.items())))}


def direct(channel, passage, row, start=0, end=4):
    return DirectCandidate(channel, Evidence(passage, start, end, row), 'i1', channel[0]+'1')


def edge(row, source, target, p=1, **values):
    return Incidence(row, source, target, values.pop('kind', 'mention'),
                     values.pop('evidence', Evidence(f'p{p}', 0, 4, row)), **values)


def request(edges, *, seeds=('s',), docs=None, budget=None, question='Acme', extractor=None, fitted=True):
    passages = tuple(Passage(f'p{i}', i, 'outside' if i == 70 else 'doc', 10*i, 10*i+8, 2) for i in range(71))
    catalog = PassageCatalog('fiction', 'corpus', 'graph', 100, passages)
    direct = retrieve(catalog, QuerySignals((VectorHit(0, 1, 0),), (), (), 'v', 'm', 'r'))
    vertices = {node: 'doc' for e in edges for node in (e.source, e.target)} | {s: 'doc' for s in seeds} | (docs or {})
    graph = build_index(catalog, 'verified-synthetic', vertices, edges)
    if extractor is None:
        extractor = lambda _: Targets(tuple(EntityTarget(f'e{i}', (0, len(question)), True) for i in range(len(seeds))))
    targets = extractor(question)
    rows = tuple(EntityMatch(t.key, s, 'doc', 'verified-match') for t, s in zip(targets.entities, seeds))
    return prepare_request(question, direct, graph, document_scope={'doc'}, extractor=extractor,
                           entity_matches=rows, context=DirectContext(('p0',), True, True) if fitted else None,
                           budget=budget if budget is not None else ExplorationBudget(2, 200, 600, 40, 100))


def run(req, **kwargs):
    return explore(req, compatibility=kwargs.pop('compatibility', lambda q, e: 1),
                   type_weight=kwargs.pop('type_weight', lambda kind: 1), clock=kwargs.pop('clock', lambda: 0), **kwargs)


def test_two_hops_depth_and_disconnected_component():
    req = request([edge('a', 's', 'a', 1), edge('b', 'a', 'b', 2), edge('c', 'b', 'c', 3), edge('z', 'x', 'y', 4)])
    before = req.et25.ranking, req.et25.fused_distribution.tobytes()
    got = run(req)
    assert got.status == 'budget_censored' and got.limits_hit == ('depth_cap',)
    assert got.visited == 3 and got.examined == 2
    assert [c.passage.passage_id for c in got.candidates] == ['p1', 'p2']
    assert [e.row_id for e in got.candidates[-1].path] == ['a', 'b']
    assert all(c.relevance is None and c.corpus_version == 'corpus' for c in got.candidates)
    assert (req.et25.ranking, req.et25.fused_distribution.tobytes()) == before


def test_cycles_remain_finite_and_direct_passage_is_free():
    got = run(request([edge('a', 's', 'a', 0), edge('b', 'a', 's', 0)]))
    assert got.visited == 3 and got.examined == 2 and got.evaluated == 0
    assert all(event.reason == 'already_direct' for event in got.events)


def test_multiple_seeds_paths_weights_and_stable_trace():
    edges = [edge('slow', 's', 'z', 1), edge('fast', 't', 'z', 1), edge('more', 'z', 'y', 2)]
    def weight(q, e):
        return .2 if e.row_id == 'slow' else 1
    expected = run(request(edges, seeds=('s','t')), compatibility=weight, scorer=lambda q, p: 7.0)
    assert [c.seed for c in expected.candidates] == ['t','t']
    assert expected.candidates[0].cost == pytest.approx(log1p(log1p(3)))
    assert expected.candidates[0].relevance == 7.0
    rng = Random(5)
    for _ in range(5):
        rng.shuffle(edges)
        assert run(request(edges, seeds=('s','t')), compatibility=weight, scorer=lambda q, p: 7.0) == expected


@pytest.mark.parametrize('budget,expected', [
    (ExplorationBudget(2, 200, 5, 40, 100), 'arc_budget'), (ExplorationBudget(2, 3, 600, 40, 100), 'queue_cap'),
    (ExplorationBudget(2, 200, 600, 2, 100), 'candidate_budget'),
    (ExplorationBudget(2, 200, 600, 40, 100), 'successor_cap'),
])
def test_hub_caps_and_counts_rejected_incidences(budget, expected):
    edges = [edge(f'e{i}', 's', f'n{i:02}', i, evidence=None) if i == 1 else edge(f'e{i}', 's', f'n{i:02}', i)
             for i in range(1, 30)]
    got = run(request(edges, budget=budget))
    assert expected in got.limits_hit and got.status == 'budget_censored'
    assert got.examined == min(29, budget.arcs) and got.peak_queue <= budget.nodes and got.visited <= budget.nodes
    assert got.evaluated == min(got.examined-1, 40, budget.candidates)
    assert any(e.reason == 'invalid_provenance' for e in got.events)


def test_hard_seed_limit_and_gate_blocks_without_access():
    seeds = tuple('abcdef')
    edges = [edge(f'e{i}', s, f'n{i}', i) for i, s in enumerate(seeds, 1)]
    assert run(request(edges, seeds=seeds)).limits_hit == ('seed_cap',)
    denied = request(edges, seeds=seeds, budget=ExplorationBudget(2, 200, 0, 40, 100))
    assert denied.decision.status is Status.BUDGET and denied.decision.structurally_exploitable_seeds
    def forbidden():
        pytest.fail('denied decision touched the clock or inputs')
    assert run(denied, clock=forbidden).examined == 0
    assert acquire_wider_direct(denied, None, clock=forbidden).status == 'forbidden_by_decision'


def test_absolute_arc_and_candidate_limits_override_larger_remaining_budgets():
    oversized = ExplorationBudget(5, 1000, 1000, 100, 100)
    hub = [edge(f'e{i}', 's', f'n{i:03d}', 1) for i in range(605)]
    got = run(request(hub, budget=oversized))
    assert got.examined == 600 and 'arc_budget' in got.limits_hit
    tree = [edge(f'a{i}', 's', f'branch{i}', i+1) for i in range(12)]
    tree += [edge(f'b{i}-{j}', f'branch{i}', f'leaf{i}-{j}', 13+4*i+j) for i in range(12) for j in range(4)]
    got = run(request(tree, budget=oversized))
    assert got.evaluated == 40 and 'candidate_budget' in got.limits_hit
    assert max(len(c.path) for c in got.candidates) == 2


def test_deadline_checked_before_incidences():
    req = request([edge('a', 's', 'a')])
    clock = iter([0, 0, .2])
    got = run(req, clock=lambda: next(clock))
    assert got.status == 'deadline_exceeded' and got.examined == 0


def test_late_common_scorer_candidate_is_not_admitted():
    req = request([edge('a', 's', 'a')])
    time = [0.0]
    def scorer(question, passage):
        time[0] = .2
        return 1.0
    got = run(req, clock=lambda: time[0], scorer=scorer)
    assert got.status == 'deadline_exceeded' and got.evaluated == 1 and not got.candidates
    assert got.events[-1].reason == 'deadline_during_candidate_evaluation'


def test_excludes_cross_scope_and_invalid_provenance():
    req = request([edge('a', 's', 'a', 70), edge('b', 's', 'b', evidence=None), edge('c','s','c',2)], docs={'a':'outside'})
    got = run(req)
    assert got.examined == 3 and got.status == 'provenance_error' and got.evaluated == 1
    assert all(c.passage.document == 'doc' for c in got.candidates)


@pytest.mark.parametrize(('direction','polarity','predicate','subject_seed','accepted'), [
    ('forward',True,'found',False,True), ('unknown',True,'found',False,False),
    ('reverse',True,'found',False,False), ('forward',False,'found',False,False),
    ('forward',True,'different',False,False), ('forward',True,'found',True,False),
])
def test_question_relation_constraints(direction, polarity, predicate, subject_seed, accepted):
    # The known object is always Acme. Start the search at that node, then represent a
    # test incidence crossing a mention to the source of the candidate relation.
    req = request([edge('a','s','x'), edge('b','x','s' if not subject_seed else 'y',2,kind='relation',
                                          predicate=predicate,direction=direction,polarity=polarity)],
                  question='Who founded "Acme"?', extractor=extract_targets)
    # The gate requires a relation incidence at the seed; add a row which can never match.
    extra = edge('z','s','z',3,kind='relation',predicate='different',direction='forward',polarity=True)
    req = request([e for rows in req.graph.adjacency.values() for e in rows]+[extra],
                  question=req.question, extractor=extract_targets)
    got = run(req)
    assert ('p2' in {c.passage.passage_id for c in got.candidates}) is accepted


def test_direct_provider_uses_shared_candidate_checks_and_does_not_invent_inputs():
    req = request([edge('a','s','a')])
    assert acquire_wider_direct(req, None).status == 'additional_direct_inputs_unavailable'
    rows = (direct('vector','p0','v0'), direct('triplet','p1','t1'), direct('entity','p1','e1',1), direct('vector','p70','v70'))
    got = acquire_wider_direct(req, rows, scorer=lambda q,p: .75, clock=lambda: 0, **w_fixture(rows))
    assert [c.passage.passage_id for c in got.candidates] == ['p1']
    assert got.candidates[0].relevance == .75 and got.candidates[0].cost is None
    assert sorted(event.reason for event in got.events) == ['admitted_trace_only','already_direct','outside_scope','supporting_provenance']


@pytest.mark.parametrize('salt', range(6))
def test_exhaustive_independent_oracle_on_acyclic_small_graph(salt):
    edges = [edge('a','s','a',1),edge('b','s','b',2),edge('c','t','c',2),edge('d','a','d',3),edge('e','b','e',4),edge('f','c','f',3)]
    rng = Random(salt)
    weights = {item.row_id: rng.uniform(.2, 1) for item in edges}
    req = request(edges, seeds=('s','t'))
    independent = {}
    # Enumerate the one- and two-edge sequences directly, without queue, adapter or gate helpers.
    for first in edges:
        if first.source not in ('s','t'):
            continue
        for path in [(first,), *((first, second) for second in edges if second.source == first.target)]:
            cost = 0
            for arc in path:
                neighbors = {a.source for a in edges if a.target == arc.target} | {a.target for a in edges if a.source == arc.target}
                cost += -log(weights[arc.row_id] / (1 + log(1 + len(neighbors))))
            p = path[-1].evidence.passage
            independent[p] = min(cost, independent.get(p, float('inf')))
    got = run(req, compatibility=lambda q,e: weights[e.row_id])
    assert got.status == 'complete' and not got.limits_hit
    assert {c.passage.passage_id:c.cost for c in got.candidates} == pytest.approx(independent)


@pytest.mark.parametrize(('question', 'seed', 'expected_direction'), [
    ('Who founded "Acme"?', 'acme', 'reverse'), ('What did "Founder" found?', 'founder', 'forward'),
])
@pytest.mark.parametrize('fault', [None, 'predicate', 'polarity', 'qualifier', 'provenance', 'roles'])
def test_d01_original_semantic_roles_from_either_endpoint(question, seed, expected_direction, fault):
    from dataclasses import replace

    forward = edge('original', 'founder', 'acme', kind='relation', direction='forward', predicate='found', polarity=True)
    reverse = replace(forward, row_id='structural-return', source='acme', target='founder', direction='reverse')
    edits = {None: {}, 'predicate': {'predicate': 'bought'}, 'polarity': {'polarity': False},
             'qualifier': {'qualifiers': ('reported',)}, 'provenance': {'evidence': None}}
    if fault == 'roles':
        rows = (replace(forward, direction='reverse'), replace(reverse, direction='forward'))
    else:
        rows = tuple(replace(row, **edits[fault]) for row in (forward, reverse))
    got = run(request(rows, seeds=(seed,), question=question, extractor=extract_targets))
    if fault is None:
        assert got.candidates[0].path[0].direction == expected_direction
        assert got.candidates[0].path[0].semantic_endpoints == ('founder', 'acme')
        assert got.candidates[0].evidence.source == forward.evidence.source
    else:
        assert not got.candidates


@pytest.mark.parametrize('nodes', [1, 2, 3, 4])
def test_d02_initial_queue_respects_state_budget(nodes):
    keys = ('d', 'b', 'a', 'c')
    rows = [edge(k, k, 'target', i) for i,k in enumerate(keys, 1)]
    got = run(request(rows, seeds=keys, budget=ExplorationBudget(2, nodes, 600, 40, 100)))
    assert got.peak_queue <= nodes and got.visited == nodes and got.examined == nodes
    assert ('seed_state_budget' in got.limits_hit) == (nodes < 4)


@pytest.mark.parametrize('stage', ['compatibility', 'type_weight'])
def test_d03_late_weight_callback_rejection_keeps_deadline_status(stage):
    current = [0.0]
    calls = []

    def compatibility(question, incidence):
        calls.append('compatibility')
        if stage == 'compatibility':
            current[0] = .2
            return 0
        return 1

    def type_weight(kind):
        calls.append('type_weight')
        current[0] = .2
        return 0

    got = run(request([edge('last', 's', 'a')]), compatibility=compatibility, type_weight=type_weight, clock=lambda: current[0])
    assert got.status == 'deadline_exceeded' and got.examined == 1 and not got.candidates
    assert got.events[-1].reason == f'deadline_after_{stage}'
    assert calls == (['compatibility'] if stage == 'compatibility' else ['compatibility', 'type_weight'])


@pytest.mark.parametrize('returns_row', [True, False])
def test_d03_late_w_provider_never_invokes_scorer(returns_row):
    current = [0.0]
    row = direct('vector','p1','late')

    def provider():
        current[0] = .2
        if returns_row:
            yield row

    def score(*args):
        pytest.fail('score started after deadline')

    got = acquire_wider_direct(request([edge('a','s','a')]), provider(), scorer=score, clock=lambda: current[0], **w_fixture((row,)))
    assert got.status == 'deadline_exceeded' and got.evaluated == 0 and not got.candidates
    assert got.examined == int(returns_row)
    assert got.events[-1].reason == ('deadline_after_provider_row' if returns_row else 'deadline_after_provider_exhausted')


def test_concurrent_evidence_state_dominance_remains_explicit():
    got = run(request([edge('first','s','t',1), edge('second','s','t',2)]))
    assert [c.passage.passage_id for c in got.candidates] == ['p1','p2']
    assert got.visited == 2 and got.states_dominated == 1
    assert any((e.identity, e.reason) == ('second','dominated_state') for e in got.events)


@pytest.mark.parametrize('nodes', range(1, 9))
def test_exhaustive_oriented_star_oracle_with_low_state_budgets(nodes):
    question = 'found'
    seed_ids = ('d', 'b', 'a', 'c')
    declarations = tuple((seed, f'x{i}', i+1, i % 2 == 0) for i, seed in enumerate(seed_ids))
    entities = tuple(EntityTarget(f'e{i}', (0, 5), True) for i in range(4))
    relations = tuple(RelationTarget(f'r{i}', (0, 5), 'found', f'e{i}' if is_subject else None,
                                     None if is_subject else f'e{i}', True, True)
                      for i, (_, _, _, is_subject) in enumerate(declarations))
    rows = [edge(f'row{i}', seed, other, passage, kind='relation', predicate='found', polarity=True,
                 direction='forward' if is_subject else 'reverse')
            for i, (seed, other, passage, is_subject) in enumerate(declarations)]
    weights = {f'row{i}': (.5, .8, .6, 1)[i] for i in range(4)}
    req = request(rows, seeds=seed_ids, question=question, extractor=lambda _: Targets(entities, relations),
                  budget=ExplorationBudget(2, nodes, 600, 40, 100))
    # In an oriented star all zero-cost seeds settle first. Enumerate each
    # declared original relation and retain one-edge paths from the chosen starts.
    chosen = set(sorted(seed_ids)[:nodes])
    expected = []
    for i, (seed, other, passage, is_subject) in enumerate(declarations):
        original_subject, original_object = (seed, other) if is_subject else (other, seed)
        if (original_subject if is_subject else original_object) not in chosen:
            continue
        cost = -log(weights[f'row{i}'] / (1 + log(2)))
        expected.append((cost, seed, f'p{passage}', (original_subject, original_object)))
    # The receipt comes from the examined incidence; settling its child is unnecessary.
    expected = sorted(expected)
    got = run(req, compatibility=lambda q,e: weights[e.row_id])
    assert got.peak_queue <= nodes and got.visited <= nodes
    assert [(c.seed,c.passage.passage_id,c.path[-1].semantic_endpoints) for c in got.candidates] == [
        (seed,p,roles) for _,seed,p,roles in expected]
    assert [c.cost for c in got.candidates] == pytest.approx([cost for cost, *_ in expected])


def test_shared_anchor_one_score_multiple_source_receipts_and_cheapest_path():
    rows = [edge('a','s','t',1), edge('b','s','t',1), edge('c','z','t',1, evidence=Evidence('p1',0,4,'a'))]
    result = run(request(rows, seeds=('z','s')), compatibility=lambda q,e: .25 if e.row_id=='a' else 1)
    p, = result.candidates
    assert result.evaluated == result.evaluations_completed == 1
    assert result.distinct_passages == 1 and result.proofs_collected == 3 and result.proofs_rejected == 1
    assert result.visited == 3
    assert [(r.evidence.source, r.seed, r.path[-1].row_id) for r in p.supporting_proofs] == [('b','s','b'),('a','z','c')]
    assert p.cost == p.supporting_proofs[0].cost
    assert result == run(request(list(reversed(rows)), seeds=('s','z')), compatibility=lambda q,e: .25 if e.row_id=='a' else 1)


def test_register_saturation_counts_only_examined_incidents():
    rows = [edge(f'r{i:03}','s','t',1) for i in range(605)]
    got = run(request(rows, budget=ExplorationBudget(2,1000,1000,1000,100)))
    assert got.examined == got.admissible == got.proofs_collected == 600
    assert got.states_dominated == 599 and got.states_admitted == got.visited == 2
    assert len(got.candidates[0].supporting_proofs) == 600
    assert got.evaluated == 1 and got.proofs_rejected == 0 and 'arc_budget' in got.limits_hit
    assert all(p.identity < 'r600' for p in got.candidates[0].supporting_proofs)


def test_exact_distinct_candidate_limit_with_dominated_states():
    rows = [edge(f'e{i:02}','s','t',i) for i in range(1,50)]
    got = run(request(rows))
    assert got.proofs_collected == got.distinct_passages == 49 and got.states_dominated == 48
    assert got.evaluated == got.evaluations_completed == 40 and got.proofs_rejected == 9
    assert [c.passage.passage_id for c in got.candidates] == [f'p{i}' for i in range(1,41)]


def test_admissibility_controls_precede_registry():
    rows = [edge('good','s','a',1),edge('rejected','s','b',2),edge('broken','s','c',evidence=None),
            edge('scope','s','d',70)]
    got = run(request(rows, docs={'d':'outside'}), compatibility=lambda q,e: int(e.row_id != 'rejected'))
    assert got.examined == 4 and got.admissible == got.proofs_collected == 1 and got.proofs_rejected == 0
    assert [c.passage.passage_id for c in got.candidates] == ['p1']


@pytest.mark.parametrize('phase',['provenance','prioritization','deduplication'])
def test_r2_shared_deadline_before_evaluation(monkeypatch, phase):
    current = [0.0]
    req = request([edge('a','s','a')])
    if phase == 'deduplication':
        original = network._proof_priority
        checks = iter((0.0, .2))  # After sort, then before the first deduplication row.
        after_sort = []
        def priority(proof):
            after_sort.append(True)
            return original(proof)
        monkeypatch.setattr(network, '_proof_priority', priority)
        def clock():
            if after_sort:
                current[0] = next(checks, .2)
            return current[0]
    else:
        name = '_provenance' if phase == 'provenance' else '_proof_priority'
        original = getattr(network, name)
        def expires(*args):
            current[0] = .2
            return original(*args)
        monkeypatch.setattr(network, name, expires)
        clock = lambda: current[0]
    out = run(req, clock=clock, scorer=lambda *a: pytest.fail('late scorer'))
    assert out.status == 'deadline_exceeded' and out.evaluated == 0 and not out.candidates
    assert out.events[-1].reason == {'provenance':'deadline_after_provenance_validation',
                                     'prioritization':'deadline_during_prioritization',
                                     'deduplication':'deadline_during_deduplication'}[phase]


@pytest.mark.parametrize('defect',['invented','wrong_passage','wrong_channel','wrong_span','wrong_version','outside_scope'])
def test_w_rejects_unauthenticated_or_unscoped_rows(defect):
    trusted = direct('vector','p1','authentic')
    bad = {'invented':direct('vector','p1','invented'), 'wrong_passage':direct('vector','p2','authentic'),
           'wrong_channel':direct('entity','p1','authentic'), 'wrong_span':direct('vector','p1','authentic',1),
           'wrong_version':DirectCandidate('vector',trusted.evidence,'i1','bad'),
           'outside_scope':direct('vector','p70','outside')}[defect]
    auth = w_fixture((trusted,bad) if defect == 'outside_scope' else (trusted,))
    got = acquire_wider_direct(request([edge('a','s','a')]), (bad,), clock=lambda:0, **auth)
    assert got.evaluated == 0 and got.examined == 1 and got.admissible == 0
    assert got.events[-1].reason == ('outside_scope' if defect == 'outside_scope' else 'invalid_provenance')


def test_w_pinned_index_versions_and_unavailable_sources():
    req = request([edge('a','s','a')])
    row = direct('vector','p1','authentic')
    assert acquire_wider_direct(req,(row,)).status == 'w_source_index_unavailable'
    assert acquire_wider_direct(req,(row,),**w_fixture((row,),corpus='other')).status == 'w_source_index_incompatible'
    auth = w_fixture((row,))
    good = auth['binding']
    auth['binding'] = WIndexBinding(good.sha256,'unapproved',good.channel_versions)
    assert acquire_wider_direct(req,(row,),**auth).status == 'w_source_index_incompatible'
    auth['binding'] = WIndexBinding(good.sha256,'i1',(('vector','v2'),))
    assert acquire_wider_direct(req,(row,),**auth).status == 'w_source_index_incompatible'
    with pytest.raises(ValueError, match='SHA-256'):
        WSourceIndex(b'{}', trusted_sha256=good.sha256)


@pytest.mark.parametrize('salt',range(8))
def test_independent_oracle_winning_expansion_and_all_examined_receipts(salt):
    rows = [edge('a','s','x',1),edge('b','s','x',2),edge('c','t','x',3),edge('d','x','y',4)]
    rng = Random(salt)
    weights = {r.row_id:rng.uniform(.2,1) for r in rows}
    # Exhaust the first-hop receipts, independently select the path prefix
    # for x, then extend only that prefix. All first-hop receipts survive.
    first = sorted((-log(weights[e.row_id]/(1+log(4))),e.source,e.row_id,e.evidence.passage) for e in rows[:3])
    best = first[0]
    expected = {p:(cost,seed,(eid,)) for cost,seed,eid,p in first}
    expected['p4'] = (best[0]-log(weights['d']/(1+log(2))),best[1],(best[2],'d'))
    actual = run(request(rows,seeds=('s','t')),compatibility=lambda q,e:weights[e.row_id])
    assert actual.status == 'complete' and actual.states_dominated == 2 and actual.visited == 4
    assert actual.proofs_collected == actual.evaluated == len(expected)
    for candidate in actual.candidates:
        cost,seed,path = expected[candidate.passage.passage_id]
        assert candidate.cost == pytest.approx(cost)
        assert (candidate.seed, tuple(e.row_id for e in candidate.path)) == (seed,path)
