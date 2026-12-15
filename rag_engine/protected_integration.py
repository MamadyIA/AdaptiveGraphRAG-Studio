"""Opt-in experimental planner. The direct snapshot is the rollback value."""

from dataclasses import dataclass
from hashlib import sha256
from math import floor, isfinite
import re
from time import monotonic
import unicodedata
from typing import Callable

from .integration_provenance import Authorities, SourcePassage
from .network_exploration import Acquisition, Request
from .information_gap import ExplorationBudget


@dataclass(frozen=True, slots=True)
class Block:
    passage_id: str
    block_id: str


@dataclass(frozen=True, slots=True)
class Placement:
    block: Block
    start: int
    end: int
    block_start: int
    block_end: int


@dataclass(frozen=True, slots=True)
class Rendered:
    prompt: str
    placements: tuple[Placement, ...]

    @property
    def sha256(self):
        return sha256(self.prompt.encode('utf-8')).hexdigest()


@dataclass(frozen=True, slots=True)
class Versions:
    corpus: str
    graph: str
    content_sha256: str
    graph_receipt: str
    renderer: str
    tokenizer: str


@dataclass(frozen=True, slots=True)
class Snapshot:
    ranked: tuple[str, ...]
    rendered: Rendered
    tokens: int
    versions: Versions


@dataclass(frozen=True, slots=True)
class Assessment:
    targets: frozenset[str] = frozenset()
    relevant_spans: tuple[tuple[int, int], ...] = ()
    complete: bool = False


@dataclass(frozen=True, slots=True)
class Policy:
    relevance_floor: float
    novelty_floor: float
    replacement_margin: float
    w_row_limit: int

    def __post_init__(self):
        if (not all(isfinite(x) for x in (self.relevance_floor, self.novelty_floor, self.replacement_margin))
                or not 0 <= self.novelty_floor <= 1 or self.replacement_margin < 0
                or type(self.w_row_limit) is not int or not 1 <= self.w_row_limit <= 600):
            raise ValueError('Invalid experimental admission policy')


@dataclass(frozen=True, slots=True)
class Services:
    scorer_id: str
    score: Callable[[str, SourcePassage], float | None]
    assess: Callable[[str, SourcePassage], Assessment]
    renderer_id: str
    render: Callable[[str, tuple[tuple[Block, SourcePassage], ...]], Rendered]
    tokenizer_id: str
    count_tokens: Callable[[str], int]


@dataclass(frozen=True, slots=True)
class AdmissionEvent:
    passage_id: str
    reason: str
    relevance: float | None = None
    novelty: float | None = None
    new_targets: tuple[str, ...] = ()
    new_anchors: tuple[tuple[str, int, int], ...] = ()
    victim: str | None = None


@dataclass(frozen=True, slots=True)
class Plan:
    status: str
    output: Snapshot
    direct: Snapshot
    scorer_id: str
    changes: int = 0
    events: tuple[AdmissionEvent, ...] = ()
    acquisition_examined: int = 0
    acquisition_evaluated: int = 0


class _Expired(Exception):
    pass


def _tokens(text):
    return tuple(re.findall(r'\w+', unicodedata.normalize('NFKC', text).casefold()))


def _representation(text):
    words = _tokens(text)
    return words, frozenset(words[i:i+5] for i in range(len(words)-4))


def _similarity(a, b):
    return len(a[1] & b[1]) / len(a[1] | b[1]) if a[1] and b[1] else float(a[0] == b[0])


def remaining_acquisition_budget(budget: ExplorationBudget, deadline: float, *, clock=monotonic):
    """Cap the existing acquisition allowance against the orchestrator's absolute deadline."""
    if not isfinite(deadline):
        raise ValueError('Expected finite absolute deadline')
    remaining = max(0, floor((deadline - clock()) * 1000))
    if budget.remaining_ms is not None:
        remaining = min(remaining, budget.remaining_ms)
    return ExplorationBudget(budget.depth, budget.nodes, budget.arcs, budget.candidates, remaining)


def plan(request: Request, direct: Snapshot, acquisition: Acquisition, *, arm: str, authorities: Authorities,
         services: Services, policy: Policy, deadline: float, enabled=False, clock=monotonic) -> Plan:
    """Plan against an absolute deadline shared with the experimental orchestrator."""
    events = []

    def finish(status, output=direct, changes=0):
        return Plan(status, output, direct, services.scorer_id, changes, tuple(events), acquisition.examined, acquisition.evaluated)

    if not enabled:
        return finish('disabled')
    if not request.decision.exploration_eligible:
        return finish('forbidden_by_decision')
    if acquisition.status == 'deadline_exceeded':
        return finish('deadline_fallback')

    def guard():
        if clock() >= deadline:
            raise _Expired

    def call(fn, *args):
        guard()
        value = fn(*args)
        guard()
        return value

    content = authorities.content.passages

    def validate(rendered, blocks):
        if tuple(p.block for p in rendered.placements) != blocks:
            raise ValueError('Renderer dropped, moved or renamed a requested block')
        cursor = 0
        for p in rendered.placements:
            guard()
            if (any(type(v) is not int for v in (p.start, p.end, p.block_start, p.block_end)) or
                    not cursor <= p.block_start <= p.start < p.end <= p.block_end <= len(rendered.prompt)
                    or rendered.prompt[p.start:p.end] != content[p.block.passage_id].text):
                raise ValueError('Renderer truncated, altered or overlapped original passage text')
            cursor = p.block_end
        total = call(services.count_tokens, rendered.prompt)
        if type(total) is not int or total < 0:
            raise ValueError('Invalid full-prompt token count')
        return total

    try:
        if not isfinite(deadline) or arm not in ('W', 'G'):
            raise ValueError('Invalid deadline or arm')
        guard()
        catalog = request.et25.catalog
        graph = authorities.graph.graph
        expected_versions = Versions(catalog.corpus_version, catalog.graph_version, authorities.content.digest,
                                     graph.receipt, services.renderer_id, services.tokenizer_id)
        if (request.graph is not graph or authorities.content.catalog != catalog or direct.versions != expected_versions
                or not all(isinstance(x, str) and x.strip() for x in (services.scorer_id, services.renderer_id, services.tokenizer_id))):
            raise ValueError('Unbound baseline or unverified artifact versions')
        if acquisition.provenance_errors or acquisition.status == 'provenance_error':
            raise ValueError('Acquisition reported a provenance integrity failure')
        if acquisition.status not in ('complete', 'budget_censored', 'no_neighbors'):
            return finish('acquisition_unavailable')
        limit = policy.w_row_limit if arm == 'W' else min(600, request.budget.arcs)
        candidate_limit = min(40, request.budget.candidates)
        if (not 0 <= acquisition.examined <= limit or not len(acquisition.candidates) <= acquisition.evaluated <= candidate_limit):
            return finish('acquisition_budget_fallback')

        ranked = direct.ranked
        blocks = tuple(p.block for p in direct.rendered.placements)
        ranked_ids = tuple(item.passage.passage_id for item in request.et25.ranking)
        if (ranked != ranked_ids or len(ranked) > 10 or len(set(ranked)) != len(ranked)
                or len({b.passage_id for b in blocks}) != len(blocks) or len({b.block_id for b in blocks}) != len(blocks)
                or any(b.passage_id not in ranked or not b.block_id for b in blocks)
                or any(content[key].passage.document not in request.scope for key in ranked)
                or type(direct.tokens) is not int or validate(direct.rendered, blocks) != direct.tokens or direct.tokens > 4096):
            raise ValueError('Invalid frozen direct snapshot')
        protected_ranks, protected_blocks = ranked[:5], blocks[:5]
        protected_ids = set(protected_ranks) | {p.passage_id for p in protected_blocks}
        protected_text = tuple(direct.rendered.prompt[p.block_start:p.block_end] for p in direct.rendered.placements[:5])
        target_ids = {t.key for t in (*request.decision.targets.entities, *request.decision.targets.relations) if t.reliable}

        # Authenticate the entire acquisition before any tentative edit or score call.
        endorsed = {}
        for c in acquisition.candidates:
            source = call(authorities.candidate, request, acquisition, c, arm)
            key = source.passage.passage_id
            if key in endorsed:
                raise ValueError('Duplicate acquisition candidate identity')
            endorsed[key] = { (c.evidence.start, c.evidence.end),
                             *((item.evidence.start, item.evidence.end) for item in c.supporting_proofs) }

        scores, facts, representations = {}, {}, {}
        for key in (*ranked, *(key for key in endorsed if key not in ranked)):
            p = content[key]
            value = call(services.score, request.question, p)
            scores[key] = float(value) if type(value) in (int, float) and isfinite(value) else None
            assessment = call(services.assess, request.question, p)
            if (type(assessment.complete) is not bool or not assessment.targets <= target_ids
                    or any(type(a) is not int or type(b) is not int or not 0 <= a < b <= len(p.text)
                           for a,b in assessment.relevant_spans)):
                raise ValueError('Invalid query-scoped assessment')
            facts[key] = assessment
            representations[key] = call(_representation, p.text)

        def anchors(key, spans):
            p = content[key].passage
            return {(p.document, p.start+a, p.start+b) for a,b in spans}

        remaining = set(endorsed)
        changes, current = 0, direct
        while remaining and changes < 2:
            guard()
            context_ids = tuple(p.passage_id for p in blocks)
            known_targets = set().union(*(facts[key].targets for key in context_ids))
            known_anchors = set().union(*(anchors(key, facts[key].relevant_spans) for key in context_ids))
            for key in context_ids:
                p = content[key].passage
                known_anchors.add((p.document, p.start, p.end))
            known_anchors.update(anchor for key in context_ids if key in endorsed for anchor in anchors(key, endorsed[key]))
            complete = all(facts[k].complete for k in context_ids)
            options = []
            for key in sorted(remaining):
                guard()
                p = content[key].passage
                evidence_anchors = anchors(key, endorsed[key]) | {(p.document, p.start, p.end)}
                novelty = 1 - max((_similarity(representations[key], representations[c]) for c in context_ids), default=0)
                new_targets = tuple(sorted(facts[key].targets - known_targets)) if complete else ()
                new_anchors = tuple(sorted(anchors(key, endorsed[key] & set(facts[key].relevant_spans)) - known_anchors)) if complete else ()
                score = scores[key]
                reason = None
                if key in ranked:
                    reason = 'duplicate_passage'
                elif evidence_anchors & known_anchors or novelty <= 0 or novelty < policy.novelty_floor:
                    reason = 'redundant_evidence'
                elif score is None or score < policy.relevance_floor:
                    reason = 'relevance_unavailable_or_below_floor'
                elif not facts[key].complete or not (new_targets or new_anchors):
                    reason = 'complement_not_established'
                proposal = AdmissionEvent(key, reason or 'eligible', score, novelty, new_targets, new_anchors)
                if reason:
                    events.append(proposal)
                    remaining.remove(key)
                else:
                    options.append(proposal)
            if not options:
                break
            # Every eligible option has a verified new target or anchor, then rank by R, N and canonical ID.
            option = min(options, key=lambda x: (-x.relevance, -x.novelty, x.passage_id))
            key = option.passage_id
            remaining.remove(key)
            victim = None
            if len(ranked) == 10:
                victim = next((k for k in reversed(ranked) if k in direct.ranked and k not in protected_ids), None)
                if victim is None:
                    events.append(AdmissionEvent(key, 'no_unprotected_direct_slot'))
                    continue
                if scores[victim] is None or option.relevance < scores[victim] + policy.replacement_margin:
                    events.append(AdmissionEvent(key, 'replacement_score_unavailable_or_margin_not_met', victim=victim))
                    continue
                surviving = set().union(*(facts[k].targets for k in context_ids if k != victim), facts[key].targets)
                if (not facts[victim].complete or not facts[victim].targets <= surviving):
                    events.append(AdmissionEvent(key, 'unique_or_indeterminate_coverage', victim=victim))
                    continue
            proposed_rank = tuple(key if k == victim else k for k in ranked) if victim else (*ranked, key)
            candidate_block = Block(key, f'extra:{key}')
            proposed_blocks = tuple(candidate_block if b.passage_id == victim else b for b in blocks)
            if candidate_block not in proposed_blocks:
                proposed_blocks = (*proposed_blocks, candidate_block)
            if (proposed_rank[:len(protected_ranks)] != protected_ranks or
                    proposed_blocks[:len(protected_blocks)] != protected_blocks or len(proposed_blocks) > 10 or
                    len({b.block_id for b in proposed_blocks}) != len(proposed_blocks)):
                raise ValueError('Protected-prefix or block identity violation')
            rendered = call(services.render, request.question, tuple((b, content[b.passage_id]) for b in proposed_blocks))
            tokens = validate(rendered, proposed_blocks)
            if tuple(rendered.prompt[p.block_start:p.block_end] for p in rendered.placements[:len(protected_blocks)]) != protected_text:
                raise ValueError('Renderer changed a protected fitted block')
            if tokens > 4096:
                events.append(AdmissionEvent(key, 'token_budget', victim=victim))
                continue
            ranked, blocks = proposed_rank, proposed_blocks
            current = Snapshot(ranked, rendered, tokens, direct.versions)
            changes += 1
            events.append(AdmissionEvent(key, 'staged', option.relevance, option.novelty, option.new_targets, option.new_anchors, victim))

        if validate(current.rendered, blocks) != current.tokens or current.tokens > 4096:
            raise ValueError('Final token recount mismatch')
        guard()
        return finish('integrated' if changes else 'no_admission', current, changes)
    except _Expired:
        return finish('deadline_fallback')
    except Exception as exc:
        events.append(AdmissionEvent('', f'integrity_or_callback_error:{type(exc).__name__}'))
        return finish('integrity_fallback')
