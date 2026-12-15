from dataclasses import replace

import pytest

import rag_engine.integration_execution as execution
from rag_engine.information_gap import DirectContext, EntityMatch, EntityTarget, Targets
from rag_engine.integration_execution import ExecutionOrchestrator
from rag_engine.integration_provenance import TrustedGraph
from rag_engine.network_exploration import DirectCandidate, Evidence, build_index, explore, prepare_request
from rag_engine.protected_integration import Assessment, Block, Policy, plan
from test_protected_integration import render, setup


def targets(question):
    return Targets((EntityTarget('acme', (5, 9), True),))


def runner(fixture, *, enabled=True, clock=lambda: 0, policy=Policy(.6, .3, .1, 600), services=None, provider=None):
    return ExecutionOrchestrator(authorities=fixture[4], services=services or fixture[5],
                                 policy=policy, enabled=enabled, clock=clock, w_provider=provider)


def prepare(orchestrator, fixture, **overrides):
    req, baseline, *_ = fixture
    inputs = dict(arm='G', document_scope=req.scope, budget=req.budget, deadline=1.,
                  entity_matches=(EntityMatch('acme', 'seed', 'doc', 'resolved'),),
                  extractor=targets, entities_complete=True, relations_complete=True)
    return orchestrator.prepare(req.question, req.et25, baseline, **(inputs | overrides))


def graph_acquisition(orchestrator, handle, compatibility=lambda q, edge: 1):
    return orchestrator.acquire(handle, compatibility=compatibility, type_weight=lambda kind: 1)


def direct_rows(authorities):
    index = authorities.w_index
    for row in index.rows.values():
        yield DirectCandidate(row.channel, Evidence(row.passage, row.start, row.end, row.source),
                              index.index_version, dict(index.channel_versions)[row.channel])


def test_d01_decision_is_derived_from_actual_rendered_blocks():
    fixture = setup(size=3, fitted=(1, 2), entrants=(10,))
    request, partial, _, _, authorities, services = fixture
    matches = (EntityMatch('acme', 'seed', 'doc', 'resolved', 'p0'),)
    old_request = prepare_request(request.question, request.et25, request.graph, document_scope=request.scope,
                                  context=DirectContext(('p1', 'p2'), True, True), budget=request.budget,
                                  entity_matches=matches, extractor=targets)
    assert old_request.decision.exploration_eligible
    old_acquisition = explore(old_request, compatibility=lambda q, e: 1, type_weight=lambda k: 1, clock=lambda: 0)
    rendered = render(request.question, tuple((Block(pid, f'D{i}'), authorities.content.passages[pid])
                                              for i, pid in enumerate(partial.ranked)))
    full = replace(partial, rendered=rendered, tokens=len(rendered.prompt.split()))
    services = replace(services, assess=lambda q, p: Assessment(
        frozenset({'acme'}) if p.passage.passage_id in ('p0', 'p10') else frozenset(), ((0, 3),), True))
    policy = Policy(.6, .3, .1, 600)
    old = plan(old_request, full, old_acquisition, arm='G', authorities=authorities, services=services,
               policy=policy, deadline=1, enabled=True, clock=lambda: 0)
    assert old.status == 'integrated'
    full_fixture = (request, full, *fixture[2:])
    orchestrator = runner(full_fixture, services=services)
    handle = prepare(orchestrator, full_fixture, entity_matches=matches)
    assert not handle.request.decision.exploration_eligible
    receipt = graph_acquisition(orchestrator, handle, lambda *_: pytest.fail('unexpected acquisition'))
    result = orchestrator.integrate(handle, receipt)
    assert result.plan.status == 'forbidden_by_decision' and result.plan.output is full


@pytest.mark.parametrize('change,reason', [
    ('visited', 'graph_state_budget_or_counts'), ('peak_queue', 'graph_state_budget_or_counts'),
    ('proofs_collected', 'proof_budget_or_counts'), ('examined', 'proof_budget_or_counts'),
    ('supporting_proofs', 'receipt_count_mismatch'), ('evaluations_completed', 'passage_or_evaluation_budget'),
    ('distinct_passages', 'passage_or_evaluation_budget'),
])
def test_d02_malformed_traces_roll_back_before_scoring(monkeypatch, change, reason):
    fixture = setup(size=3, entrants=(10,))
    valid = fixture[2]
    candidate = valid.candidates[0]
    edits = dict(visited=201, peak_queue=201, proofs_collected=601, examined=0, evaluations_completed=0,
                 distinct_passages=41, supporting_proofs=(candidate.supporting_proofs[0],)*601)
    corrupt = (replace(valid, candidates=(replace(candidate, supporting_proofs=edits[change]),))
               if change == 'supporting_proofs' else replace(valid, **{change: edits[change]}))
    if change == 'examined':
        assert corrupt.candidates[0].path
    monkeypatch.setattr(execution, 'explore', lambda *args, **kwargs: corrupt)
    services = replace(fixture[5], score=lambda *_: pytest.fail('unexpected scoring'))
    orchestrator = runner(fixture, services=services)
    handle = prepare(orchestrator, fixture)
    result = orchestrator.integrate(handle, graph_acquisition(orchestrator, handle))
    assert result.plan.status == 'acquisition_validation_fallback'
    assert result.reason == reason and result.plan.output is fixture[1]


@pytest.mark.parametrize('change', ['question', 'context', 'scope', 'decision', 'arm', 'budget', 'deadline', 'numeric'])
def test_rejects_substituted_preparation(change):
    fixture = setup(size=3, entrants=(10,))
    orchestrator = runner(fixture)
    handle = prepare(orchestrator, fixture)
    req = handle.request
    replacements = {
        'question': dict(request=replace(req, question='Other question')), 'context': dict(direct=replace(handle.direct, tokens=0)),
        'scope': dict(request=replace(req, scope=frozenset())), 'decision': dict(request=replace(req, decision=None)),
        'arm': dict(arm='W'), 'budget': dict(request=replace(req, budget=replace(req.budget, nodes=1))),
        'deadline': dict(deadline=2.), 'numeric': dict(request=replace(req, et25=replace(req.et25,
                                                                                     vector_distribution=req.et25.vector_distribution * .5))),
    }
    forged = replace(handle, **replacements[change])
    with pytest.raises(ValueError, match='not issued'):
        graph_acquisition(orchestrator, forged)
    receipt = graph_acquisition(orchestrator, handle)
    assert orchestrator.integrate(forged, receipt).plan.output is fixture[1]


def test_hash_or_real_receipt_from_a_different_execution_cannot_authorize_integration():
    fixture = setup(size=3, entrants=(10,))
    first, second = runner(fixture), runner(fixture)
    left, right = (prepare(o, fixture) for o in (first, second))
    own, foreign = graph_acquisition(first, left), graph_acquisition(second, right)
    assert left.identity == right.identity and own.trace_sha256 == foreign.trace_sha256
    for unwanted in (foreign, replace(own)):
        result = first.integrate(left, unwanted)
        assert result.plan.status == 'execution_binding_fallback' and result.plan.output is fixture[1]
    assert first.integrate(left, own).plan.status == 'integrated'
    assert first.integrate(left, own).plan.output is fixture[1]


def test_rejects_a_snapshot_rendered_for_a_different_question():
    fixture = setup(size=3, entrants=(10,))
    baseline = fixture[1]
    altered = replace(baseline.rendered, prompt=baseline.rendered.prompt.replace('Need Acme', 'Fake Acme'))
    with pytest.raises(ValueError, match='exact question'):
        prepare(runner(fixture), (fixture[0], replace(baseline, rendered=altered), *fixture[2:]))


def test_w_g_share_scoring_and_keep_both_prefixes():
    fixture = setup(fitted=tuple(range(1, 10)))
    results = []
    for arm in ('G', 'W'):
        def provider(handle):
            assert handle.arm == 'W' and handle.request.question == fixture[0].question
            return direct_rows(fixture[4])

        orchestrator = runner(fixture, provider=provider)
        handle = prepare(orchestrator, fixture, arm=arm)
        receipt = (graph_acquisition(orchestrator, handle) if arm == 'G' else
                   orchestrator.acquire(handle))
        assert receipt.failure is None and receipt.acquisition.evaluated == 2
        assert all(candidate.relevance is None for candidate in receipt.acquisition.candidates)
        result = orchestrator.integrate(handle, receipt)
        assert result.plan.status == 'integrated'
        assert result.plan.output.ranked[:5] == fixture[1].ranked[:5]
        assert result.plan.output.rendered.placements[:5] == fixture[1].rendered.placements[:5]
        assert result.scoring.started == result.scoring.completed == len(result.scoring.distinct_passages) == 12
        results.append(result)
    assert results[0] == results[1]


def test_w_bounds_provider_work_and_rejects_graph_counters(monkeypatch):
    fixture = setup(size=3)

    def provider(handle):
        yield next(direct_rows(fixture[4]))
        pytest.fail('provider pulled beyond W policy')

    orchestrator = runner(fixture, policy=Policy(.6, .3, .1, 1), provider=provider)
    handle = prepare(orchestrator, fixture, arm='W')
    receipt = orchestrator.acquire(handle)
    assert receipt.failure is None and receipt.acquisition.examined == 1
    assert receipt.acquisition.status == 'budget_censored'
    monkeypatch.setattr(execution, 'acquire_wider_direct', lambda *a, **kw: replace(fixture[3], visited=1))
    orchestrator = runner(fixture)
    handle = prepare(orchestrator, fixture, arm='W')
    outcome = orchestrator.integrate(handle, orchestrator.acquire(handle))
    assert outcome.reason == 'graph_counters_in_w' and outcome.plan.output is fixture[1]


def test_r2_counts_one_primary_plus_one_support_as_two_receipts_and_one_passage():
    fixture = setup(size=3, entrants=(10,))
    graph = fixture[0].graph
    first = graph.adjacency['seed'][0]
    second = replace(first, row_id='second', evidence=Evidence('p10', 4, 7, 'second-source'))
    graph = build_index(graph.catalog, graph.receipt, graph.documents, (first, second))
    authorities = replace(fixture[4], graph=TrustedGraph(graph, expected_receipt=graph.receipt))
    fixture = (*fixture[:4], authorities, fixture[5])
    orchestrator = runner(fixture)
    handle = prepare(orchestrator, fixture)
    receipt = graph_acquisition(orchestrator, handle)
    assert receipt.failure is None
    a = receipt.acquisition
    assert a.proofs_collected == 2 and a.proofs_rejected == 0 and a.distinct_passages == 1
    assert [p.reason for p in a.candidates[0].supporting_proofs] == ['admitted_trace_only', 'supporting_provenance']
    assert orchestrator.integrate(handle, receipt).scoring.started == 4


@pytest.mark.parametrize('damage', ['depth', 'seed', 'duplicate'])
def test_rejects_invalid_paths_with_plausible_headline_counts(monkeypatch, damage):
    fixture = setup(size=3, entrants=(10,))
    a = fixture[2]
    c = a.candidates[0]
    p = c.supporting_proofs[0]
    if damage == 'duplicate':
        repeated = replace(p, reason='supporting_provenance')
        a = replace(a, examined=2, admissible=2, proofs_collected=2, events=(p, repeated),
                    candidates=(replace(c, supporting_proofs=(p, repeated)),))
    else:
        edits = {'path': p.path * 3} if damage == 'depth' else {'seed': 'unbound'}
        p = replace(p, **edits)
        a = replace(a, events=(p,), candidates=(replace(c, supporting_proofs=(p,), **edits),))
    monkeypatch.setattr(execution, 'explore', lambda *args, **kwargs: a)
    orchestrator = runner(fixture)
    handle = prepare(orchestrator, fixture)
    result = orchestrator.integrate(handle, graph_acquisition(orchestrator, handle))
    assert result.reason == ('duplicate_or_missing_accepted_event' if damage == 'duplicate' else 'invalid_graph_path')
    assert result.plan.output is fixture[1]


@pytest.mark.parametrize('stage', ['G', 'W', 'score', 'absolute_wait'])
def test_late_callbacks_and_wait_cannot_publish(stage):
    fixture = setup(size=3, entrants=(10,))
    now = [0.]

    def late(*args):
        now[0] = 1.
        return .9

    def provider(handle):
        late()
        yield from direct_rows(fixture[4])

    services = replace(fixture[5], score=late if stage == 'score' else lambda *_: pytest.fail('unexpected scoring'))
    orchestrator = runner(fixture, services=services, clock=lambda: now[0], provider=provider)
    handle = prepare(orchestrator, fixture, arm='W' if stage == 'W' else 'G',
                     budget=replace(fixture[0].budget, remaining_ms=1000))
    if stage == 'W':
        receipt = orchestrator.acquire(handle)
    else:
        if stage == 'absolute_wait':
            now[0] = .95
        receipt = graph_acquisition(orchestrator, handle, late if stage == 'G' else lambda *_: 1)
        if stage == 'absolute_wait':
            now[0] = 1.
    got = orchestrator.integrate(handle, receipt)
    assert got.plan.status == 'deadline_fallback' and got.plan.output is fixture[1]
    assert got.scoring.started == got.scoring.completed == got.scoring.late_completed == (stage == 'score')


def test_elapsed_time_does_not_restart_short_acquisition_budget():
    fixture = setup(size=3, entrants=(10,))
    now = [0.]
    orchestrator = runner(fixture, clock=lambda: now[0])
    handle = prepare(orchestrator, fixture)
    now[0] = .11  # Separate from the outer one-second deadline.
    receipt = graph_acquisition(orchestrator, handle, lambda *_: pytest.fail('reset acquisition deadline'))
    assert receipt.acquisition.status == 'deadline_exceeded'
    assert orchestrator.integrate(handle, receipt).plan.output is fixture[1]


def test_opt_in_default_skips_callbacks():
    fixture = setup(size=3, entrants=(10,))
    orchestrator = ExecutionOrchestrator(authorities=fixture[4], services=fixture[5], policy=Policy(.6,.3,.1,600))
    handle = prepare(orchestrator, fixture, extractor=lambda *_: pytest.fail('unexpected extractor'))
    receipt = graph_acquisition(orchestrator, handle, lambda *_: pytest.fail('unexpected acquisition'))
    got = orchestrator.integrate(handle, receipt)
    assert got.plan.status == 'disabled' and got.plan.output is fixture[1]
