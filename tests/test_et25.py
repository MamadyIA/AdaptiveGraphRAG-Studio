"""Synthetic ET25 contracts without corpora, models or evaluation labels."""

from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from random import Random
from unittest.mock import Mock
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pytest

from rag_engine.et25 import (Budget, EntityCandidate, Passage, PassageCatalog, QuerySignals,
                             TripletCandidate, VectorHit, retrieve, search_vector)
from rag_engine.et25_archive import _arrays, _coordinates, _verified_zip


@pytest.fixture
def catalog():
    return PassageCatalog('fiction', 'corpus-fixture', 'graph-fixture', 32,
                          (Passage('Z', 2, 'a', 20, 40, 5), Passage('A', 0, 'a', 0, 20, 5), Passage('M', 4, 'a', 40, 60, 5)))


def signals(vector=(), entities=(), relations=()):
    return QuerySignals(tuple(vector), tuple(entities), tuple(relations), 'vectors', 'mentions', 'triplets', 'fixture')


def test_channels_place_expected_mass_and_keep_trace(catalog):
    used = signals([VectorHit(0, 1, 6, 0.85), VectorHit(2, 2, 7, -0.02)],
                   [EntityCandidate(1, 2.0, (4, 2, 4))],
                   [TripletCandidate((1, 3), 0.9, 4, 15, (0, 3), ('reported',))])
    result = retrieve(catalog, used)
    assert result.query_id == 'fixture' and result.status == 'ok'
    assert [hit.passage.passage_id for hit in result.ranking] == ['M', 'A', 'Z']
    for array in (result.vector_distribution, result.entity_distribution, result.triplet_distribution,
                  result.fused_distribution, result.restart_distribution):
        assert np.all(array >= 0) and array.sum() == pytest.approx(1.0)
        assert not array.flags.writeable
    np.testing.assert_allclose(result.fused_distribution[[0, 2, 4]], [1 / 3, 1 / 6 + 1 / 8, 3 / 8])
    m, a, z = result.ranking
    assert (m.vector_score, m.entity_contribution, m.triplet_contribution, m.fused_score) == (0, 0.125, 0.25, 0.375)
    assert [(c.channel, c.source, c.passage_id) for c in m.provenance] == [('entity', 'mentions', 'M'), ('triplet', 'triplets', 'M')]
    assert m.provenance[1].signal.span == (0, 3) and m.provenance[1].signal.qualifiers == ('reported',)
    assert a.provenance[0].signal.similarity == 0.85 and z.provenance[0].signal.similarity == -0.02
    assert result.resolved_entities[0].mentions == (2, 4)


def test_input_order_and_duplicate_rows_are_independent(catalog):
    given = signals([VectorHit(2, 3, 3), VectorHit(0, 1, 1), VectorHit(0, 2, 2)],
                    [EntityCandidate(5, 10, (4,)), EntityCandidate(1, 2, (2, 2, 0)), EntityCandidate(3, 2, (0, 4))],
                    [TripletCandidate((1, 3), 2, 2, 9), TripletCandidate((1, 3), 2, 4, 3),
                     TripletCandidate((3, 5), 1, 0, 1), TripletCandidate((1, 3), 1, 0, 0)])
    expected = retrieve(catalog, given)
    rng = Random(88)
    for _ in range(15):
        v, e, t = (tuple(rng.sample(c, len(c))) for c in (given.vector, given.entities, given.triplets))
        other = retrieve(catalog, replace(given, vector=v, entities=e, triplets=t))
        assert expected.fused_distribution.tobytes() == other.fused_distribution.tobytes()
        assert expected.restart_distribution.tobytes() == other.restart_distribution.tobytes()
        assert other.ranking == expected.ranking
        assert [hit.ordinal for hit in other.relation_candidates] == [3, 1]
        assert len({hit.passage.passage_id for hit in other.ranking}) == len(other.ranking)
    assert expected.vector_distribution[0] == pytest.approx((1.0 + 0.5) / (1.0 + 0.5 + 1.0 / 3))


def test_fallback_preserves_vector_and_explains_origin(catalog):
    result = retrieve(catalog, signals([VectorHit(2, 1, 0)], [EntityCandidate(1, 0.7), EntityCandidate(None, 0.6, (), 'unmapped')]))
    assert result.entity_fallback and result.triplet_fallback and len(result.unresolved_entities) == 2
    assert result.fused_distribution.tobytes() == result.vector_distribution.tobytes()
    assert [(p.channel, p.source, p.fallback_from_vector) for p in result.ranking[0].provenance] == [
        ('vector', 'vectors', False), ('entity', 'vectors', True), ('triplet', 'vectors', True)]


def test_missing_vector_returns_unranked_result_with_no_substitute(catalog):
    outcome = retrieve(catalog, signals(entities=[EntityCandidate(1, 1.0, (4,))]))
    assert outcome.status == 'no_vector_seeds' and outcome.ranking == ()
    assert outcome.resolved_entities[0].node == 1
    assert not outcome.fused_distribution.any() and not outcome.restart_distribution.any()


def test_equal_scores_use_historical_passage_coordinates(catalog):
    result = retrieve(catalog, signals([VectorHit(0, 1, 1), VectorHit(2, 1, 0)]))
    assert [r.passage.passage_id for r in result.ranking] == ['Z', 'A']
    assert result.ranking[0].fused_score == result.ranking[1].fused_score == 0.5


def test_budgets_apply_before_projection_and_keep_short_lists(catalog):
    hits = signals([VectorHit(0, 1, 1), VectorHit(4, 2, 2)],
                   [EntityCandidate(3, 0.5, (4,)), EntityCandidate(1, 0.5)],
                   [TripletCandidate((3, 5), 0.5, 4, 1), TripletCandidate((1, 3), 0.5, 2, 2)])
    limited = retrieve(catalog, hits, Budget(vector_k=1, entity_k=1, triplet_k=1, top_k=1))
    assert limited.entity_fallback and [x.node for x in limited.unresolved_entities] == [1]
    assert [x.pair for x in limited.relation_candidates] == [(1, 3)]
    assert [x.rank for x in limited.vector_hits] == [1] and len(limited.ranking) == 1
    limited = retrieve(catalog, hits, Budget(vector_k=1, entity_k=0, triplet_k=0))
    assert limited.ranking[0].fused_score == 1 and len(limited.ranking) == 1
    with pytest.raises(ValueError, match='Budget'):
        Budget(top_k=11)


@pytest.mark.parametrize('change, message', [
    ({'vector': (VectorHit(0, 1, 0), VectorHit(2, 2, 0))}, 'Vector ordinals'),
    ({'vector': (VectorHit(0, 0, 0),)}, 'Invalid vector'),
    ({'entities': (EntityCandidate(1, np.inf, (0,)),)}, 'Nonfinite entity'),
    ({'entities': (EntityCandidate(1, 1.0, (31,)),)}, 'Entity provenance'),
    ({'triplets': (TripletCandidate((1, 3), 0.5, 2, 1, (1, 22)),)}, 'evidence offsets'),
    ({'triplets': (TripletCandidate((3, 1), 0.5, 2, 1),)}, 'triplet coordinate'),
])
def test_malformed_input_is_rejected(catalog, change, message):
    with pytest.raises(ValueError, match=message):
        retrieve(catalog, replace(signals([VectorHit(0, 1, 0)]), **change))


def test_vector_search_reads_scores_without_reading_evaluation_fields(catalog):
    def ranker(question, domain, *, top_k):
        assert (question, domain, top_k) == ('Question', 'fiction', 2)
        return pd.DataFrame({'chunk_id': ['Z', 'A'], 'rank': [2, 1], 'score': [0.45, 0.51],
                             'text': [object(), object()], 'reference_answer': [object(), object()]}), 0.01

    got = search_vector(ranker, catalog, 'Question', Budget(vector_k=2))
    assert got == (VectorHit(0, 1, 1, 0.51), VectorHit(2, 2, 2, 0.45))
    assert all(not hasattr(hit, 'reference_answer') for hit in got)
    assert search_vector(lambda *a, **k: (pd.DataFrame(), 0), catalog, 'Question') == ()
    assert set(QuerySignals.__dataclass_fields__) == {'vector', 'entities', 'triplets', 'vector_source',
                                                    'entity_source', 'triplet_source', 'query_id'}


def test_archive_adapter_rejects_tampering_and_reads_only_allowed_members():
    archive = BytesIO()
    arrays = BytesIO()
    np.savez(arrays, signal=np.array([1.0]), prohibited=np.array([object()], dtype=object))
    with ZipFile(archive, 'w') as zipped:
        zipped.writestr('signals.npz', arrays.getvalue())
        zipped.writestr('reference_answers.json', 'not a required ET25 member')
    file = Mock(read_bytes=Mock(return_value=archive.getvalue()))
    file.name = 'approved.zip'
    with _verified_zip(file, sha256(archive.getvalue()).hexdigest()) as zipped:
        allowed = _arrays(zipped, 'signals.npz', ('signal',))
        assert list(allowed) == ['signal'] and allowed['signal'].tolist() == [1.0]
    with pytest.raises(ValueError, match='SHA-256 mismatch'):
        with _verified_zip(file, '0' * 64):
            pytest.fail('A mismatched archive cannot be opened')


@pytest.mark.parametrize('value', [0.0, 0.5, False, np.bool_(False), np.float64(0)])
def test_rejects_passage_node_even_when_it_aliases_a_valid_index(value):
    with pytest.raises(ValueError, match='Passage node.*integer'):
        Passage('A', value, 'a', 0, 10, 2)


@pytest.mark.parametrize('change, message', [
    ({'vector': (VectorHit(False, 1, 0),)}, 'Invalid vector hit'),
    ({'vector': (VectorHit(0.0, 1, 0),)}, 'Invalid vector hit'),
    ({'vector': (VectorHit(0, 1, None), VectorHit(2, 2, 1))}, 'Invalid vector hit'),
    ({'entities': (EntityCandidate(True, 1, (0,)),)}, 'entity coordinate'),
    ({'entities': (EntityCandidate(1.0, 1, (0,)),)}, 'entity coordinate'),
    ({'entities': (EntityCandidate(1, 0, (False,)),)}, 'Entity provenance'),
    ({'entities': (EntityCandidate(1, 1, (0.0,)),)}, 'Entity provenance'),
    ({'triplets': (TripletCandidate((np.bool_(True), 3), 1, 0, 0),)}, 'Triplet coordinate'),
    ({'triplets': (TripletCandidate((1, 3.0), 1, 0, 0),)}, 'Triplet coordinate'),
    ({'triplets': (TripletCandidate((1, 3), 1, False, 0),)}, 'triplet coordinate'),
    ({'triplets': (TripletCandidate((1, 3), 1, 0, 0, (False, 3)),)}, 'evidence offsets'),
    ({'triplets': (TripletCandidate((1, 3), 1, 0, 0, (0, 3.5)),)}, 'evidence offsets'),
    ({'entities': (EntityCandidate(None, 1, (), ' '),)}, 'Entity key'),
])
def test_checks_coordinates_and_provenance_before_using_them(catalog, change, message):
    with pytest.raises(ValueError, match=message):
        retrieve(catalog, replace(signals([VectorHit(0, 1, 0)]), **change))


@pytest.mark.parametrize('field, bad, message', [
    ('tokens', 1.5, 'token count'), ('tokens', True, 'token count'), ('tokens', -1, 'token count'),
    ('start', False, 'text offsets'), ('end', 20.0, 'text offsets'), ('start', 40, 'text offsets'),
    ('document', ' ', 'document ID'), ('passage_id', 9, 'Passage ID'),
])
def test_metadata_checks_preserve_original_values(catalog, field, bad, message):
    with pytest.raises(ValueError, match=message):
        replace(catalog.passages[0], **{field: bad})


@pytest.mark.parametrize('field', ['domain', 'corpus_version', 'graph_version'])
def test_catalog_requires_identifiers(catalog, field):
    with pytest.raises(ValueError, match='nonblank string'):
        replace(catalog, **{field: ' '})


@pytest.mark.parametrize('field', ['vector_source', 'entity_source', 'triplet_source', 'query_id'])
def test_signal_provenance_requires_identifiers(field):
    with pytest.raises(ValueError, match='nonblank string'):
        replace(signals(), **{field: '\t'})


def test_numpy_signed_and_unsigned_integers_match_python_ints(catalog):
    p = replace(catalog.passages[1], node=np.uint64(0), tokens=np.int32(5), start=np.int32(0), end=np.uint64(20))
    altered = replace(catalog, node_count=np.int64(32), passages=(catalog.passages[0], p, catalog.passages[2]))
    v = VectorHit(np.uint64(0), np.int32(1), np.int64(0))
    e = EntityCandidate(np.int64(1), 1, (np.uint32(2),))
    t = TripletCandidate((np.uint64(1), np.int32(3)), 1, np.uint64(0), np.int32(0), (np.uint32(0), np.int64(2)))
    observed = retrieve(altered, signals([v], [e], [t]))
    expected = retrieve(catalog, signals([VectorHit(0, 1, 0)], [EntityCandidate(1, 1, (2,))],
                                         [TripletCandidate((1, 3), 1, 0, 0, (0, 2))]))
    assert observed.fused_distribution.tobytes() == expected.fused_distribution.tobytes()
    assert observed.vector_hits[0].similarity is None


def test_optional_vector_similarity_remains_none(catalog):
    def ranker(*args, **kwargs):
        return pd.DataFrame({'chunk_id': ['A'], 'rank': [1], 'score': [None]}), 0

    hit, = search_vector(ranker, catalog, 'Question')
    assert hit.similarity is None
    assert retrieve(catalog, signals([hit])).ranking[0].fused_score == 1.0


@pytest.mark.parametrize('values', [np.array([True]), np.array([1.0]), np.array([-1]), np.array([8], dtype=np.uint64)])
def test_archive_checks_dtype_and_bounds_before_indexing(values):
    with pytest.raises(ValueError, match='Archived fixture'):
        _coordinates(values, 'fixture', upper=8)


@pytest.mark.parametrize('hits', [(), (VectorHit(0, 1, 0),)])
def test_distribution_storage_cannot_be_made_writeable(catalog, hits):
    result = retrieve(catalog, signals(hits))
    for field in ('vector', 'entity', 'triplet', 'fused', 'restart'):
        array = getattr(result, f'{field}_distribution')
        prior = array.tobytes()
        for view in (array, array.view(), np.asarray(array), np.frombuffer(array.base)):
            with pytest.raises(ValueError, match='WRITEABLE'):
                view.setflags(write=True)
        with pytest.raises(ValueError):
            array[0] = 7
        assert array.tobytes() == prior and memoryview(array).readonly
