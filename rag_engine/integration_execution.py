"""Single-use, opt-in execution binding for the experimental integration planner."""

from dataclasses import asdict, dataclass, fields, replace
from hashlib import sha256
from itertools import islice
import json
from math import isfinite
from threading import Lock
from time import monotonic

import numpy as np

from .acquisition_validation import InvalidAcquisition, validate_acquisition
from .information_gap import DirectContext, ExplorationBudget
from .integration_provenance import Authorities
from .network_exploration import Acquisition, Request, acquire_wider_direct, explore, prepare_request
from .protected_integration import Plan, Policy, Services, Snapshot, Versions, plan, remaining_acquisition_budget


def _json_default(value):
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    raise TypeError(f'Unsupported execution identity type: {type(value).__name__}')


def _digest(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(',', ':'), default=_json_default).encode('utf-8')
    return sha256(data).hexdigest()


def _retrieval_identity(result):
    values = {}
    for field in fields(result):
        value = getattr(result, field.name)
        if isinstance(value, np.ndarray):
            value = (value.dtype.str, value.shape, sha256(value.tobytes()).hexdigest())
        elif hasattr(value, '__dataclass_fields__'):
            value = asdict(value)
        elif isinstance(value, tuple):
            value = [asdict(item) for item in value]
        values[field.name] = value
    return _digest(values)


@dataclass(frozen=True, slots=True)
class PreparedExecution:
    request: Request
    direct: Snapshot
    arm: str
    started: float
    deadline: float
    requested_budget: ExplorationBudget
    identity: str


@dataclass(frozen=True, slots=True)
class AcquisitionReceipt:
    identity: str
    arm: str
    trace_sha256: str | None
    acquisition: Acquisition | None
    failure: str | None = None


@dataclass(frozen=True, slots=True)
class ScoringTrace:
    started: int = 0
    completed: int = 0
    distinct_passages: tuple[str, ...] = ()
    late_completed: int = 0


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    plan: Plan
    scoring: ScoringTrace
    reason: str | None = None


class ExecutionOrchestrator:
    """Own one experimental execution in a trusted process."""

    def __init__(self, *, authorities: Authorities, services: Services, policy: Policy,
                 w_provider=None, enabled=False, clock=monotonic):
        if type(enabled) is not bool:
            raise ValueError('Expected an explicit integration enable flag')
        self._authorities = authorities
        self._services = services
        self._policy = policy
        self._w_provider = w_provider
        self._enabled = enabled
        self._clock = clock
        self._prepared = self._issued = None
        self._phase = 'new'
        self._lock = Lock()

    def _identity(self, prepared):
        request = prepared.request
        w_binding = self._authorities.w_binding
        return _digest({
            'contract': 'AGR-ARCH-V2-004-I-R1', 'question': request.question,
            'et25': _retrieval_identity(request.et25), 'direct': asdict(prepared.direct),
            'scope': sorted(request.scope), 'decision': request.decision.to_dict(),
            'bindings': request.bindings, 'graph_receipt': request.graph.receipt,
            'w_index': asdict(w_binding) if w_binding is not None else None,
            'requested_budget': asdict(prepared.requested_budget), 'effective_budget': asdict(request.budget),
            'arm': prepared.arm, 'started': prepared.started, 'deadline': prepared.deadline,
            'policy': asdict(self._policy), 'scorer': self._services.scorer_id, 'enabled': self._enabled,
        })

    def prepare(self, question, et25, direct: Snapshot, *, arm, document_scope, budget, deadline,
                entity_matches=(), relations=(), extractor=None, entities_complete=False,
                relations_complete=False, evidence_anchors=None, expected_decision=None):
        with self._lock:
            if self._phase != 'new':
                raise ValueError('Orchestrator already initialized')
            self._phase = 'preparing'
        started = self._clock()
        if arm not in ('W', 'G') or not isfinite(deadline) or not isfinite(started):
            raise ValueError('Invalid arm or deadline')
        if type(entities_complete) is not bool or type(relations_complete) is not bool:
            raise ValueError('Expected explicit boolean context completeness')
        if any(value is not None and (type(value) is not int or value < 0) for value in (
                budget.depth, budget.nodes, budget.arcs, budget.candidates, budget.remaining_ms)):
            raise ValueError('Invalid requested exploration budget')
        scope = frozenset(document_scope)
        content = self._authorities.content
        graph = self._authorities.graph.graph
        services = self._services
        versions = Versions(et25.catalog.corpus_version, et25.catalog.graph_version, content.digest,
                            graph.receipt, services.renderer_id, services.tokenizer_id)
        fitted = tuple(placement.block.passage_id for placement in direct.rendered.placements)
        if (direct.versions != versions or et25.catalog != content.catalog
                or direct.ranked != tuple(row.passage.passage_id for row in et25.ranking)
                or not set(fitted) <= set(direct.ranked) or len(set(fitted)) != len(fitted)
                or any(pid not in content.passages or content.passages[pid].passage.document not in scope
                       for pid in direct.ranked)):
            raise ValueError('Direct snapshot, ranking, versions or scope mismatch')
        if self._enabled and self._clock() < deadline:
            blocks = tuple((p.block, content.passages[p.block.passage_id]) for p in direct.rendered.placements)
            if services.render(question, blocks) != direct.rendered:
                raise ValueError('Direct render does not match the exact question and fitted blocks')
        effective = remaining_acquisition_budget(budget, deadline, clock=lambda: started)
        context = DirectContext(fitted, entities_complete, relations_complete,
                                None if evidence_anchors is None else tuple(evidence_anchors))
        if not self._enabled or self._clock() >= deadline:
            # Prepare stays usable as a rollback handle without starting the extractor.
            extractor = None
            entity_matches = relations = ()
        request = prepare_request(question, et25, graph, document_scope=scope, context=context, budget=effective,
                                  entity_matches=entity_matches, relations=relations, extractor=extractor,
                                  expected_decision=expected_decision)
        prepared = PreparedExecution(request, direct, arm, started, deadline, budget, '')
        with self._lock:
            self._prepared = replace(prepared, identity=self._identity(prepared))
            self._phase = 'prepared'
        return self._prepared

    def acquire(self, prepared: PreparedExecution, *, compatibility=None, type_weight=None):
        with self._lock:
            if self._phase != 'prepared' or prepared is not self._prepared:
                raise ValueError('Preparation was not issued for this acquisition')
            self._phase = 'acquiring'
        acquisition = None
        trace_sha = None
        failure = None
        request, arm, deadline = prepared.request, prepared.arm, prepared.deadline
        try:
            if self._identity(prepared) != prepared.identity:
                failure = 'execution_identity_mismatch'
            elif not self._enabled:
                failure = 'disabled'
            elif self._clock() >= deadline:
                failure = 'deadline_fallback'
            elif not request.decision.exploration_eligible:
                failure = 'forbidden_by_decision'
            else:
                # Both qualified engines add remaining_ms to their first clock reading.
                # Reuse the original origin to avoid granting time a second time.
                clock_values = iter((prepared.started,))

                def acquisition_clock():
                    first = next(clock_values, None)
                    return self._clock() if first is None else first

                if arm == 'G':
                    acquisition = explore(request, compatibility=compatibility, type_weight=type_weight,
                                          clock=acquisition_clock)
                else:
                    limit = self._policy.w_row_limit

                    def limited_rows():
                        rows = self._w_provider(prepared)
                        acquisition_deadline = min(deadline, prepared.started + request.budget.remaining_ms / 1000)
                        if self._clock() >= acquisition_deadline:
                            return
                        if rows is None:
                            raise InvalidAcquisition('additional_direct_inputs_unavailable')
                        yield from islice(rows, limit)

                    acquisition = acquire_wider_direct(request, None if self._w_provider is None else limited_rows(),
                                                       source_index=self._authorities.w_index,
                                                       binding=self._authorities.w_binding, clock=acquisition_clock)
                    if acquisition.status in ('complete', 'budget_censored') and acquisition.examined == limit:
                        acquisition = replace(acquisition, status='budget_censored',
                                              limits_hit=tuple(sorted(set(acquisition.limits_hit) | {'direct_provider_row_cap'})))
                if self._clock() >= deadline or acquisition.status == 'deadline_exceeded':
                    failure = 'deadline_fallback'
                else:
                    validate_acquisition(request, arm, acquisition, self._policy.w_row_limit)
                trace_sha = _digest(asdict(acquisition))
        except InvalidAcquisition as error:
            failure = str(error)
        except Exception as error:
            failure = f'acquisition_error:{type(error).__name__}'
        with self._lock:
            self._issued = AcquisitionReceipt(prepared.identity, arm, trace_sha, acquisition, failure)
            self._phase = 'acquired'
        return self._issued

    def integrate(self, prepared: PreparedExecution, receipt: AcquisitionReceipt):
        baseline = self._prepared
        if baseline is None:
            raise ValueError('No direct rollback snapshot has been prepared')
        passages_scored, started, completed, late = set(), 0, 0, 0

        def fallback(status, reason):
            return ExecutionResult(Plan(status, baseline.direct, baseline.direct, self._services.scorer_id),
                                   ScoringTrace(started, completed, tuple(sorted(passages_scored)), late), reason)

        with self._lock:
            if self._phase != 'acquired' or prepared is not baseline or receipt is not self._issued:
                return fallback('execution_binding_fallback', 'foreign_or_consumed_execution')
            self._phase = 'consumed'
        try:
            if self._identity(prepared) != prepared.identity or (receipt.identity, receipt.arm) != (prepared.identity, prepared.arm):
                return fallback('execution_binding_fallback', 'execution_identity_mismatch')
            if receipt.failure is not None:
                statuses = ('disabled', 'deadline_fallback', 'forbidden_by_decision')
                status = receipt.failure if receipt.failure in statuses else 'acquisition_validation_fallback'
                return fallback(status, receipt.failure)
            if self._clock() >= prepared.deadline:
                return fallback('deadline_fallback', 'deadline_before_integration')
            if _digest(asdict(receipt.acquisition)) != receipt.trace_sha256:
                return fallback('execution_binding_fallback', 'acquisition_identity_mismatch')
        except (ValueError, TypeError, AttributeError):
            return fallback('execution_binding_fallback', 'noncanonical_execution')

        def score(question, item):
            nonlocal started, completed, late
            started += 1
            passages_scored.add(item.passage.passage_id)
            value = self._services.score(question, item)
            completed += 1
            late += self._clock() >= prepared.deadline
            return value

        result = plan(prepared.request, prepared.direct, receipt.acquisition, arm=prepared.arm,
                      authorities=self._authorities, services=replace(self._services, score=score),
                      policy=self._policy, deadline=prepared.deadline, enabled=self._enabled, clock=self._clock)
        if self._clock() >= prepared.deadline:
            return fallback('deadline_fallback', 'deadline_before_publication')
        return ExecutionResult(result, ScoringTrace(started, completed, tuple(sorted(passages_scored)), late))
