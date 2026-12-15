"""Bounded G5 candidate acquisition. Outputs are traces, never context edits."""

from dataclasses import dataclass, replace
from heapq import heappop, heappush
from math import isfinite, log, log1p
from time import monotonic
from types import MappingProxyType
from typing import Mapping

from .et25 import Passage, PassageCatalog, RetrievalResult
from .information_gap import Decision, ExplorationBudget, GraphMetadata, SeedMetadata, decide
from .w_provenance import CHANNELS, WIndexBinding, WSourceIndex


@dataclass(frozen=True, slots=True)
class Evidence:
    passage: str
    start: int  # Passage-relative code points.
    end: int
    source: str  # Verified source-row identifier.


@dataclass(frozen=True, slots=True)
class Incidence:
    row_id: str
    source: str
    target: str
    kind: str
    evidence: Evidence | None
    predicate: str | None = None
    direction: str | None = None  # traversal relative to original relation roles
    polarity: bool | None = None
    qualifiers: tuple[str, ...] = ()

    @property
    def semantic_endpoints(self):
        if self.kind == 'relation':
            if self.direction == 'forward':
                return self.source, self.target
            if self.direction == 'reverse':
                return self.target, self.source
        return None


@dataclass(frozen=True, slots=True)
class GraphIndex:
    catalog: PassageCatalog
    receipt: str
    documents: Mapping[str, str]
    adjacency: Mapping[str, tuple[Incidence, ...]]
    degrees: Mapping[str, int]
    incidence_types: Mapping[str, frozenset[str]]
    passages: Mapping[str, Passage]


def build_index(catalog, receipt, documents, incidences):
    """Build a canonical immutable offline index; no question is involved."""
    if not receipt.strip():
        raise ValueError('Graph snapshot receipt is required')
    by_source = {node: [] for node in documents}
    neighbors = {node: set() for node in documents}
    row_ids = set()
    for edge in incidences:
        if (not edge.row_id or edge.row_id in row_ids or edge.kind not in ('mention', 'relation') or
                edge.source not in documents or edge.target not in documents):
            raise ValueError('Invalid or duplicate incidence identity')
        row_ids.add(edge.row_id)
        by_source[edge.source].append(edge)
        if documents[edge.source] == documents[edge.target]:
            neighbors[edge.source].add(edge.target)
            neighbors[edge.target].add(edge.source)
    adjacency = {k: tuple(sorted(rows, key=lambda e: (e.target, e.kind, e.row_id))) for k, rows in by_source.items()}
    types = {k: frozenset(e.kind for e in rows if documents[k] == documents[e.target]) for k, rows in adjacency.items()}
    return GraphIndex(catalog, receipt, MappingProxyType(dict(documents)), MappingProxyType(adjacency),
                      MappingProxyType({k: len(v) for k, v in neighbors.items()}), MappingProxyType(types),
                      MappingProxyType({p.passage_id: p for p in catalog.passages}))


@dataclass(frozen=True, slots=True)
class Request:
    question: str
    et25: RetrievalResult
    graph: GraphIndex
    decision: Decision
    scope: frozenset[str]
    budget: ExplorationBudget
    bindings: tuple[tuple[str, str], ...]


def prepare_request(question, et25, graph, *, document_scope, context, budget, entity_matches=(), relations=(),
                    extractor=None, expected_decision=None):
    """Bind the qualified gate to this exact question, snapshot, scope and budget."""
    if et25.catalog != graph.catalog:
        raise ValueError('ET25 and graph catalog identities differ')
    scope = frozenset(document_scope)
    matches = tuple(entity_matches)
    nodes = sorted({r.node for r in matches if r.document in scope and graph.documents.get(r.node) == r.document})
    seeds = tuple(SeedMetadata(node, graph.documents[node], graph.degrees[node], graph.incidence_types[node]) for node in nodes)
    c = graph.catalog
    metadata = GraphMetadata(c.domain, c.corpus_version, c.graph_version, True, graph.receipt, seeds)
    kwargs = {} if extractor is None else {'extractor': extractor}
    decision = decide(question, et25, document_scope=scope, context=context, budget=budget, entity_matches=matches,
                      relations=relations, graph=metadata, **kwargs)
    if expected_decision is not None and decision != expected_decision:
        raise ValueError('Supplied decision does not match the bound request')
    referenced = {r.key for r in decision.targets.entities if r.reliable}
    bindings = []
    for key in sorted(referenced):
        rows = [r for r in matches if r.target == key and r.document in scope]
        values = {r.node for r in rows}
        if len(values) == 1 and not any(r.ambiguous for r in rows):
            bindings.append((key, next(iter(values))))
    return Request(question, et25, graph, decision, scope, budget, tuple(bindings))


@dataclass(frozen=True, slots=True)
class Candidate:
    passage: Passage
    evidence: Evidence
    corpus_version: str
    graph_version: str
    channel: str
    relevance: float | None
    seed: str | None
    path: tuple[Incidence, ...]
    cost: float | None
    reason: str = 'admitted_trace_only'
    supporting_proofs: tuple['TraceEvent', ...] = ()


@dataclass(frozen=True, slots=True)
class TraceEvent:
    identity: str
    reason: str
    passage: Passage | None = None
    evidence: Evidence | None = None
    seed: str | None = None
    path: tuple[Incidence, ...] = ()
    cost: float | None = None
    channel: str = 'graph'


@dataclass(frozen=True, slots=True)
class Acquisition:
    status: str
    limits_hit: tuple[str, ...] = ()
    visited: int = 0
    examined: int = 0
    evaluated: int = 0
    peak_queue: int = 0
    candidates: tuple[Candidate, ...] = ()
    events: tuple[TraceEvent, ...] = ()
    admissible: int = 0
    proofs_collected: int = 0
    proofs_rejected: int = 0
    states_dominated: int = 0
    states_admitted: int = 0
    distinct_passages: int = 0
    evaluations_completed: int = 0
    w_index_receipt: tuple[str, str, tuple[tuple[str, str], ...]] | None = None

    @property
    def provenance_errors(self):
        return sum(event.reason == 'invalid_provenance' for event in self.events)


def _provenance(graph, evidence):
    if (evidence is None or not isinstance(evidence.passage, str)
            or not isinstance(evidence.source, str) or not evidence.source.strip()):
        return None
    p = graph.passages.get(evidence.passage)
    if p is None or type(evidence.start) is not int or type(evidence.end) is not int or not 0 <= evidence.start < evidence.end <= p.end - p.start:
        return None
    return p


class _Collector:
    def __init__(self, request, scorer, clock, deadline):
        self.request = request
        self.scorer = scorer
        self.cap = min(40, request.budget.candidates)
        self.direct = {item.passage.passage_id for item in request.et25.ranking}
        self.candidates = {}
        self.clock = clock
        self.deadline = deadline
        self.evaluated = 0
        self.completed = 0
        self.distinct_passages = 0

    def _evaluate(self, proofs):
        first = proofs[0]
        p = first.passage
        if self.evaluated >= self.cap:
            return 'candidate_budget'
        if self.clock() >= self.deadline:
            return 'deadline_before_candidate_evaluation'
        self.evaluated += 1
        relevance = self.scorer(self.request.question, p) if self.scorer is not None else None
        self.completed += 1
        if self.clock() >= self.deadline:
            return 'deadline_during_candidate_evaluation'
        if relevance is not None and not isfinite(relevance):
            raise ValueError('Nonfinite common passage score')
        c = self.request.graph.catalog
        support = tuple(replace(proof, reason='admitted_trace_only' if index == 0 else 'supporting_provenance')
                        for index, proof in enumerate(proofs))
        if self.clock() >= self.deadline:
            return 'deadline_before_candidate_admission'
        self.candidates[p.passage_id] = Candidate(p, first.evidence, c.corpus_version, c.graph_version, first.channel,
                                                  relevance, first.seed, first.path, first.cost, supporting_proofs=support)
        return 'admitted_trace_only'

    def finish(self, ordered, events, limits, *, expired_reason='deadline_before_deduplication'):
        """Group proof receipts before scoring; return whether the deadline expired."""
        if self.clock() >= self.deadline:
            events.extend(replace(p, reason=expired_reason) for p in ordered)
            return True
        groups, anchors, seen = {}, {}, set()
        for i, item in enumerate(ordered):
            if self.clock() >= self.deadline:
                events.extend(replace(p, reason='deadline_during_deduplication') for p in ordered[i:])
                break
            p, e = item.passage, item.evidence
            anchor = (p.document, p.start + e.start, p.start + e.end)
            key = (p.passage_id, anchor, e.source, item.channel)
            if p.passage_id in self.direct:
                events.append(replace(item, reason='already_direct'))
            elif key in seen or anchors.get(anchor, p.passage_id) != p.passage_id:
                events.append(replace(item, reason='duplicate_passage_or_anchor'))
            else:
                anchors[anchor] = p.passage_id
                seen.add(key)
                groups.setdefault(p.passage_id, []).append(item)
        self.distinct_passages = len(groups)
        for passage_id, proofs in groups.items():
            reason = self._evaluate(proofs) if self.clock() < self.deadline else 'deadline_before_candidate_evaluation'
            if reason == 'admitted_trace_only':
                events.extend(self.candidates[passage_id].supporting_proofs)
            else:
                events.extend(replace(p, reason=reason) for p in proofs)
                if reason == 'candidate_budget':
                    limits.add(reason)
        return self.clock() >= self.deadline


def _proof_priority(proof):
    return proof.cost, proof.seed, tuple(edge.row_id for edge in proof.path)


def _compatible(edge, relation_targets, bindings):
    if edge.kind == 'mention':
        return True
    if edge.direction not in ('forward', 'reverse', 'unknown'):
        return False
    if not relation_targets:
        return edge.direction != 'reverse'  # Existing policy for untargeted structural discovery.
    if set(edge.qualifiers) & {'conditional', 'reported', 'uncertainty', 'modal_auxiliary', 'ambiguous_negation_scope'}:
        return False
    for target in relation_targets:
        if target.predicate != edge.predicate:
            continue
        if target.polarity is not None and target.polarity != edge.polarity:
            continue
        original = edge.semantic_endpoints
        if target.directed is True and original is None:
            continue
        endpoints = original if original is not None else (edge.source, edge.target)
        for u, v in (endpoints,) if target.directed is True else (endpoints, endpoints[::-1]):
            if ((target.subject is None or bindings.get(target.subject) == u) and
                    (target.object is None or bindings.get(target.object) == v)):
                return True
    return False


def explore(request, *, compatibility, type_weight, scorer=None, clock=monotonic):
    """Explore a bound request. Weight policies must be supplied explicitly."""
    if not request.decision.exploration_eligible:
        return Acquisition('forbidden_by_decision')
    graph, budget = request.graph, request.budget
    if not _valid_budget(budget):
        return Acquisition('insufficient_or_invalid_remaining_budget')
    depth_cap, visit_cap, arc_cap = min(2, budget.depth), min(200, budget.nodes), min(600, budget.arcs)
    deadline = clock() + budget.remaining_ms / 1000
    seeds = tuple(sorted(set(request.decision.eligible_seeds)))
    if not seeds or any(doc not in request.scope or graph.documents.get(node) != doc for node, doc in seeds):
        return Acquisition('no_authorized_seed')
    limits = set()
    if len(seeds) > 4:
        limits.add('seed_cap')
    if min(len(seeds), 4) > visit_cap:
        limits.add('seed_state_budget')
    queue, best = [], {}
    for node, _ in seeds[:min(4, visit_cap)]:
        best[node, 0] = (0.0, node, ())
        heappush(queue, (0.0, node, (), node, 0, ()))
    peak, visited, examined = len(queue), 0, 0
    admitted, dominated, admissible = len(queue), 0, 0
    registry = []
    events, status = [], 'complete'
    collector = _Collector(request, scorer, clock, deadline)
    gaps = {row.target for row in request.decision.coverage if row.state == 'uncovered'}
    targets = tuple(t for t in request.decision.targets.relations if t.reliable and t.key in gaps)
    bindings = dict(request.bindings)
    while queue:
        if clock() >= deadline:
            status = 'deadline_exceeded'
            break
        cost, seed, ids, node, depth, path = heappop(queue)
        if best[node, depth] != (cost, seed, ids):
            continue
        if visited == visit_cap:
            limits.add('state_budget')
            break
        visited += 1
        if depth == depth_cap:
            if graph.adjacency[node]:
                limits.add('depth_cap')
            continue
        successors = {}
        adj = graph.adjacency[node]
        for index in range(len(adj)):
            if clock() >= deadline:
                status = 'deadline_exceeded'
                break
            if examined == arc_cap:
                limits.add('arc_budget')
                break
            edge = adj[index]
            examined += 1
            passage = _provenance(graph, edge.evidence)
            if clock() >= deadline:
                events.append(TraceEvent(edge.row_id, 'deadline_after_provenance_validation'))
                status = 'deadline_exceeded'
                break
            if passage is None or passage.document != graph.documents[node]:
                events.append(TraceEvent(edge.row_id, 'invalid_provenance'))
                continue
            if graph.documents[edge.target] != graph.documents[node] or passage.document not in request.scope:
                events.append(TraceEvent(edge.row_id, 'outside_scope_or_document'))
                continue
            if not _compatible(edge, targets, bindings):
                events.append(TraceEvent(edge.row_id, 'incompatible_relation'))
                continue
            if clock() >= deadline:
                events.append(TraceEvent(edge.row_id, 'deadline_before_compatibility'))
                status = 'deadline_exceeded'
                break
            r = compatibility(request.question, edge)
            if clock() >= deadline:
                events.append(TraceEvent(edge.row_id, 'deadline_after_compatibility'))
                status = 'deadline_exceeded'
                break
            t = type_weight(edge.kind)
            if clock() >= deadline:
                events.append(TraceEvent(edge.row_id, 'deadline_after_type_weight'))
                status = 'deadline_exceeded'
                break
            if any(not isfinite(v) or not 0 <= v <= 1 for v in (r, t)):
                raise ValueError('Search weights must be finite in [0, 1]')
            if not r or not t:
                events.append(TraceEvent(edge.row_id, 'policy_rejected'))
                continue
            # Log-domain evaluation avoids underflow of a product of small positive weights.
            new = cost - log(r) - log(t) + log1p(log1p(graph.degrees[edge.target]))
            if clock() >= deadline:
                events.append(TraceEvent(edge.row_id, 'deadline_before_collection'))
                status = 'deadline_exceeded'
                break
            admissible += 1
            # At most one receipt per inspected incidence, hence bounded by arc_cap.
            registry.append(TraceEvent(edge.row_id, 'collected', passage, edge.evidence, seed, (*path, edge), new))
            state = edge.target, depth + 1
            priority = new, seed, (*ids, edge.row_id)
            if (state in best and priority >= best[state]) or (state in successors and priority >= successors[state][0]):
                dominated += 1
                events.append(TraceEvent(edge.row_id, 'dominated_state'))
                continue
            if state in successors:
                dominated += 1
                events.append(TraceEvent(successors[state][1].row_id, 'dominated_state'))
            successors[state] = priority, edge
        if status == 'deadline_exceeded':
            break
        ranked = sorted(successors.items(), key=lambda item: (item[1][0], item[0]))
        if len(ranked) > 12:
            limits.add('successor_cap')
            events.extend(TraceEvent(edge.row_id, 'successor_cap') for _, (_, edge) in ranked[12:])
        for state, (priority, edge) in ranked[:12]:
            if len(queue) >= visit_cap:
                limits.add('queue_cap')
                events.append(TraceEvent(edge.row_id, 'queue_cap'))
                continue
            if state in best:
                dominated += 1
            best[state] = priority
            heappush(queue, (*priority, *state, (*path, edge)))
            admitted += 1
        peak = max(peak, len(queue))
    if status == 'deadline_exceeded':
        events.extend(replace(p, reason='deadline_before_prioritization') for p in registry)
    elif clock() < deadline:
        registry.sort(key=_proof_priority)
        if collector.finish(registry, events, limits, expired_reason='deadline_during_prioritization'):
            status = 'deadline_exceeded'
    else:
        events.extend(replace(p, reason='deadline_before_prioritization') for p in registry)
        status = 'deadline_exceeded'
    if status == 'complete':
        if limits:
            status = 'budget_censored'
        elif any(e.reason == 'invalid_provenance' for e in events):
            status = 'provenance_error'
        elif not events:
            status = 'no_neighbors'
    return Acquisition(status, tuple(sorted(limits)), visited, examined, collector.evaluated, peak,
                       tuple(collector.candidates.values()), tuple(events), admissible, len(registry),
                       len(registry) - sum(len(c.supporting_proofs) for c in collector.candidates.values()),
                       dominated, admitted, collector.distinct_passages, collector.completed)


@dataclass(frozen=True, slots=True)
class DirectCandidate:
    channel: str
    evidence: Evidence
    index_version: str | None = None
    channel_version: str | None = None


def _valid_budget(budget):
    return all(type(value) is int and value > 0 for value in
               (budget.depth, budget.nodes, budget.arcs, budget.candidates, budget.remaining_ms))


def acquire_wider_direct(request, rows, *, source_index: WSourceIndex | None = None,
                         binding: WIndexBinding | None = None, scorer=None, clock=monotonic):
    """Consume ordered supplemental provider rows; None means archive unavailable."""
    if not request.decision.exploration_eligible:
        return Acquisition('forbidden_by_decision')
    if not _valid_budget(request.budget):
        return Acquisition('insufficient_or_invalid_remaining_budget')
    if rows is None:
        return Acquisition('additional_direct_inputs_unavailable')
    deadline = clock() + request.budget.remaining_ms / 1000
    if source_index is None or binding is None:
        return Acquisition('w_source_index_unavailable')
    compatible = source_index.matches(binding, request.et25.catalog.corpus_version)
    if clock() >= deadline:
        return Acquisition('deadline_exceeded', events=(TraceEvent('index', 'deadline_after_index_validation'),))
    if not compatible:
        return Acquisition('w_source_index_incompatible')
    collector = _Collector(request, scorer, clock, deadline)
    events, status, limits, registry = [], 'complete', set(), []
    versions = dict(source_index.channel_versions)
    iterator = iter(rows)
    examined = 0
    for _ in range(600):
        if clock() >= deadline:
            status = 'deadline_exceeded'
            break
        row = next(iterator, None)
        if row is not None:
            examined += 1
        if clock() >= deadline:
            reason = 'deadline_after_provider_row' if row is not None else 'deadline_after_provider_exhausted'
            events.append(TraceEvent(row.evidence.source if row is not None else 'provider', reason))
            status = 'deadline_exceeded'
            break
        if row is None:
            break
        if not isinstance(row.channel, str) or row.channel not in CHANNELS:
            raise ValueError('Unknown direct channel')
        passage = _provenance(request.graph, row.evidence)
        source = source_index.rows.get(row.evidence.source) if passage is not None else None
        verified = passage is not None and source is not None and (
            source.channel, source.passage, source.start, source.end, source.document,
            source_index.index_version, versions.get(source.channel)) == (
            row.channel, row.evidence.passage, row.evidence.start, row.evidence.end, passage.document,
            row.index_version, row.channel_version)
        if clock() >= deadline:
            events.append(TraceEvent(row.evidence.source, 'deadline_after_provenance_validation'))
            status = 'deadline_exceeded'
            break
        if not verified:
            events.append(TraceEvent(row.evidence.source, 'invalid_provenance', passage, row.evidence, channel=row.channel))
        elif passage.document not in request.scope:
            events.append(TraceEvent(row.evidence.source, 'outside_scope', passage, row.evidence, channel=row.channel))
        else:
            registry.append(TraceEvent(row.evidence.source, 'collected', passage, row.evidence, channel=row.channel))
    else:
        limits.add('direct_provider_row_cap')
    if status == 'deadline_exceeded':
        events.extend(replace(p, reason='deadline_before_prioritization') for p in registry)
    elif collector.finish(registry, events, limits):
        status = 'deadline_exceeded'
    if status == 'complete' and limits:
        status = 'budget_censored'
    if status == 'complete' and any(e.reason == 'invalid_provenance' for e in events):
        status = 'provenance_error'
    return Acquisition(status, tuple(sorted(limits)), examined=examined, evaluated=collector.evaluated,
                       candidates=tuple(collector.candidates.values()), events=tuple(events),
                       admissible=len(registry), proofs_collected=len(registry),
                       proofs_rejected=len(registry)-sum(len(c.supporting_proofs) for c in collector.candidates.values()),
                       distinct_passages=collector.distinct_passages, evaluations_completed=collector.completed,
                       w_index_receipt=(source_index.digest, source_index.index_version, source_index.channel_versions))
