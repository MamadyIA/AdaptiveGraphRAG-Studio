"""Query-time ET25 diagnostics and shared W/G eligibility, without graph access."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from enum import Enum
from itertools import combinations
from math import fsum, isfinite
import re
from types import MappingProxyType

from .et25 import RetrievalResult


class Status(str, Enum):
    NO_GAP = 'no_detected_gap'
    ELIGIBLE = 'potential_gap_exploration_feasible'
    NO_SEED = 'potential_gap_no_exploitable_seed'
    INSUFFICIENT = 'insufficient_information'
    INCOMPATIBLE = 'graph_incompatible'
    BUDGET = 'insufficient_budget'


@dataclass(frozen=True, slots=True)
class EntityTarget:
    key: str
    span: tuple[int, int]
    reliable: bool


@dataclass(frozen=True, slots=True)
class RelationTarget:
    key: str
    span: tuple[int, int]
    predicate: str
    subject: str | None
    object: str | None
    polarity: bool | None
    reliable: bool
    directed: bool | None = True


@dataclass(frozen=True, slots=True)
class Targets:
    entities: tuple[EntityTarget, ...] = ()
    relations: tuple[RelationTarget, ...] = ()


_QUOTED = re.compile(r'"([^"\n]+)"|“([^”\n]+)”|«\s*([^»\n]+?)\s*»')
_FOUNDER = re.compile(r'(?:(?:who|qui)\s+(?P<found>founded|a fondé)|who\s+did\s+(?P<negative>not\s+found))\s+(?P<object>.+?)\s*\??', re.I)
_FOUNDED = re.compile(r'what\s+did\s+(?P<subject>.+?)\s+(?P<found>found)\s*\??', re.I)


def extract_targets(question: str) -> Targets:
    """Conservative literal parser; other query-only parsers may be injected."""
    entities = []
    quoted_keys = {}
    for match in _QUOTED.finditer(question):
        group = match.lastindex
        lo, hi = match.span(group)
        key = f'e{lo}'
        entities.append(EntityTarget(key, (lo, hi), False))
        quoted_keys[match.span()] = key
    for pattern, endpoint in ((_FOUNDER, 'object'), (_FOUNDED, 'subject')):
        match = pattern.fullmatch(question.strip())
        if match is None:
            continue
        offset = len(question) - len(question.lstrip())
        lo, hi = match.span(endpoint)
        key = quoted_keys.get((lo + offset, hi + offset))
        if key is None:
            continue
        group = 'found' if match.group('found') else 'negative'
        lo, hi = match.span(group)
        relation = RelationTarget('r0', (lo + offset, hi + offset), 'found', key if endpoint == 'subject' else None,
                                  key if endpoint == 'object' else None, group != 'negative', True)
        return Targets(tuple(EntityTarget(e.key, e.span, e.key == key) for e in entities), (relation,))
    return Targets(tuple(entities))


def named_entity_targets(question, nlp, named_entity_types) -> Targets:
    """Use the existing D2 named-entity label filter with an injected parser."""
    entities = tuple(EntityTarget(f'e{mention.start_char}', (mention.start_char, mention.end_char), True)
                     for mention in nlp(question).ents if mention.label_ in named_entity_types)
    return Targets(entities)


@dataclass(frozen=True)
class DirectContext:
    passage_ids: tuple[str, ...]
    entities_complete: bool = False
    relations_complete: bool = False
    evidence_anchors: tuple[tuple[str, str], ...] | None = None  # (fitted passage ID, canonical source anchor ID)


@dataclass(frozen=True)
class EntityMatch:
    target: str
    node: str
    document: str
    provenance: str
    passage_id: str | None = None
    ambiguous: bool = False


@dataclass(frozen=True)
class CandidateRelation:
    predicate: str
    subject: str | None
    object: str | None
    polarity: bool | None
    passage_id: str
    provenance: str
    directed: bool | None = True


@dataclass(frozen=True)
class SeedMetadata:
    node: str
    document: str
    degree: int | None
    incidences: frozenset[str] | None
    component: str | None = None
    community: str | None = None


@dataclass(frozen=True)
class GraphMetadata:
    domain: str
    corpus_version: str
    graph_version: str
    verified: bool
    provenance: str
    seeds: tuple[SeedMetadata, ...]


@dataclass(frozen=True)
class ExplorationBudget:
    depth: int | None
    nodes: int | None
    arcs: int | None
    candidates: int | None
    remaining_ms: int | None


@dataclass(frozen=True, slots=True)
class Indicator:
    value: object = None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class Coverage:
    target: str
    state: str
    reason: str
    provenance: tuple[str, ...] = ()
    endpoint_states: tuple[str, str] | None = None


def _json_copy(value):
    if isinstance(value, Mapping):
        return {key: _json_copy(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_copy(item) for item in value]
    return value.value if isinstance(value, Enum) else value


class _ImmutableMapping(Mapping):
    __slots__ = ('_data',)

    def __init__(self, values):
        object.__setattr__(self, '_data', MappingProxyType({key: _freeze(value) for key, value in values.items()}))

    def __getitem__(self, key):
        return self._data[key]

    def __iter__(self):
        return iter(self._data)

    def __len__(self):
        return len(self._data)

    def __setattr__(self, key, value):
        raise AttributeError('Decision mapping is immutable')

    def __delattr__(self, key):
        raise AttributeError('Decision mapping is immutable')

    def __deepcopy__(self, memo):
        return {key: asdict(value) if isinstance(value, Indicator) else _json_copy(value) for key, value in self.items()}


def _freeze(value):
    if isinstance(value, Mapping):
        return _ImmutableMapping(value)
    if isinstance(value, (list, tuple)):
        return tuple(map(_freeze, value))
    return value


@dataclass(frozen=True, slots=True)
class Decision:
    status: Status
    reason: str
    targets: Targets
    coverage: tuple[Coverage, ...]
    indicators: Mapping[str, Indicator]
    eligible_seeds: tuple[tuple[str, str], ...]
    structurally_exploitable_seeds: tuple[tuple[str, str], ...]
    rules_version: str = 'information-gap-v1-r1'

    def __post_init__(self):
        object.__setattr__(self, 'indicators', _ImmutableMapping(
            {key: replace(item, value=_freeze(item.value)) for key, item in self.indicators.items()}))

    def to_dict(self):
        """Return a detached JSON-ready tree with writable dictionaries and lists."""
        return _json_copy(asdict(self))

    @property
    def exploration_eligible(self):
        return self.status is Status.ELIGIBLE


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _validate_targets(question, targets):
    seen = set()
    for target in (*targets.entities, *targets.relations):
        lo, hi = target.span
        if (not _text(target.key) or target.key in seen or type(lo) is not int or type(hi) is not int or
                not 0 <= lo < hi <= len(question) or not question[lo:hi].strip() or type(target.reliable) is not bool):
            raise ValueError('Targets require unique IDs and nonblank spans in the question')
        seen.add(target.key)
    entities = {e.key for e in targets.entities}
    for target in targets.relations:
        if (not _text(target.predicate) or any(k is not None and k not in entities for k in (target.subject, target.object))
                or any(v is not None and type(v) is not bool for v in (target.polarity, target.directed))):
            raise ValueError('Invalid relation target')


def _score_indicators(scores):
    prefix = []
    for score in scores:
        if not isfinite(score) or score <= 0:
            break
        prefix.append(score)
    concentration = None
    if prefix:
        total = fsum(prefix)
        concentration = fsum((score / total) ** 2 for score in prefix)
    missing = Indicator(reason='no_positive_et25_prefix')
    return {'concentration': Indicator(concentration) if concentration else missing,
            'effective_passages': Indicator(1 / concentration) if concentration else missing,
            **{f'margin_{k}_{k+1}': Indicator(prefix[k-1] - prefix[k]) if len(prefix) > k else
               Indicator(reason='rank_missing_from_positive_prefix') for k in (1, 5)}}


def _relation_matches(target, candidate, resolved):
    if target.predicate != candidate.predicate:
        return False
    if target.polarity is not None and candidate.polarity is not None and target.polarity != candidate.polarity:
        return False
    expected = [resolved.get(key) for key in (target.subject, target.object)]
    actual = [candidate.subject, candidate.object]
    def compatible(items):
        return all(a is None or b is None or a == b for a, b in zip(expected, items))
    orientations = (actual,) if target.directed is True and candidate.directed is True else (actual, actual[::-1])
    if not any(compatible(items) for items in orientations):
        return False
    if (any(key and node is None for key, node in zip((target.subject, target.object), expected)) or
            None in actual or (target.polarity is not None and candidate.polarity is None) or
            (target.directed is True and candidate.directed is not True)):
        return None
    return True


def _coverage(targets, context, passages, matches, candidates):
    resolved = {}
    endpoint_state = {}
    coverage = []
    found = set(context.passage_ids) if context is not None else set()
    for target in targets.entities:
        rows = matches[target.key]
        nodes = {row.node for row in rows}
        ambiguous = any(row.ambiguous for row in rows) or len(nodes) > 1
        if not target.reliable:
            endpoint_state[target.key] = 'unreliable'
        elif ambiguous:
            endpoint_state[target.key] = 'ambiguous'
        elif len(nodes) == 1:
            endpoint_state[target.key] = 'resolved'
            resolved[target.key] = next(iter(nodes))
        else:
            endpoint_state[target.key] = 'unresolved'
        evidence = tuple(sorted({r.provenance for r in rows if r.passage_id in found}))
        if not target.reliable:
            state, reason = 'unknown', 'unreliable_question_target'
        elif context is None:
            state, reason = 'unknown', 'fitted_context_unavailable'
        elif ambiguous:
            state, reason = 'unknown', 'ambiguous_entity_resolution'
        elif evidence:
            state, reason = 'covered', 'traceable_context_match'
        elif context.entities_complete:
            state, reason = 'uncovered', 'no_context_match'
        else:
            state, reason = 'unknown', 'entity_inventory_incomplete'
        coverage.append(Coverage(target.key, state, reason, evidence if state == 'covered' else ()))

    for target in targets.relations:
        endpoints = tuple('open' if key is None else endpoint_state[key] for key in (target.subject, target.object))
        endpoints_known = all(state in ('open', 'resolved') for state in endpoints)
        checks = [(_relation_matches(target, candidate, resolved), candidate.provenance)
                  for candidate in candidates if candidate.passage_id in found and candidate.passage_id in passages] if endpoints_known else []
        evidence = tuple(sorted({key for valid, key in checks if valid is True}))
        if not target.reliable:
            state, reason = 'unknown', 'unreliable_question_target'
        elif context is None:
            state, reason = 'unknown', 'fitted_context_unavailable'
        elif not endpoints_known:
            state, reason = 'unknown', 'known_relation_endpoint_uncertain'
        elif evidence:
            state, reason = 'covered', 'compatible_candidate_not_entailment'
        elif any(valid is None for valid, _ in checks):
            state, reason = 'unknown', 'candidate_direction_polarity_or_endpoint_unresolved'
        elif context.relations_complete:
            state, reason = 'uncovered', 'no_compatible_candidate'
        else:
            state, reason = 'unknown', 'relation_inventory_incomplete'
        coverage.append(Coverage(target.key, state, reason, evidence if state == 'covered' else (), endpoints))
    return tuple(coverage), resolved


def _ratio(targets, coverage, context):
    if context is None:
        return Indicator(reason='fitted_context_unavailable')
    ids = {target.key for target in targets if target.reliable}
    if not ids:
        return Indicator(reason='no_reliable_targets')
    chosen = [row for row in coverage if row.target in ids]
    if any(row.state == 'unknown' for row in chosen):
        return Indicator(reason='coverage_indeterminate_for_reliable_targets')
    return Indicator(sum(row.state == 'covered' for row in chosen) / len(ids))


def decide(question: str, et25: RetrievalResult, *, document_scope: frozenset[str],
           context: DirectContext | None, entity_matches: tuple[EntityMatch, ...] = (),
           relations: tuple[CandidateRelation, ...] = (), graph: GraphMetadata | None = None,
           budget: ExplorationBudget | None = None, extractor=extract_targets) -> Decision:
    """Evaluate typed, request-local observations. Neither W nor G is run here."""
    if not _text(question) or any(not _text(doc) for doc in document_scope):
        raise ValueError('Question and authorized document IDs must be nonblank')
    targets = extractor(question)
    _validate_targets(question, targets)
    targets = Targets(tuple(replace(t, span=tuple(t.span)) for t in sorted(targets.entities, key=lambda t: t.key)),
                      tuple(replace(t, span=tuple(t.span)) for t in sorted(targets.relations, key=lambda t: t.key)))
    passages = {p.passage_id: p for p in et25.catalog.passages if p.document in document_scope}
    ranked = {item.passage.passage_id for item in et25.ranking}
    if context is not None and (len(set(context.passage_ids)) != len(context.passage_ids) or
                                any(key not in passages or key not in ranked for key in context.passage_ids) or
                                type(context.entities_complete) is not bool or type(context.relations_complete) is not bool):
        raise ValueError('Fitted context must be a distinct, authorized ET25 subset with explicit inventory flags')
    if context is not None and context.evidence_anchors is not None:
        fitted = set(context.passage_ids)
        if any(passage not in fitted or not _text(anchor) for passage, anchor in context.evidence_anchors):
            raise ValueError('Evidence anchors must reference a fitted passage and have a nonblank ID')
    matches = {e.key: [] for e in targets.entities}
    for row in entity_matches:
        if row.document not in document_scope:
            continue
        if not all(_text(value) for value in (row.node, row.document, row.provenance)) or type(row.ambiguous) is not bool:
            raise ValueError('Entity match requires a node, document and provenance')
        if row.target in matches and row.document in document_scope:
            if row.passage_id is not None and (row.passage_id not in passages or passages[row.passage_id].document != row.document):
                raise ValueError('Entity provenance does not match the passage document')
            matches[row.target].append(row)
    scoped_relations = tuple(row for row in relations if row.passage_id in passages)
    for row in scoped_relations:
        if (not all(_text(value) for value in (row.passage_id, row.predicate, row.provenance)) or
                any(v is not None and not _text(v) for v in (row.subject, row.object)) or
                any(v is not None and type(v) is not bool for v in (row.polarity, row.directed))):
            raise ValueError('Invalid relation candidate or provenance')
    coverage, resolved = _coverage(targets, context, passages, matches, scoped_relations)
    # Keep the archived order; compact ranks only in the authorized diagnostic projection.
    indicators = _score_indicators(item.fused_score for item in et25.ranking if item.passage.passage_id in passages)
    indicators['entity_coverage'] = _ratio(targets.entities, coverage, context)
    indicators['relation_coverage'] = _ratio(targets.relations, coverage, context)
    if context is None:
        for name in ('repeated_document_slots', 'distinct_documents', 'distinct_passage_spans', 'evidence_anchor_diversity'):
            indicators[name] = Indicator(reason='fitted_context_unavailable')
    else:
        selected = [passages[key] for key in context.passage_ids]
        docs = {p.document for p in selected}
        anchors = context.evidence_anchors
        indicators.update(repeated_document_slots=Indicator(len(selected)-len(docs)), distinct_documents=Indicator(len(docs)),
                          distinct_passage_spans=Indicator(len({(p.document, p.start, p.end) for p in selected})),
                          evidence_anchor_diversity=Indicator(len({anchor for _, anchor in anchors})) if anchors is not None
                          else Indicator(reason='source_evidence_anchors_unavailable'))

    compatible = graph is not None and (graph.domain, graph.corpus_version, graph.graph_version) == (
        et25.catalog.domain, et25.catalog.corpus_version, et25.catalog.graph_version)
    verified = compatible and graph.verified is True and _text(graph.provenance)
    scoped_matches = {(row.node, row.document) for key, rows in matches.items() for row in rows if resolved.get(key) == row.node}
    metadata = {}
    if verified:
        for row in graph.seeds:
            key = (row.node, row.document)
            if key in scoped_matches:
                if (key in metadata or (row.degree is not None and (type(row.degree) is not int or row.degree < 0)) or
                        (row.incidences is not None and (not isinstance(row.incidences, frozenset) or
                         any(not _text(v) for v in row.incidences))) or
                        any(v is not None and not _text(v) for v in (row.component, row.community))):
                    raise ValueError('Duplicate seed or invalid structural metadata')
                metadata[key] = row
    indicators['resolved_seed_ids'] = Indicator(tuple(sorted(scoped_matches)))
    for field in ('degree', 'incidences', 'component', 'community'):
        values = [(key, getattr(row, field)) for key, row in sorted(metadata.items())]
        indicators[f'seed_{field}'] = Indicator(tuple((key, tuple(sorted(v)) if field == 'incidences' else v) for key, v in values
                                                        if v is not None)) if any(v is not None for _, v in values) else Indicator(
            reason='verified_compatible_graph_metadata_unavailable' if not verified else 'field_not_available_for_resolved_seeds')
        indicators[f'seed_{field}_missing'] = Indicator(tuple(sorted(scoped_matches - {key for key, v in values if v is not None})))
    for field in ('component', 'community'):
        labels = [getattr(row, field) for _, row in sorted(metadata.items()) if getattr(row, field) is not None]
        pairs = list(combinations(labels, 2))
        indicators[f'{field}_separation'] = Indicator({'separated': sum(a != b for a, b in pairs), 'eligible_pairs': len(pairs)}) if pairs else Indicator(
            reason='fewer_than_two_resolved_seeds_with_metadata')

    reliable = {t.key for t in (*targets.entities, *targets.relations) if t.reliable}
    missing = {row.target for row in coverage if row.target in reliable and row.state == 'uncovered'}
    proposed = {}
    reliable_entities = {target.key for target in targets.entities if target.reliable}
    for key in missing & matches.keys():
        proposed.setdefault(key, set()).add('mention')
    for target in targets.relations:
        if target.key in missing:
            for key in (target.subject, target.object):
                if key in reliable_entities:
                    proposed.setdefault(key, set()).add('relation')
    eligible = set()
    unknown_seed = False
    for key, types in proposed.items():
        for row in matches[key]:
            if resolved.get(key) != row.node:
                continue
            coordinate = row.node, row.document
            seed = metadata.get(coordinate)
            if seed is None or seed.degree is None or (seed.degree > 0 and seed.incidences is None):
                unknown_seed = True
            elif seed.degree > 0 and types & seed.incidences:
                eligible.add(coordinate)

    def result(status, reason):
        potential = tuple(sorted(eligible))
        return Decision(status, reason, targets, coverage, indicators,
                        potential if status is Status.ELIGIBLE else (), potential)

    if not reliable or context is None:
        return result(Status.INSUFFICIENT, 'no_reliable_targets' if not reliable else 'fitted_context_unavailable')
    if not missing:
        if any(row.state == 'unknown' for row in coverage if row.target in reliable):
            return result(Status.INSUFFICIENT, 'reliable_target_coverage_unknown')
        return result(Status.NO_GAP, 'all_reliable_targets_covered')
    if graph is not None and not compatible:
        return result(Status.INCOMPATIBLE, 'graph_scope_or_version_mismatch')
    if not verified:
        return result(Status.INSUFFICIENT, 'verified_graph_metadata_unavailable')
    caps = () if budget is None else (budget.depth, budget.nodes, budget.arcs, budget.candidates, budget.remaining_ms)
    if any(v is not None and (type(v) is not int or v < 0) for v in caps):
        raise ValueError('Exploration budgets must be nonnegative integers or null')
    if 0 in caps:
        return result(Status.BUDGET, 'at_least_one_exploration_budget_exhausted')
    if not caps or None in caps:
        return result(Status.INSUFFICIENT, 'exploration_budget_unavailable')
    if eligible:
        return result(Status.ELIGIBLE, 'uncovered_reliable_target_with_scoped_seed_and_budget')
    if unknown_seed:
        return result(Status.INSUFFICIENT, 'seed_feasibility_metadata_incomplete')
    return result(Status.NO_SEED, 'no_resolved_seed_with_admissible_incidence')
