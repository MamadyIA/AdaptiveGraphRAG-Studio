from dataclasses import asdict, replace
import json
from random import Random
from types import SimpleNamespace

import pytest

from rag_engine.et25 import Passage, PassageCatalog, QuerySignals, VectorHit, retrieve
from rag_engine.information_gap import (
    CandidateRelation, DirectContext, EntityMatch, EntityTarget, ExplorationBudget, GraphMetadata, SeedMetadata,
    Status, Targets, decide, extract_targets, named_entity_targets,
)


@pytest.fixture
def setup():
    catalog = PassageCatalog('fiction', 'corpus', 'graph', 6, tuple(
        Passage(f'p{i}', i, 'd1' if i < 5 else 'd2', 10 * i, 10 * i + 9, 4) for i in range(6)))
    signals = QuerySignals(tuple(VectorHit(i, 1, i) for i in range(6)), (), (), 'v', 'e', 't')
    result = retrieve(catalog, signals)
    graph = GraphMetadata('fiction', 'corpus', 'graph', True, 'snapshot-receipt', (
        SeedMetadata('n1', 'd1', 3, frozenset({'mention', 'relation'}), 'c1', 's1'),))
    return result, {'document_scope': frozenset({'d1', 'd2'}), 'context': DirectContext(('p0',), True, True),
                    'graph': graph, 'budget': ExplorationBudget(1, 10, 10, 3, 20)}


def entity_extractor(question):
    return Targets((EntityTarget('anchor', (0, len(question)), True),))


def test_no_reliable_question_target_even_with_et25_entities(setup):
    et25, kwargs = setup
    et25 = replace(et25, resolved_entities=(object(),))
    result = decide('Tell me about this.', et25, **kwargs)
    assert result.status is Status.INSUFFICIENT and not result.exploration_eligible
    assert result.targets == Targets() and result.indicators['entity_coverage'].value is None


@pytest.mark.parametrize(('passage', 'status', 'coverage'), [('p0', Status.NO_GAP, 1), ('p4', Status.ELIGIBLE, 0)])
def test_coverage_uses_fitted_context_and_not_et25_prefix(setup, passage, status, coverage):
    et25, kwargs = setup
    match = EntityMatch('anchor', 'n1', 'd1', 'mention-row', passage)
    result = decide('Acme', et25, **kwargs, entity_matches=(match,), extractor=entity_extractor)
    assert result.status is status and result.indicators['entity_coverage'].value == coverage
    assert result.exploration_eligible == (status is Status.ELIGIBLE)


def test_ambiguous_and_missing_context_are_null(setup):
    et25, kwargs = setup
    rows = (EntityMatch('anchor', 'n1', 'd1', 'm1', 'p0'), EntityMatch('anchor', 'n2', 'd1', 'm2', 'p0'))
    result = decide('Acme', et25, **kwargs, entity_matches=rows, extractor=entity_extractor)
    assert result.status is Status.INSUFFICIENT and result.coverage[0].reason == 'ambiguous_entity_resolution'
    result = decide('Acme', et25, **{**kwargs, 'context': None}, entity_matches=rows[:1], extractor=entity_extractor)
    assert result.status is Status.INSUFFICIENT
    assert result.indicators['entity_coverage'].reason == 'fitted_context_unavailable'


@pytest.mark.parametrize(('candidate', 'expected'), [
    (None, Status.ELIGIBLE),
    (CandidateRelation('found', 'other', 'n1', True, 'p0', 'rel'), Status.NO_GAP),
    (CandidateRelation('found', 'n1', 'other', True, 'p0', 'rel'), Status.ELIGIBLE),
    (CandidateRelation('found', 'other', 'n1', False, 'p0', 'rel'), Status.ELIGIBLE),
    (CandidateRelation('found', 'other', 'n1', True, 'p0', 'rel', None), Status.INSUFFICIENT),
    (CandidateRelation('found', 'other', 'n1', None, 'p0', 'rel'), Status.INSUFFICIENT),
])
def test_relation_gap_direction_polarity_and_missingness(setup, candidate, expected):
    et25, kwargs = setup
    question = 'Who founded "Acme"?'
    targets = extract_targets(question)
    assert targets.relations[0].subject is None and targets.relations[0].polarity is True
    match = EntityMatch(targets.entities[0].key, 'n1', 'd1', 'mention', 'p0')
    result = decide(question, et25, **kwargs, entity_matches=(match,), relations=() if candidate is None else (candidate,))
    assert result.status is expected
    if expected is Status.NO_GAP:
        assert result.coverage[-1].reason == 'compatible_candidate_not_entailment'
    assert extract_targets('Who did not found "Acme"?').relations[0].polarity is False


@pytest.mark.parametrize(('change', 'status'), [
    ('graph', Status.INCOMPATIBLE), ('budget', Status.BUDGET), ('metadata', Status.INSUFFICIENT),
    ('incidence', Status.NO_SEED), ('scope', Status.NO_SEED), ('inventory', Status.INSUFFICIENT),
])
def test_fail_closed_gates(setup, change, status):
    et25, kwargs = setup
    graph = kwargs['graph']
    if change == 'graph':
        kwargs['graph'] = replace(graph, corpus_version='different')
    elif change == 'budget':
        kwargs['budget'] = replace(kwargs['budget'], arcs=0)
    elif change == 'metadata':
        kwargs['graph'] = replace(graph, seeds=(replace(graph.seeds[0], degree=None),))
    elif change == 'incidence':
        kwargs['graph'] = replace(graph, seeds=(replace(graph.seeds[0], incidences=frozenset({'relation'})),))
    elif change == 'inventory':
        kwargs['context'] = DirectContext(('p0',))
    else:
        kwargs.update(document_scope=frozenset({'d2'}), context=DirectContext((), True, True))
    result = decide('Acme', et25, **kwargs, entity_matches=(EntityMatch('anchor', 'n1', 'd1', 'm'),), extractor=entity_extractor)
    assert result.status is status and not result.exploration_eligible


def test_score_and_structure_nulls_and_zero_margins(setup):
    et25, kwargs = setup
    result = decide('Acme', et25, **kwargs, extractor=entity_extractor)
    assert result.indicators['concentration'].value == pytest.approx(1 / 6)
    assert result.indicators['effective_passages'].value == pytest.approx(6)
    assert result.indicators['margin_1_2'].value == result.indicators['margin_5_6'].value == 0
    assert result.indicators['seed_degree'].value is None
    result = decide('Acme', replace(et25, ranking=()), **{**kwargs, 'context': DirectContext(())}, extractor=entity_extractor)
    assert result.indicators['concentration'].value is result.indicators['margin_1_2'].value is None


def test_et25_untouched_and_trace_stable_under_candidate_order(setup):
    et25, kwargs = setup
    original = et25.fused_distribution.tobytes(), et25.ranking
    matches = [EntityMatch('anchor', 'n1', 'd1', 'm2', 'p0'), EntityMatch('anchor', 'n1', 'd1', 'm1', 'p0')]
    expected = decide('Acme', et25, **kwargs, entity_matches=tuple(matches), extractor=entity_extractor)
    random = Random(3)
    for _ in range(5):
        random.shuffle(matches)
        assert decide('Acme', et25, **kwargs, entity_matches=tuple(matches), extractor=entity_extractor) == expected
    assert json.loads(json.dumps(asdict(expected)))['coverage'][0]['provenance'] == ['m1', 'm2']
    assert (et25.fused_distribution.tobytes(), et25.ranking) == original


def test_evaluation_fields_are_not_inputs_or_trace(setup):
    et25, kwargs = setup
    baseline = decide('Acme', et25, **kwargs, extractor=entity_extractor)
    assert decide('Acme', replace(et25, query_id='RESERVED_EVAL_IDENTIFIER'), **kwargs, extractor=entity_extractor) == baseline
    assert 'RESERVED_EVAL_IDENTIFIER' not in json.dumps(asdict(baseline))
    for key in ('reference_answer', 'gold_evidence', 'annotations', 'evaluation_id'):
        with pytest.raises(TypeError, match='unexpected keyword'):
            decide('Acme', et25, **kwargs, **{key: 'POISON'})


def test_injected_named_entity_parser_uses_question_spans():
    nlp = lambda text: SimpleNamespace(ents=(SimpleNamespace(start_char=0, end_char=4, label_='ORG'),))
    assert named_entity_targets('Acme?', nlp, {'ORG'}) == Targets((EntityTarget('e0', (0, 4), True),))


def test_distinct_evidence_anchors_and_document_redundancy(setup):
    et25, kwargs = setup
    kwargs['context'] = DirectContext(('p0', 'p1'), evidence_anchors=(('p0', 'a'), ('p1', 'a')))
    result = decide('Acme', et25, **kwargs, extractor=entity_extractor)
    assert result.indicators['evidence_anchor_diversity'].value == result.indicators['repeated_document_slots'].value == 1
    kwargs['context'] = DirectContext(('p0',), evidence_anchors=(('p1', 'a'),))
    with pytest.raises(ValueError, match='Evidence anchors'):
        decide('Acme', et25, **kwargs, extractor=entity_extractor)


@pytest.mark.parametrize(('reliable', 'matches', 'endpoint_state'), [
    (False, ('n1',), 'unreliable'), (True, ('n1', 'n2'), 'ambiguous'), (True, (), 'unresolved'),
])
def test_known_uncertain_relation_endpoint_is_never_a_wildcard(setup, reliable, matches, endpoint_state):
    et25, kwargs = setup
    question = 'Who founded "Acme"?'
    original = extract_targets(question)
    anchor = original.entities[0].key
    injected = replace(original, entities=(replace(original.entities[0], reliable=reliable),))
    candidates = (CandidateRelation('found', 'other', 'n1', True, 'p0', 'rel'),)
    result = decide(question, et25, **kwargs, extractor=lambda _: injected, relations=candidates,
                    entity_matches=tuple(EntityMatch(anchor, n, 'd1', f'm{i}', 'p0') for i, n in enumerate(matches)))
    assert result.coverage[-1].state == 'unknown'
    assert result.coverage[-1].endpoint_states == ('open', endpoint_state)
    assert not result.exploration_eligible


def test_scope_excludes_sixth_passage_from_all_score_indicators(setup):
    et25, kwargs = setup
    original = et25.ranking, et25.fused_distribution.tobytes()
    kwargs['document_scope'] = frozenset({'d1'})
    result = decide('Acme', et25, **kwargs, extractor=entity_extractor)
    assert result.indicators['effective_passages'].value == pytest.approx(5)
    assert result.indicators['margin_5_6'].value is None
    assert result.indicators['margin_5_6'].reason == 'rank_missing_from_positive_prefix'
    assert (et25.ranking, et25.fused_distribution.tobytes()) == original
    foreign = replace(et25.ranking[-1], fused_score=9.0)
    variant = decide('Acme', replace(et25, ranking=(*et25.ranking[:-1], foreign)), **kwargs, extractor=entity_extractor,
                     relations=(CandidateRelation('', None, None, None, 'p5', ''),))
    assert variant == result


def test_decision_is_immutable_but_json_copy_is_independent(setup):
    et25, kwargs = setup
    graph = kwargs['graph']
    kwargs['graph'] = replace(graph, seeds=(*graph.seeds, SeedMetadata('n2', 'd2', 1, frozenset({'mention'}), 'c2', 's2')))
    targets = Targets((EntityTarget('a', [0, 4], True), EntityTarget('b', (5, 8), True)))
    matches = (EntityMatch('a', 'n1', 'd1', 'm1'), EntityMatch('b', 'n2', 'd2', 'm2'))
    result = decide('Acme Inc', et25, **kwargs, extractor=lambda _: targets, entity_matches=matches)
    assert result.exploration_eligible
    assert not hasattr(result, '__dict__') and not hasattr(result.indicators['entity_coverage'], '__dict__')
    with pytest.raises(TypeError):
        result.indicators['entity_coverage'] = None
    with pytest.raises(TypeError):
        result.indicators['component_separation'].value['separated'] = 99
    targets.entities[0].span[0] = 2
    first = result.to_dict()
    assert first['targets']['entities'][0]['span'] == [0, 4]
    first['indicators']['entity_coverage']['value'] = 1
    first['indicators']['component_separation']['value']['separated'] = 99
    first['targets']['entities'][0]['span'][0] = 3
    assert result.to_dict()['indicators']['entity_coverage']['value'] == 0
    assert result.to_dict()['indicators']['component_separation']['value']['separated'] == 1
    assert json.loads(json.dumps(result.to_dict())) == result.to_dict()


def test_structural_seed_does_not_authorize_when_budget_exhausted(setup):
    et25, kwargs = setup
    kwargs['budget'] = replace(kwargs['budget'], remaining_ms=0)
    result = decide('Acme', et25, **kwargs, extractor=entity_extractor,
                    entity_matches=(EntityMatch('anchor', 'n1', 'd1', 'm'),))
    assert result.status is Status.BUDGET and not result.exploration_eligible
    assert result.eligible_seeds == ()
    assert result.structurally_exploitable_seeds == (('n1', 'd1'),)
