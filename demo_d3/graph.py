"""PPR and source-backed paths in the two existing graph variants."""

from hashlib import sha256
from itertools import chain

import networkx as nx
import numpy as np

from live_app.settings import BUNDLE, ROOT
from rag_engine import frozen_core as core
from rag_engine.et25_archive import SCI002_SHA256, _arrays, _passage_catalog, _verified_zip
from rag_engine.g5_read_adapter import _connect, load_g5


def g5_support(domain):
    """Use the verified G5 topology and passage catalog, independently of ET25 retrieval."""
    base = ROOT / 'data/graph_lab_v1/lab.sqlite'
    enriched = ROOT / 'data/graph_lab_spacy_v1/graph.sqlite'
    science = ROOT / 'qualification_local/AGR-SCI-002.zip'
    member = f'prive/entrees/{domain}.npz'
    with _verified_zip(science, SCI002_SHA256) as archive:
        digest = sha256(archive.read(member)).hexdigest()
        arrays = _arrays(archive, member, ('passages', 'kind_passage', 'node_doc'))
    catalog = _passage_catalog(BUNDLE, domain, arrays, digest)
    verified = load_g5(catalog, base=base, g5=enriched, sci002=science)
    with _connect(base) as db:
        labels = db.execute(
            "SELECT kind,source,label FROM nodes WHERE domain=? AND (mask & 2)!=0 AND kind!='document' ORDER BY id",
            (domain,),
        ).fetchall()
    passages = {str(p.node): p.passage_id for p in catalog.passages}
    graph = nx.MultiDiGraph()
    nodes = {}
    for position, (kind, source, label) in enumerate(labels):
        node = str(position)
        pid = passages.get(node)
        nodes[node] = f'chunk:{pid}' if pid else f'g5:{node}'
        graph.add_node(nodes[node], kind=kind, label=pid or label, domain=domain, source=source, chunk_id=pid)
    for edge in chain.from_iterable(verified.adjacency.values()):
        if edge.row_id.endswith(':r'):
            continue
        evidence = edge.evidence
        graph.add_edge(nodes[edge.source], nodes[edge.target],
                       kind='mention' if edge.kind == 'mention' else 'syntactic_relation',
                       relation=edge.predicate or 'mentioned_in', chunk_id=evidence.passage,
                       start_char=evidence.start, end_char=evidence.end, receipt=evidence.source)
    with core.temporary_globals({'G_full': graph}):
        index = core.build_graph_index(domain)
    if set(index['chunk_positions']) != set(core.chunk_lookup[core.chunk_lookup.domain == domain].index):
        raise ValueError('Le graphe G5 diverge du corpus vectoriel.')
    return index, graph


def ppr(question, domain, vector, *, index=None):
    """Reuse D2 PPR and its exact personalization with the already computed seeds."""
    def seeds(question, domain, top_k):
        return vector.head(top_k), 0.0

    updates = {'vector_retrieve': seeds}
    if index is not None:
        updates['graph_indexes'] = {domain: index}
    with core.temporary_globals(updates):
        return core.graph_retrieve(question, domain, top_k=core.FINAL_TOP_K, seed_k=core.GRAPH_SEED_K)


def source_paths(graph, vector, candidates, matched_entities, limit):
    """Bounded shortest paths from PPR seeds through edges with verifiable source offsets."""
    from collections import deque

    wanted = {f'chunk:{pid}' for pid in candidates}
    roots = [f'chunk:{pid}' for pid in vector]
    if matched_entities:
        roots.extend(sorted(node for node, attrs in graph.nodes(data=True)
                            if attrs['kind'] == 'entity' and core.normalize_entity(attrs['label']) in matched_entities))
    parents = {node: None for node in roots}
    queue = deque((node, 0) for node in parents)
    paths = {}
    while queue and len(paths) < len(wanted):
        node, depth = queue.popleft()
        if node in wanted:
            cursor, path = node, []
            while parents[cursor] is not None:
                previous, proof = parents[cursor]
                path.append(proof)
                cursor = previous
            paths[node] = list(reversed(path))
        if depth == limit:
            continue
        for neighbor, edges in graph[node].items() if node in graph else ():
            _visit(graph, node, neighbor, edges, parents, queue, depth)
        for neighbor, edges in graph.pred[node].items() if node in graph else ():
            _visit(graph, neighbor, node, edges, parents, queue, depth, reverse=True)
    return {node.removeprefix('chunk:'): path for node, path in paths.items()}


def _visit(graph, origin, destination, edges, parents, queue, depth, *, reverse=False):
    previous, neighbor = (destination, origin) if reverse else (origin, destination)
    if neighbor in parents:
        return
    for edge in edges.values():
        pid, lo, hi = (edge[name] for name in ('chunk_id', 'start_char', 'end_char'))
        row = core.chunk_lookup.loc[pid]
        if (not 0 <= lo < hi <= len(row.text)
                or {graph.nodes[node]['source'] for node in (origin, destination)} != {row.source}
                or ('evidence' in edge and edge['evidence'] != row.text[lo:hi])):
            continue
        proof = {
            'from': origin, 'to': destination, 'from_label': graph.nodes[origin]['label'],
            'to_label': graph.nodes[destination]['label'], 'kind': edge['kind'],
            'predicate': edge['relation'], 'passage_id': pid, 'document': row.source,
            'start': int(row.start_char) + lo, 'end': int(row.start_char) + hi,
            'receipt': edge.get('receipt', 'archives vérifiées G1'),
        }
        parents[neighbor] = previous, proof
        queue.append((neighbor, depth + 1))
        return


def common_relevance(question, domain, ids):
    query = core.embedding_model.encode(
        [core.QUERY_INSTRUCTION + question.strip()], normalize_embeddings=True,
        convert_to_numpy=True, prompt='', show_progress_bar=False,
    )[0]
    rows = core.index_rows[domain]
    index = core.faiss_indexes[domain]
    output = {}
    for pid in ids:
        position = core.chunk_lookup.index.get_loc(pid)
        local = int(np.searchsorted(rows, position))
        if local < len(rows) and rows[local] == position:
            output[pid] = float(index.reconstruct(local) @ query)
    return output
