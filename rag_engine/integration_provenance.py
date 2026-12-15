"""Trust-bound source text and admission receipts for experimental integration."""

from dataclasses import dataclass
from hashlib import sha256
import json
from types import MappingProxyType
from typing import Mapping

from .et25 import Passage, PassageCatalog
from .network_exploration import Acquisition, Candidate, Evidence, GraphIndex, Incidence, Request
from .w_provenance import WIndexBinding, WSourceIndex


@dataclass(frozen=True, slots=True)
class SourcePassage:
    passage: Passage
    text: str
    sha256: str


def _unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('Duplicate key in passage source index')
    return obj


@dataclass(frozen=True, slots=True, init=False)
class ContentIndex:
    catalog: PassageCatalog
    digest: str
    passages: Mapping[str, SourcePassage]

    def __init__(self, contents: bytes, catalog: PassageCatalog, *, trusted_sha256: str):
        if not isinstance(contents, bytes) or sha256(contents).hexdigest() != trusted_sha256:
            raise ValueError('Passage content digest mismatch')
        data = json.loads(contents, object_pairs_hook=_unique_object)
        if (data['corpus_version'], data['domain']) != (catalog.corpus_version, catalog.domain):
            raise ValueError('Passage content corpus/domain mismatch')
        canonical = {p.passage_id: p for p in catalog.passages}
        passages = {}
        for row in data['passages']:
            key = row['passage_id']
            p = canonical[key]
            text = row['text']
            digest = sha256(text.encode('utf-8')).hexdigest()
            if (key in passages or row['document'] != p.document or type(row['start']) is not int or type(row['end']) is not int
                    or row['start'] != p.start or row['end'] != p.end
                    or len(text) != p.end - p.start or digest != row['sha256']):
                raise ValueError('Passage source identity, offsets or text digest mismatch')
            passages[key] = SourcePassage(p, text, digest)
        object.__setattr__(self, 'catalog', catalog)
        object.__setattr__(self, 'digest', trusted_sha256)
        object.__setattr__(self, 'passages', MappingProxyType(passages))


@dataclass(frozen=True, slots=True, init=False)
class TrustedGraph:
    """Offline index of rows from a graph adapter trusted by the orchestrator."""

    graph: GraphIndex
    rows: Mapping[str, Incidence]

    def __init__(self, graph: GraphIndex, *, expected_receipt: str):
        if not expected_receipt or graph.receipt != expected_receipt:
            raise ValueError('Graph receipt mismatch')
        rows = {}
        for node, incidences in graph.adjacency.items():
            for edge in incidences:
                if edge.source != node or edge.row_id in rows:
                    raise ValueError('Invalid graph row identity')
                rows[edge.row_id] = edge
        object.__setattr__(self, 'graph', graph)
        object.__setattr__(self, 'rows', MappingProxyType(rows))


@dataclass(frozen=True, slots=True)
class Authorities:
    content: ContentIndex
    graph: TrustedGraph
    w_index: WSourceIndex | None = None
    w_binding: WIndexBinding | None = None

    def evidence(self, receipt: Evidence, scope: frozenset[str]):
        item = self.content.passages[receipt.passage]
        if (item.passage.document not in scope or not isinstance(receipt.source, str) or not receipt.source.strip()
                or type(receipt.start) is not int or type(receipt.end) is not int
                or not 0 <= receipt.start < receipt.end <= len(item.text)):
            raise ValueError('Invalid or out-of-scope evidence span')
        return item

    def _graph_path(self, request, seed, path, evidence):
        graph = self.graph.graph
        if (not path or len(path) > min(2, request.budget.depth) or path[0].source != seed or path[-1].evidence != evidence
                or (seed, graph.documents.get(seed)) not in request.decision.eligible_seeds):
            raise ValueError('Unbound graph path or unauthorized seed')
        node = seed
        for edge in path:
            if self.graph.rows.get(edge.row_id) != edge or edge.source != node or edge.evidence is None:
                raise ValueError('Graph path differs from the trusted incidence rows')
            item = self.evidence(edge.evidence, request.scope)
            if graph.documents[edge.source] != item.passage.document or graph.documents[edge.target] != item.passage.document:
                raise ValueError('Graph incidence crosses its evidence document')
            node = edge.target

    def _w_row(self, request, acquisition, channel, evidence):
        index, binding = self.w_index, self.w_binding
        if index is None or binding is None or not index.matches(binding, request.et25.catalog.corpus_version):
            raise ValueError('Authenticated W index or binding unavailable')
        if acquisition.w_index_receipt != (index.digest, index.index_version, index.channel_versions):
            raise ValueError('Acquisition W index receipt mismatch')
        row = index.rows.get(evidence.source)
        item = self.evidence(evidence, request.scope)
        if row is None or (row.channel, row.passage, row.document, row.start, row.end) != (
                channel, evidence.passage, item.passage.document, evidence.start, evidence.end):
            raise ValueError('W evidence differs from the authenticated source row')

    def candidate(self, request: Request, acquisition: Acquisition, candidate: Candidate, arm: str):
        item = self.evidence(candidate.evidence, request.scope)
        catalog = self.content.catalog
        if candidate.passage != item.passage or (candidate.corpus_version, candidate.graph_version) != (
                catalog.corpus_version, catalog.graph_version):
            raise ValueError('Candidate identity or version mismatch')

        def verify(channel, evidence, seed, path):
            if evidence is None or evidence.passage != candidate.passage.passage_id:
                raise ValueError('Evidence does not support the supplied passage identity')
            if arm == 'G' and channel == 'graph':
                self._graph_path(request, seed, path, evidence)
            elif arm == 'W' and channel in ('vector', 'entity', 'triplet') and seed is None and not path:
                self._w_row(request, acquisition, channel, evidence)
            else:
                raise ValueError('Candidate channel does not match its acquisition arm')

        verify(candidate.channel, candidate.evidence, candidate.seed, candidate.path)
        for proof in candidate.supporting_proofs:
            if proof.passage != candidate.passage:
                raise ValueError('Supporting receipt passage mismatch')
            verify(proof.channel, proof.evidence, proof.seed, proof.path)
        return item
