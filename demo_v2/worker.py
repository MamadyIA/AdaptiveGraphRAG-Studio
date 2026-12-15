"""Run one allowed question and one frozen V2 configuration in a local CPU process."""

from collections import Counter
import csv
from hashlib import file_digest, sha256
import io
import json
import os
from pathlib import Path
import sys
from time import perf_counter
from types import ModuleType
from unittest.mock import patch
from zipfile import ZipFile

from .archive import ARCHIVE_SHA256, ARMS, archived_study


ROOT = Path(__file__).resolve().parents[1]
ENGINE_PINS = {
    'feasibility': '7ac88e97cf722b34814f3229b6c744e3f038c273ac8c0c91db1edbd3bea00162',
    'run_experiment': 'b8600dcd12968251cfcd512094b56f1321a04682fc680eb2f7c5875a1c0b133f',
}


def file_sha(path):
    with path.open('rb') as handle:
        return file_digest(handle, 'sha256').hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def passage_alias(pid):
    return sha256(('AGR-V2-005-FINAL:' + pid).encode()).hexdigest()[:20]


def experiment(path, work):
    require(file_sha(path) == ARCHIVE_SHA256, 'Unverified scientific archive')
    with ZipFile(path) as archive:
        model_pins = json.loads(archive.read('local_input_verification/ARTIFACT_HASHES.json'))
        for name, expected in ENGINE_PINS.items():
            source = archive.read(f'tools/{name}.py')
            require(sha256(source).hexdigest() == expected, 'Unverified experimental module')
            module = ModuleType(name)
            module.__file__ = str(work / f'{name}.py')
            sys.modules[name] = module
            exec(compile(source, module.__file__, 'exec'), module.__dict__)
    sys.modules['feasibility'].OUT = work
    (work / 'local_only').mkdir()
    return sys.modules['run_experiment'], model_pins


def allowed_question(bundle, retrieval, case, qid, member):
    # An exact allowlist match precedes selecting the question. The separate blind
    # reservation check uses only IDs from sealed mappings, never judgments or answers.
    mapping = json.loads(bundle.read('semantic_evaluation/human_evaluation_v1/private_mapping.json'))
    review_ids = {item for entry in mapping.values() for item in entry['cases']}
    raw_generation = bundle.read('archives/generation_cuda_39bd153b0fc72999.zip')
    with ZipFile(io.BytesIO(raw_generation)) as generation:
        reserved = {r['uid'] for r in csv.DictReader(io.StringIO(generation.read('review_mapping.csv').decode()))
                    if r['review_id'] in review_ids}
    require(len(reserved) == 16 and len(review_ids) == 96, 'Invalid reservation mapping')
    selected = [r for r in json.loads(member(retrieval, 'test_questions.json'))
                if r['uid'] not in reserved and qid(r['uid']) == case]
    require(len(selected) == 1, 'Question unavailable')
    return {key: selected[0][key] for key in ('uid', 'question', 'domain', 'label', 'source')}


def load_inputs(exp, alias, model_pins):
    f = exp.f
    require(file_sha(f.BUNDLE) == f.EXPECTED_BUNDLE_SHA256, 'Modified Studio bundle')
    with ZipFile(f.BUNDLE) as bundle:
        raw = bundle.read(f.RETRIEVAL_ARCHIVE)
        require(f.digest(raw) == f.RETRIEVAL_HASH, 'Modified retrieval archive')
        with ZipFile(io.BytesIO(raw)) as retrieval:
            case = allowed_question(bundle, retrieval, alias, f.qid, f.member)
            domain = case['domain']
            names = ('chunks.parquet', 'embeddings.npy', f'faiss_rows_{domain}.npy', f'faiss_{domain}.index')
            assets = {name: f.member(retrieval, name) for name in names}
    chunks = f.read_table(io.BytesIO(assets['chunks.parquet'])).to_pylist()
    embeddings = f.array(assets['embeddings.npy'])
    local = ROOT / 'models/live_retrieval'
    for component in ('embedding', 'tokenizer'):
        for name, pin in model_pins[component]['files'].items():
            require(f.asset_record(local / component / name, pin['sha256']) == pin, 'Invalid model file')
    return case, assets, chunks, embeddings, local


def traced_graph(exp, model, case, outcome, request, acquisition, hub_threshold):
    graph = model['graph']
    passage_nodes = {p.passage_id: str(p.node) for p in graph.catalog.passages}
    ranks = {passage_nodes[pid]: i for i, pid in enumerate(outcome['ranking'], 1)}
    entity_labels = {node: label for label, candidates in model['names'].items() for node, _ in candidates}
    arm = outcome['arm']
    if arm == 'V':
        seeds = [passage_nodes[p] for p in case['vector'][:6]]
    elif arm in ('E', 'P'):
        et25 = case['et25']
        seeds = [str(i) for i in exp.readout(et25.restart_distribution, model['passage_nodes'])[:6]]
    else:
        seeds = [] if request is None else [node for node, _ in request.decision.eligible_seeds[:4]]

    paths = []
    edges = {}
    nodes = set(ranks) | set(seeds)
    if acquisition is not None and arm in ('G', 'G-noHub'):
        seen = set()
        traces = sorted((event for event in acquisition.events if event.path),
                        key=lambda event: (-len(event.path), event.identity, event.seed))
        for event in traces:
            ids = tuple(edge.row_id for edge in event.path)
            if ids in seen:
                continue
            seen.add(ids)
            chain = [event.path[0].source, *(edge.target for edge in event.path)]
            paths.append({'nodes': chain, 'reason': event.reason, 'length': len(ids),
                          'kinds': [edge.kind for edge in event.path]})
            nodes.update(chain)
            edges.update({edge.row_id: (edge, True) for edge in event.path})
            if len(paths) == 14:
                break

    roots = seeds[:3] or list(ranks)[:3]
    for root in roots:
        neighborhood = sorted(graph.adjacency[root], key=lambda edge: (-graph.degrees[edge.target], edge.row_id))
        visited_peers = set()
        for edge in neighborhood:
            if edge.target in visited_peers:
                continue
            visited_peers.add(edge.target)
            if len(visited_peers) > 4:
                break
            nodes.add(edge.target)
            edges.setdefault(edge.row_id, (edge, False))

    position = {node: i for i, node in enumerate(dict.fromkeys((*seeds, *ranks, *sorted(nodes))))}
    return dict(path_samples=paths, seeds=seeds, hub_threshold=hub_threshold,
                nodes=[dict(id=node, label=entity_labels.get(node, f'Passage {ranks[node]}' if node in ranks else 'Passage'),
                            degree=graph.degrees[node], seed=node in seeds, rank=ranks.get(node),
                            kind='entity' if node in entity_labels else 'passage', hub=graph.degrees[node] >= hub_threshold)
                       for node in position],
                edges=[dict(source=edge.source, target=edge.target, kind=edge.kind, explored=traced,
                            predicate=edge.predicate) for edge, traced in edges.values()])


def run(alias, arm, source, work):
    setup_start = perf_counter()
    study = archived_study()
    require(arm in ARMS and alias in study['parameters']['evaluation'], 'Invalid case or configuration')
    os.environ.update(AGR_FEASIBILITY_REPO=str(ROOT), HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
                      HF_HUB_DISABLE_TELEMETRY='1', TOKENIZERS_PARALLELISM='false')
    exp, model_pins = experiment(source, work)
    import faiss
    import spacy
    import torch
    from sentence_transformers import SentenceTransformer
    from transformers import AutoTokenizer
    from rag_engine.frozen_core import QUERY_INSTRUCTION, build_messages

    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    faiss.omp_set_num_threads(4)
    item, data, table, matrix, local = load_inputs(exp, alias, model_pins)
    encoder = SentenceTransformer(str(local / 'embedding'), device='cpu', local_files_only=True,
                                  trust_remote_code=False, model_kwargs={'use_safetensors': True})
    encoder.eval()
    nlp = spacy.load('en_core_web_sm')
    require(nlp.meta['version'] == '3.8.0', 'Invalid spaCy model')
    tokenizer = AutoTokenizer.from_pretrained(str(local / 'tokenizer'), local_files_only=True, trust_remote_code=False)
    model = exp.model_scope(item['domain'], exp.Prompt(tokenizer, build_messages),
                            ROOT / 'data/graph_lab_v1/lab.sqlite', ROOT / 'data/graph_lab_spacy_v1/graph.sqlite',
                            data, table, matrix)
    # The qualified two-second deadline applies to a warm request. Initialization
    # is measured separately and this unrelated sentence is never used for retrieval.
    encoder.encode([QUERY_INSTRUCTION + 'This sentence initializes the local CPU runtime.'],
                   normalize_embeddings=True, convert_to_numpy=True, prompt='', show_progress_bar=False)
    nlp('This sentence initializes the local tokenizer and syntactic parser.')
    setup_ms = 1000 * (perf_counter() - setup_start)
    case = exp.context(item, model, encoder, nlp, table, matrix, QUERY_INSTRUCTION)

    admission = []
    if arm in ('V', 'E', 'P'):
        outcome = exp.baseline(case, model, arm)
        request = acquisition = None
    else:
        captured = {}
        prepare = exp.binding.prepare_request
        validate = exp.binding.validate_acquisition
        plan = exp.binding.plan

        def record_request(*args, **kwargs):
            value = prepare(*args, **kwargs)
            captured['request'] = value
            return value

        def record_acquisition(request, name, acquisition, limit):
            value = validate(request, name, acquisition, limit)
            captured['acquisition'] = acquisition
            return value

        def record_plan(*args, **kwargs):
            value = plan(*args, **kwargs)
            admission.extend(dict(passage=passage_alias(event.passage_id), reason=event.reason,
                                  relevance=event.relevance, novelty=event.novelty)
                             for event in value.events if event.passage_id)
            return value

        policy = exp.Policy(*study['parameters']['thresholds'], study['parameters']['w_rows'])
        nohub = exp.nohub_function() if arm == 'G-noHub' else None
        with patch.object(exp.binding, 'prepare_request', record_request), patch.object(
                exp.binding, 'validate_acquisition', record_acquisition), patch.object(exp.binding, 'plan', record_plan):
            outcome = exp.adaptive(case, model, policy, arm, nohub)
        request, acquisition = captured.get('request'), captured.get('acquisition')

    topology = study['topology'][item['domain']]
    visualization = traced_graph(exp, model, case, outcome, request, acquisition, topology['degree_p99'])
    shown = []
    for rank, pid in enumerate(outcome.pop('ranking'), 1):
        p = model['authorities'].content.passages[pid]
        shown.append(dict(rank=rank, id=passage_alias(pid),
                          document=p.passage.document, excerpt=p.text[:420], truncated=len(p.text) > 420,
                          fitted=pid in outcome['fitted']))
    del outcome['fitted']
    reasons = Counter(event.reason for event in acquisition.events) if acquisition is not None else Counter()
    return dict(origin='interactive', case=alias, arm=arm, question=item['question'], domain=item['domain'],
                label=item['label'], setup_ms=round(setup_ms), topology=topology, graph=visualization,
                passages=shown, trace_reasons=dict(reasons), admission=admission, outcome=outcome)


if __name__ == '__main__':
    case_id, configuration, archive, scratch = sys.argv[1:]
    workdir = Path(scratch)
    (workdir / 'response.json').write_text(json.dumps(run(case_id, configuration, Path(archive), workdir),
                                                    ensure_ascii=False, allow_nan=False), encoding='utf-8')
