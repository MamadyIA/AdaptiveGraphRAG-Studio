"""Read-only ET25 adapters for the sealed English research archives."""

from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import io
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from .config import BASE, EXPECTED_BUNDLE_SHA256
from .et25 import EntityCandidate, Passage, PassageCatalog, QuerySignals, TripletCandidate, VectorHit, _identifier


SCI002_SHA256 = '36422cac2eafe4f7c18f6501c91f9f19a8e11274670bd728d6bee8611ec0d50d'
SCI002B_SHA256 = 'c51700c5d33c30ac9b0a2812922df1a77164bb6855b3649566784de91cc28023'
RETRIEVAL_ARCHIVE = 'archives/AdaptiveGraphRAG_Resultats_Complets.zip'


@contextmanager
def _verified_zip(path: Path, expected: str):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f'Archive SHA-256 mismatch: {path.name}')
    with ZipFile(io.BytesIO(raw)) as archive:
        yield archive


def _arrays(archive, name, keys):
    with np.load(io.BytesIO(archive.read(name)), allow_pickle=False) as source:
        return {key: source[key] for key in keys}


def _coordinates(values, name, *, columns=None, upper=None):
    if values.dtype.kind not in 'iu':
        raise ValueError(f'Archived {name} must have an integer dtype')
    if (columns is None and values.ndim != 1) or (columns is not None and
            (values.ndim != 2 or values.shape[1] != columns)):
        raise ValueError(f'Archived {name} has invalid coordinate shape')
    if np.any(values < 0) or (upper is not None and np.any(values >= upper)):
        raise ValueError(f'Archived {name} coordinates are out of bounds')


def _passage_catalog(bundle: Path, domain: str, graph, graph_digest: str):
    from pyarrow.parquet import read_table

    with _verified_zip(bundle, EXPECTED_BUNDLE_SHA256) as outer, \
            ZipFile(io.BytesIO(outer.read(RETRIEVAL_ARCHIVE))) as retrieval:
        names = [name for name in retrieval.namelist() if name.endswith('/02_vector_rag/chunks.parquet')]
        if len(names) != 1:
            raise ValueError('Original passage table missing or ambiguous')
        fields = ['chunk_id', 'domain', 'source', 'start_char', 'end_char', 'token_count']
        # Do not deserialize the text column or read any question/evaluation members.
        rows = read_table(io.BytesIO(retrieval.read(names[0])), columns=fields).to_pylist()
    for row in rows:
        _identifier(row['chunk_id'], 'Archived passage ID')
        _identifier(row['domain'], 'Archived passage domain')
        _identifier(row['source'], 'Archived passage document ID')
    selected = sorted((row for row in rows if row['domain'] == domain), key=lambda row: row['chunk_id'])
    nodes = graph['passages']
    if len(rows) != 4319 or len(selected) != len(nodes) or len({row['chunk_id'] for row in rows}) != len(rows):
        raise ValueError('Original passage catalog inventory mismatch')
    documents = {name: i for i, name in enumerate(sorted({row['source'] for row in selected}))}
    if not np.array_equal(graph['node_doc'][nodes], [documents[row['source']] for row in selected]):
        raise ValueError('Passage coordinate documents mismatch')
    passages = tuple(Passage(row['chunk_id'], int(node), row['source'], row['start_char'], row['end_char'], row['token_count'])
                     for node, row in zip(nodes, selected, strict=True))
    return PassageCatalog(domain, BASE['dataset_revision'], graph_digest, len(graph['kind_passage']), passages)


@dataclass(frozen=True)
class ArchivedDomain:
    catalog: PassageCatalog
    question_ids: tuple[str, ...]
    _vectors: dict[str, tuple[VectorHit, ...]]
    _entities: tuple[tuple[int, tuple[int, ...]], ...]
    _entity_scores: np.ndarray
    _triplets: tuple[tuple[tuple[int, int], int, tuple[int, int], tuple[str, ...]], ...]
    _triplet_scores: np.ndarray
    _sources: tuple[str, str, str]

    def signals(self, question_id: str) -> QuerySignals:
        """Resolve an opaque archived signal ID without loading benchmark answers."""
        try:
            vector = self._vectors[question_id]
        except KeyError:
            raise KeyError('Unknown archived question ID in this domain') from None
        row = self.question_ids.index(question_id)
        entity_scores, triplet_scores = self._entity_scores[row], self._triplet_scores[row]
        entities = []
        for index in np.flatnonzero(entity_scores > 0):
            node, mentions = self._entities[index]
            entities.append(EntityCandidate(node, float(entity_scores[index]), mentions))
        triplets = []
        for index in np.flatnonzero(triplet_scores > 0):
            pair, node, span, flags = self._triplets[index]
            triplets.append(TripletCandidate(pair, float(triplet_scores[index]), node, int(index), span, flags))
        return QuerySignals(vector, tuple(entities), tuple(triplets), *self._sources, query_id=question_id)


def load_archived_domain(bundle: Path, sci002: Path, sci002b: Path, domain: str) -> ArchivedDomain:
    """Load one verified historical numeric scope; no reference or model access."""
    if domain not in ('novel', 'medical'):
        raise ValueError('Unknown archived domain')
    graph_member = f'prive/entrees/{domain}.npz'
    score_member = f'prive/index/{domain}-signaux.npz'
    provenance_member = f'prive/provenance/{domain}.npz'
    with _verified_zip(Path(sci002), SCI002_SHA256) as source, _verified_zip(Path(sci002b), SCI002B_SHA256) as signals:
        graph = _arrays(source, graph_member, ('passages', 'kind_passage', 'node_doc', 'mention_src', 'mention_dst', 'seeds'))
        scores = _arrays(signals, score_member, ('qid', 'entity_nodes', 'entity_scores', 'relation_pairs', 'C_BGE'))
        provenance = _arrays(signals, provenance_member, ('passage_position', 'document_index', 'evidence_offset', 'flags', 'flag_names'))
        graph_digest = sha256(source.read(graph_member)).hexdigest()
    passage_nodes, kinds = graph['passages'], graph['kind_passage']
    src, dst = graph['mention_src'], graph['mention_dst']
    entities, pairs = scores['entity_nodes'], scores['relation_pairs']
    sites, offsets, flags = provenance['passage_position'], provenance['evidence_offset'], provenance['flags']
    if kinds.ndim != 1 or kinds.dtype.kind != 'b':
        raise ValueError('Archived node kind mask must be one-dimensional and boolean')
    for name, values in (('passage nodes', passage_nodes), ('mention sources', src),
                         ('mention targets', dst), ('entity nodes', entities)):
        _coordinates(values, name, upper=len(kinds))
    _coordinates(graph['node_doc'], 'node document indices')
    _coordinates(pairs, 'relation endpoints', columns=2, upper=len(kinds))
    _coordinates(sites, 'relation passage positions', upper=len(passage_nodes))
    _coordinates(offsets, 'evidence offsets', columns=2)
    _coordinates(provenance['document_index'], 'relation document indices')
    _coordinates(graph['seeds'], 'vector seed coordinates', columns=3)
    if (len(graph['node_doc']) != len(kinds) or len(src) != len(dst) or flags.dtype.kind != 'b'
            or provenance['flag_names'].ndim != 1 or scores['qid'].ndim != 1):
        raise ValueError('Archived ET25 coordinate metadata has invalid shape or dtype')
    for name in provenance['flag_names']:
        _identifier(name, 'Archived qualifier name')
    qids = tuple(scores['qid'])
    for qid in qids:
        _identifier(qid, 'Archived query ID')
    catalog = _passage_catalog(Path(bundle), domain, graph, graph_digest)
    lengths = np.array([p.end - p.start for p in catalog.passages], dtype=np.intp)
    if (len(offsets) != len(sites) or np.any(offsets[:, 0] >= offsets[:, 1])
            or np.any(offsets[:, 1] > lengths[sites])):
        raise ValueError('Archived relation evidence offsets are outside their passage')
    if (len(qids) != 40 or len(set(qids)) != 40 or len(passage_nodes) != kinds.sum() or not kinds[passage_nodes].all()
            or not np.all(kinds[src] != kinds[dst]) or not np.array_equal(graph['node_doc'][src], graph['node_doc'][dst])
            or len(np.unique(entities)) != len(entities) or kinds[entities].any() or kinds[pairs].any()
            or not np.all(pairs[:, 0] < pairs[:, 1]) or len(pairs) != len(sites)
            or not np.array_equal(graph['node_doc'][passage_nodes[sites]], provenance['document_index'])
            or not np.all(graph['node_doc'][pairs] == provenance['document_index'][:, None])
            or offsets.shape != (len(sites), 2) or flags.shape != (len(sites), len(provenance['flag_names']))
            or scores['entity_scores'].shape != (len(qids), len(entities)) or scores['C_BGE'].shape != (len(qids), len(pairs))
            or not np.isfinite(scores['entity_scores']).all() or not np.isfinite(scores['C_BGE']).all()):
        raise ValueError('Archived ET25 signals and provenance do not align')

    mentions: dict[int, set[int]] = {}
    for entity, passage in zip(np.where(kinds[src], dst, src), np.where(kinds[src], src, dst), strict=True):
        mentions.setdefault(int(entity), set()).add(int(passage))
    entity_coordinates = tuple((int(node), tuple(sorted(mentions.get(node, ())))) for node in entities)
    triplet_coordinates = []
    for pair, site, span, qualifiers in zip(pairs, passage_nodes[sites], offsets, flags, strict=True):
        names = tuple(map(str, provenance['flag_names'][qualifiers]))
        triplet_coordinates.append((tuple(map(int, pair)), int(site), tuple(map(int, span)), names))

    vector_lists: dict[str, list[VectorHit]] = {qid: [] for qid in qids}
    for ordinal, (row, position, rank) in enumerate(graph['seeds']):
        if not 0 <= row < len(qids) or not 0 <= position < len(passage_nodes) or not 1 <= rank <= 10:
            raise ValueError('Invalid archived vector coordinate')
        vector_lists[qids[row]].append(VectorHit(int(passage_nodes[position]), int(rank), ordinal))
    vectors = {qid: tuple(hits) for qid, hits in vector_lists.items()}
    sources = (f'SCI-002:{graph_member}#seeds', f'SCI-002-B:{score_member}#entity_scores; SCI-002:{graph_member}#mentions',
               f'SCI-002-B:{score_member}#C_BGE; {provenance_member}#passage_position')
    scores['entity_scores'].setflags(write=False)
    scores['C_BGE'].setflags(write=False)
    return ArchivedDomain(catalog, qids, vectors, entity_coordinates, scores['entity_scores'],
                          tuple(triplet_coordinates), scores['C_BGE'], sources)
