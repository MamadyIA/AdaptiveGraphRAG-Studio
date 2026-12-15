"""Deterministic passage-level ET25 over scored, provenance-bearing inputs."""

from dataclasses import dataclass
from math import isfinite
from typing import Iterable

import numpy as np


def _integer(value):
    return type(value) is int or isinstance(value, np.integer) and value.dtype.kind in 'iu'


def _identifier(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{field} must be a nonblank string')


def _integer_pair(value, field):
    try:
        first, second = value
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{field} must contain two integers') from exc
    if not (_integer(first) and _integer(second)):
        raise ValueError(f'{field} must contain two integers')
    return int(first), int(second)


@dataclass(frozen=True)
class Passage:
    passage_id: str
    node: int
    document: str
    start: int
    end: int
    tokens: int

    def __post_init__(self):
        _identifier(self.passage_id, 'Passage ID')
        _identifier(self.document, 'Passage document ID')
        if not _integer(self.node) or self.node < 0:
            raise ValueError('Passage node must be a nonnegative integer')
        if not (_integer(self.start) and _integer(self.end) and 0 <= int(self.start) < int(self.end)):
            raise ValueError('Passage text offsets must be integers with 0 <= start < end')
        if not _integer(self.tokens) or self.tokens < 0:
            raise ValueError('Passage token count must be a nonnegative integer')


@dataclass(frozen=True)
class PassageCatalog:
    domain: str
    corpus_version: str
    graph_version: str
    node_count: int
    passages: tuple[Passage, ...]  # Historical passage-coordinate order breaks score ties.

    def __post_init__(self):
        _identifier(self.domain, 'Catalog domain')
        _identifier(self.corpus_version, 'Corpus version')
        _identifier(self.graph_version, 'Graph version')
        if not _integer(self.node_count) or not 0 <= int(self.node_count) <= np.iinfo(np.intp).max:
            raise ValueError('Catalog node count must be a nonnegative integer in NumPy index range')
        ids = {passage.passage_id for passage in self.passages}
        nodes = {passage.node for passage in self.passages}
        if len(ids) != len(self.passages) or len(nodes) != len(self.passages):
            raise ValueError('Duplicate passage identity or node')
        if any(int(p.node) >= int(self.node_count) for p in self.passages):
            raise ValueError('Passage node is outside the catalog')


@dataclass(frozen=True)
class Budget:
    vector_k: int = 10
    entity_k: int = 20
    triplet_k: int = 50
    top_k: int = 10

    def __post_init__(self):
        for value, low, high in ((self.vector_k, 1, 10), (self.entity_k, 0, 20),
                                 (self.triplet_k, 0, 50), (self.top_k, 1, 10)):
            if type(value) is not int or not low <= value <= high:
                raise ValueError('Budget is outside the ET25 reference limits')


@dataclass(frozen=True)
class VectorHit:
    passage_node: int
    rank: int
    ordinal: int
    similarity: float | None = None


@dataclass(frozen=True)
class EntityCandidate:
    node: int | None
    score: float
    mentions: tuple[int, ...] = ()
    key: str | None = None


@dataclass(frozen=True)
class TripletCandidate:
    pair: tuple[int, int]  # Canonical pair, not inferred predicate direction.
    score: float
    passage_node: int
    ordinal: int
    span: tuple[int, int] | None = None  # Passage-relative codepoint offsets.
    qualifiers: tuple[str, ...] = ()


@dataclass(frozen=True)
class QuerySignals:
    vector: tuple[VectorHit, ...]
    entities: tuple[EntityCandidate, ...]
    triplets: tuple[TripletCandidate, ...]
    vector_source: str
    entity_source: str
    triplet_source: str
    query_id: str | None = None

    def __post_init__(self):
        _identifier(self.vector_source, 'Vector provenance source')
        _identifier(self.entity_source, 'Entity provenance source')
        _identifier(self.triplet_source, 'Triplet provenance source')
        if self.query_id is not None:
            _identifier(self.query_id, 'Query ID')


@dataclass(frozen=True)
class Contribution:
    channel: str
    source: str
    passage_id: str
    signal: VectorHit | EntityCandidate | TripletCandidate
    allocated_mass: float  # Before channel normalization and fusion weights.
    fallback_from_vector: bool = False


@dataclass(frozen=True)
class RankedPassage:
    passage: Passage
    rank: int
    vector_score: float  # Normalized reciprocal-rank score; raw similarity is in provenance.
    vector_contribution: float
    entity_contribution: float
    triplet_contribution: float
    fused_score: float
    restart_score: float
    provenance: tuple[Contribution, ...]


@dataclass(frozen=True)
class RetrievalResult:
    status: str
    query_id: str | None
    catalog: PassageCatalog
    budget: Budget
    ranking: tuple[RankedPassage, ...]
    resolved_entities: tuple[EntityCandidate, ...]
    unresolved_entities: tuple[EntityCandidate, ...]
    relation_candidates: tuple[TripletCandidate, ...]
    vector_hits: tuple[VectorHit, ...]
    entity_fallback: bool
    triplet_fallback: bool
    vector_distribution: np.ndarray
    entity_distribution: np.ndarray
    triplet_distribution: np.ndarray
    fused_distribution: np.ndarray
    restart_distribution: np.ndarray


def search_vector(ranker, catalog: PassageCatalog, question: str, budget: Budget = Budget()) -> tuple[VectorHit, ...]:
    """Adapt the existing vector-ranker interface through dependency injection.

    The ranker returns (table, elapsed); only chunk_id, rank and score are read.
    Importing this module neither loads a model nor invokes a live pipeline.
    """
    if not isinstance(question, str) or not question.strip():
        raise ValueError('A nonempty question is required')
    table, _ = ranker(question, catalog.domain, top_k=budget.vector_k)
    nodes = {item.passage_id: item.node for item in catalog.passages}
    if table.empty:
        return ()
    hits = []
    for passage_id, rank, score in table[['chunk_id', 'rank', 'score']].itertuples(index=False, name=None):
        _identifier(passage_id, 'Vector passage ID')
        if (passage_id not in nodes or not _integer(rank) or not 1 <= int(rank) <= budget.vector_k
                or (score is not None and not isfinite(score))):
            raise ValueError('Invalid vector search result')
        hits.append(VectorHit(nodes[passage_id], int(rank), int(rank), None if score is None else float(score)))
    if len({item.ordinal for item in hits}) != len(hits):
        raise ValueError('Vector ranker must supply unique ranks')
    return tuple(sorted(hits, key=lambda item: item.rank))


def _project_vector(hits, budget, allowed, size):
    for hit in hits:
        if (not _integer(hit.passage_node) or hit.passage_node not in allowed
                or not _integer(hit.rank) or hit.rank <= 0 or not _integer(hit.ordinal) or hit.ordinal < 0
                or (hit.similarity is not None and not isfinite(hit.similarity))):
            raise ValueError('Invalid vector hit: expected an integer passage node, rank and ordinal')
    ordered = sorted(hits, key=lambda hit: hit.ordinal)
    if len({hit.ordinal for hit in ordered}) != len(ordered):
        raise ValueError('Vector ordinals must be unique')
    mass = np.zeros(size)
    marks = {}
    used = []
    for hit in ordered:
        if hit.rank <= budget.vector_k:
            value = 1.0 / int(hit.rank)
            mass[int(hit.passage_node)] += value
            marks.setdefault(hit.passage_node, []).append((hit, value))
            used.append(hit)
    if used:
        mass /= mass.sum()
    return mass, tuple(used), marks


def _project_entities(candidates, budget, allowed, size):
    known, unresolved = [], []
    seen = set()
    for hit in candidates:
        if not isfinite(hit.score):
            raise ValueError('Nonfinite entity score')
        if hit.key is not None:
            _identifier(hit.key, 'Entity key')
        if hit.node is None:
            if not hit.key or hit.mentions:
                raise ValueError('Unresolved entity requires a key and no mention coordinates')
            unresolved.append(hit)
            continue
        if not _integer(hit.node) or hit.node in seen or not 0 <= int(hit.node) < size or hit.node in allowed:
            raise ValueError('Invalid or duplicate entity coordinate: expected an integer entity node')
        if any(not _integer(node) or node not in allowed for node in hit.mentions):
            raise ValueError('Entity provenance must use integer passage coordinates in the catalog')
        seen.add(hit.node)
        if hit.score > 0:
            known.append(hit)
    top = sorted(known, key=lambda hit: (-hit.score, hit.node))[:budget.entity_k]
    mass, marks = np.zeros(size), {}
    resolved = []
    for hit in top:
        sites = sorted(set(hit.mentions))
        if not sites:
            unresolved.append(hit)
            continue
        canonical = EntityCandidate(hit.node, hit.score, tuple(sites), hit.key)
        resolved.append(canonical)
        value = float(hit.score) / len(sites)
        for node in sites:
            mass[int(node)] += value
            marks.setdefault(node, []).append((canonical, value))
    unresolved.sort(key=lambda hit: (hit.node is None, hit.node if hit.node is not None else -1, hit.key or '', -hit.score))
    return mass, tuple(resolved), tuple(unresolved), marks


def _project_triplets(candidates, budget, allowed, size):
    best, seen = {}, set()
    for hit in candidates:
        u, v = _integer_pair(hit.pair, 'Triplet coordinate endpoints')
        if (not 0 <= u < v < size or u in allowed or v in allowed or not isfinite(hit.score)
                or not _integer(hit.passage_node) or hit.passage_node not in allowed
                or not _integer(hit.ordinal) or hit.ordinal < 0 or hit.ordinal in seen):
            raise ValueError('Invalid or duplicate triplet coordinate')
        seen.add(hit.ordinal)
        p = allowed[hit.passage_node]
        if hit.span is not None:
            start, end = _integer_pair(hit.span, 'Triplet evidence offsets')
            if not 0 <= start < end <= int(p.end) - int(p.start):
                raise ValueError('Invalid triplet evidence offsets')
        for qualifier in hit.qualifiers:
            _identifier(qualifier, 'Triplet qualifier')
        if hit.score > 0:
            old = best.get((u, v))
            if old is None or (-hit.score, hit.ordinal) < (-old.score, old.ordinal):
                best[u, v] = hit
    top = tuple(best[pair] for pair in sorted(best, key=lambda pair: (-best[pair].score, pair))[:budget.triplet_k])
    mass, marks = np.zeros(size), {}
    for hit in top:
        value = float(hit.score)
        mass[int(hit.passage_node)] += value
        marks.setdefault(hit.passage_node, []).append((hit, value))
    return mass, top, marks


def _channel(mass: np.ndarray, vector: np.ndarray) -> tuple[np.ndarray, bool]:
    total = mass.sum()
    return (mass / total, False) if total > 0 else (vector, True)


def _provenance(passage, signals, vector_marks, entity_marks, triplet_marks, ef, tf):
    node = passage.node
    vector = vector_marks.get(node, ())
    descriptors = (('vector', signals.vector_source, vector, False),
                   ('entity', signals.vector_source if ef else signals.entity_source,
                    vector if ef else entity_marks.get(node, ()), ef),
                   ('triplet', signals.vector_source if tf else signals.triplet_source,
                    vector if tf else triplet_marks.get(node, ()), tf))
    return tuple(Contribution(channel, source, passage.passage_id, hit, value, fallback)
                 for channel, source, marks, fallback in descriptors for hit, value in marks)


def retrieve(catalog: PassageCatalog, signals: QuerySignals, budget: Budget = Budget()) -> RetrievalResult:
    """Project scored signals, fuse full-node float64 arrays, and rank passages."""
    allowed = {p.node: p for p in catalog.passages}
    n = int(catalog.node_count)
    v, vector_hits, vector_marks = _project_vector(signals.vector, budget, allowed, n)
    e_mass, resolved, unresolved, entity_marks = _project_entities(signals.entities, budget, allowed, n)
    t_mass, relations, triplet_marks = _project_triplets(signals.triplets, budget, allowed, n)
    if vector_hits:
        e, ef = _channel(e_mass, v)
        t, tf = _channel(t_mass, v)
        fused = 0.50 * v + 0.25 * e + 0.25 * t
        total = fused.sum()
        if not all(np.isfinite(array).all() and np.all(array >= 0) and abs(array.sum() - 1) < 1e-12
                   for array in (v, e, t, fused)):
            raise ValueError('ET25 probability mass invalid')
        restart = fused / total  # Explicit SCI-003 restart; ranking uses the SCI-002-C fused score.
        positions = np.array([p.node for p in catalog.passages], dtype=np.intp)
        scores = fused[positions]
        order = np.argsort(-scores, kind='stable')[:budget.top_k]
        selected: Iterable[Passage] = (catalog.passages[i] for i in order if scores[i] > 0)
    else:
        e = t = fused = restart = v
        ef = tf = False
        selected = ()

    ranking = tuple(RankedPassage(p, rank, float(v[int(p.node)]), float(0.50 * v[int(p.node)]), float(0.25 * e[int(p.node)]),
                                  float(0.25 * t[int(p.node)]), float(fused[int(p.node)]), float(restart[int(p.node)]),
                                  _provenance(p, signals, vector_marks, entity_marks, triplet_marks, ef, tf))
                    for rank, p in enumerate(selected, 1))
    distributions = (v, e, t, fused, restart)
    # A bytes owner cannot be made writeable, even through another NumPy view.
    unique_arrays = {id(array): array for array in distributions}
    immutable = {key: np.frombuffer(array.tobytes(), dtype=array.dtype) for key, array in unique_arrays.items()}
    return RetrievalResult('ok' if vector_hits else 'no_vector_seeds', signals.query_id, catalog, budget, ranking, resolved, unresolved,
                           relations, vector_hits, ef, tf, *(immutable[id(array)] for array in distributions))
