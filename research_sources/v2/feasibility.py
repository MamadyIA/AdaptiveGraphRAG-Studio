"""Offline, development-only probes. No retrieval arm comparison or answer access."""

import csv
from collections import Counter, defaultdict
import ctypes
from hashlib import file_digest, sha256
import io
from itertools import islice
import json
import os
from pathlib import Path
import platform
import sqlite3
import sys
from time import perf_counter
from zipfile import ZipFile

import numpy as np
from pyarrow.parquet import read_table


OUT = Path(__file__).resolve().parents[1]
ROOT = Path(os.environ.get('AGR_FEASIBILITY_REPO', OUT.parent.parent)).resolve()
sys.path.insert(0, str(ROOT))

from rag_engine.config import BASE, EXPECTED_ANNOTATION_SHA256, EXPECTED_BUNDLE_SHA256
from rag_engine.et25 import retrieve
from rag_engine.et25_archive import RETRIEVAL_ARCHIVE, SCI002_SHA256, SCI002B_SHA256, load_archived_domain
from rag_engine.g5_read_adapter import BASE_HASH, G5_HASH, load_g5
from rag_engine.information_gap import DirectContext, EntityMatch, ExplorationBudget, extract_targets
from rag_engine.network_exploration import DirectCandidate, Evidence, prepare_request
from rag_engine.protected_integration import _representation, _similarity
from rag_engine.w_provenance import WIndexBinding, WSourceIndex


LOCAL = ROOT / 'qualification_local'
BUNDLE = ROOT / 'data/AdaptiveGraphRAG_Studio_Resources.zip'
RETRIEVAL_HASH = '2def97ea59de266d75a38134a2b85dd8136826b5b10151915fc6640c1e025482'
AUTHORIZED_REVIEW = 'c32c4678032fbfa55cae7f864deafb6ebf9b79c89223fcb63fb93bf7d892a68d'
DOMAINS = ('medical', 'novel')
PILOT = {1, 5, 6, 11, 12}
QUOTAS = {'vector': 40, 'entity': 160, 'triplet': 50}
ORDER = tuple(QUOTAS)
PASSAGE_QUOTAS = {'vector': 20, 'entity': 10, 'triplet': 10}
W_SOURCE_PINS = {'medical': '806aae139c4e22e84fb636a9ee65b31dfa7ee39b0de3eec8fda5a27ddff67db3',
                 'novel': '7b9ce654f75fe874218bb8a605811328616095bc4dd4b5072dc88a4674d02b27'}


def checked(condition, message):
    if not condition:
        raise ValueError(message)


def encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()


def digest(value):
    return sha256(value).hexdigest()


def file_sha(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def save(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False)+'\n',
                            encoding='utf-8', newline='\n')


def qid(uid):
    return digest(f'AGR-SCI-001:{uid}'.encode())[:16]


def member(archive, suffix):
    eligible = [n for n in archive.namelist() if n.endswith('/'+suffix)]
    checked(len(eligible) == 1, 'Ambiguous archive member '+suffix)
    return archive.read(eligible[0])


def array(raw):
    return np.load(io.BytesIO(raw), allow_pickle=False)


def milliseconds(start):
    return round((perf_counter()-start)*1000, 3)


def peak_working_set():
    if os.name != 'nt':
        return None

    class Counters(ctypes.Structure):
        _fields_ = [('size', ctypes.c_ulong), ('faults', ctypes.c_ulong),
                    *((name, ctypes.c_size_t) for name in ('peak', 'working', 'peak_paged', 'paged',
                                                          'peak_nonpaged', 'nonpaged', 'pagefile', 'peak_pagefile'))]

    from ctypes import wintypes
    function = ctypes.windll.psapi.GetProcessMemoryInfo
    function.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
    counters = Counters()
    counters.size = ctypes.sizeof(counters)
    return int(counters.peak) if function(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.size) else None


def questions(archive, reserved):
    # Use only membership metadata until the development allowlist is fixed.
    exposed = {}
    history_text = None
    for name in ('test_questions.json', 'calibration_questions.json'):
        raw = json.loads(member(archive, name))
        exposed[name] = [{k: row[k] for k in ('uid', 'domain', 'source', 'label')} for row in raw]
        if name == 'test_questions.json':
            history_text = raw
    history, calibration = exposed.values()
    pilot = {qid(row['uid']) for i, row in enumerate((r for r in history if r['label'] == 'complex_reasoning'), 1)
             if i in PILOT}
    strata = defaultdict(list)
    for row in history:
        if qid(row['uid']) not in pilot and row['uid'] not in reserved:
            strata[row['domain'], row['label']].append(row)
    develop = [row for _, records in sorted(strata.items()) for row in sorted(records, key=lambda r: qid(r['uid']))[:2]]
    checked(len(history) == 80 and len(calibration) == 28 and len(develop) == 16 and len(pilot) == 5,
            'Unexpected historical split counts')
    used = {row['uid'] for row in (*history, *calibration)}
    checked(len(used) == 108, 'Historical cohorts overlap or have duplicate IDs')
    all_rows = list(csv.DictReader(io.StringIO(member(archive, '01_complexity/splits.csv').decode())))
    all_uid = {row['uid'] for row in all_rows}
    checked(used <= all_uid, 'Exposed IDs missing from dataset split inventory')
    documents = {(row['domain'], row['source']) for row in all_rows}
    exposed_docs = {(row['domain'], row['source']) for row in (*history, *calibration)}
    local = OUT / 'local_only'
    local.mkdir(exist_ok=True)
    dev_ids = {row['uid'] for row in develop}
    with (local / 'QUESTION_INVENTORY.tsv').open('w', encoding='utf-8', newline='') as f:
        table = csv.writer(f, delimiter='\t', lineterminator='\n')
        table.writerow(['uid', 'domain', 'document', 'archive_split', 'label', 'observed_exposure'])
        for row in all_rows:
            uid = row['uid']
            group = ('pilot' if qid(uid) in pilot else 'blind_reservation' if uid in reserved else 'development' if uid in dev_ids else
                     'known_exposed' if uid in used else 'no_confirmed_question_exposure')
            table.writerow([uid, row['domain'], row['source'], row['split'], row['label'], group])
    with (local / 'DOCUMENT_INVENTORY.tsv').open('w', encoding='utf-8', newline='') as f:
        table = csv.writer(f, delimiter='\t', lineterminator='\n')
        table.writerow(['domain', 'document', 'known_question_source', 'in_historical_corpus'])
        for domain, doc in sorted(documents):
            table.writerow([domain, doc, (domain, doc) in exposed_docs, True])
    save('SPLIT_COUNTS.json', dict(rows=len(all_rows), unique_uid=len(all_uid), named_exposed=len(used),
                                  other_uid=len(all_uid-used), historical_science=len(history), former_d3=len(calibration),
                                  development_aliases=[qid(r['uid']) for r in develop], pilot_excluded=5,
                                  blind_excluded=len(reserved), pilot_blind_overlap=sum(row['uid'] in reserved and qid(row['uid']) in pilot
                                                                                      for row in history),
                                  exploratory_holdback_history=sum(row['uid'] not in dev_ids|reserved and qid(row['uid']) not in pilot
                                                                    for row in history), docs=len(documents),
                                  exposed_question_docs=len(exposed_docs), remaining_question_docs=len(documents-exposed_docs),
                                  split_counts=dict(Counter(r['split'] for r in all_rows))))
    admitted_text = {row['uid']: row['question'] for row in history_text if row['uid'] in dev_ids}
    return [row | {'question': admitted_text[row['uid']]} for row in develop], documents


def asset_record(path, expected=None):
    actual = file_sha(path)
    checked(expected is None or actual == expected, f'Artifact hash mismatch: {path.name}')
    return {'sha256': actual, 'bytes': path.stat().st_size}


def prepare_assets():
    base = ROOT/'data/graph_lab_v1/lab.sqlite'
    g5 = ROOT/'data/graph_lab_spacy_v1/graph.sqlite'
    receipt = {'bundle': asset_record(BUNDLE, EXPECTED_BUNDLE_SHA256), 'graph_base': asset_record(base, BASE_HASH),
               'graph_g5': asset_record(g5, G5_HASH),
               'SCI002': asset_record(LOCAL/'AGR-SCI-002.zip', SCI002_SHA256),
               'SCI002_B_signals': asset_record(LOCAL/'AGR-SCI-002-B-experiment.zip', SCI002B_SHA256),
               'qualified_R1': asset_record(LOCAL/'AGR-ARCH-V2-004-I-R1-independent-review.zip', AUTHORIZED_REVIEW)}
    for name in ('AGR-SCI-001.zip', 'AGR-SCI-002-C.zip', 'AGR-SCI-003-independent-review.zip',
                 'AGR-SCI-EVAL-001-P-EXP-RUN-independent-review.zip', 'AGR-SCI-EVAL-001-P-RANK-RUN-independent-review.zip'):
        receipt[name] = asset_record(LOCAL/name, (LOCAL/(name+'.sha256')).read_text(encoding='utf-8-sig').split()[0])
    assets = ROOT/'models/live_retrieval'
    model_manifest = json.loads((assets/'manifest.json').read_text(encoding='utf-8'))
    for name, repo, rev in [('embedding', BASE['embedding_model'], BASE['embedding_revision']),
                            ('tokenizer', BASE['llm_model'], BASE['llm_revision'])]:
        pins = model_manifest[name]
        checked((pins['repo'], pins['revision']) == (repo, rev), 'Local model identity mismatch')
        for path, expected in pins['files'].items():
            checked(asset_record(assets/name/path, expected['sha256']) == expected, 'Local model size mismatch')
        receipt[name] = pins
    with ZipFile(BUNDLE) as outer:
        raw = outer.read(RETRIEVAL_ARCHIVE)
        checked(digest(raw) == RETRIEVAL_HASH, 'Retrieval archive hash mismatch')
        receipt['retrieval_zip'] = {'sha256': digest(raw), 'bytes': len(raw)}
        annotations = outer.read('semantic_evaluation/human_evaluation_v1/human_blind_sample_annotations.json')
        checked(digest(annotations) == EXPECTED_ANNOTATION_SHA256, 'Frozen annotation artifact hash mismatch')
        receipt['historic_human_annotations'] = {'sha256': EXPECTED_ANNOTATION_SHA256, 'bytes': len(annotations)}
        for name in (n for n in outer.namelist() if n.endswith('AdaptiveGraphRAG_Evaluation_Semantique.zip')):
            data = outer.read(name)
            receipt['historic_semantic_evaluation'] = {'sha256': digest(data), 'bytes': len(data)}
        mapping = json.loads(outer.read('semantic_evaluation/human_evaluation_v1/private_mapping.json'))
        review_ids = {case for entry in mapping.values() for case in entry['cases']}
        with ZipFile(io.BytesIO(member(outer, 'generation_cuda_39bd153b0fc72999.zip'))) as generation:
            reserved = {row['uid'] for row in csv.DictReader(io.StringIO(generation.read('review_mapping.csv').decode()))
                        if row['review_id'] in review_ids}
        checked(len(review_ids) == 96 and len(reserved) == 16, 'Unexpected blind reservation metadata')
    with ZipFile(io.BytesIO(raw)) as archive:
        recorded = ('chunks.parquet','embeddings.npy','embedding_cache.json','faiss_rows_medical.npy',
                    'faiss_rows_novel.npy','faiss_medical.index','faiss_novel.index','test_questions.json',
                    'calibration_questions.json','01_complexity/splits.csv')
        data = {name: member(archive, name) for name in recorded}
        receipt['members'] = {name: {'sha256': digest(blob), 'bytes': len(blob)} for name, blob in data.items()}
        development, docs = questions(archive, reserved)
    table = read_table(io.BytesIO(data['chunks.parquet'])).to_pylist()
    emb = array(data['embeddings.npy'])
    norms = np.linalg.norm(emb, axis=1)
    checked(emb.shape == (4319, 768) and emb.dtype == np.float32 and np.isfinite(emb).all()
            and np.max(np.abs(norms-1)) < 1e-5 and len(table) == len({r['chunk_id'] for r in table}) == len(emb)
            and {(r['domain'], r['source']) for r in table} == docs, 'Corpus/embedding/metadata mismatch')
    save('ARTIFACT_HASHES.json', receipt)
    return base, g5, assets, data, table, emb, development


def source_indexes(archive, table, db_path, data):
    catalog = archive.catalog
    by_id = {p.passage_id: p for p in catalog.passages}
    by_node = {p.node: p for p in catalog.passages}
    ids = {}
    mentions = defaultdict(list)
    rows = []

    def record(key, channel, passage, start, end):
        checked(0 <= start < end <= passage.end-passage.start, 'Invalid W evidence offsets')
        rows.append(dict(source=key, channel=channel, passage=passage.passage_id, document=passage.document,
                         start=int(start), end=int(end)))
        return key

    for i, row in enumerate(table):
        if row['domain'] != catalog.domain:
            continue
        p = by_id[row['chunk_id']]
        checked((p.document,p.start,p.end,p.tokens) == (row['source'],row['start_char'],row['end_char'],row['token_count'])
                and len(row['text']) == p.end-p.start, 'Passage text/coordinate alignment')
        ids[p.passage_id] = record(f'vector:{i}', 'vector', p, 0, len(row['text']))
    with sqlite3.connect(db_path.as_uri()+'?mode=ro&immutable=1', uri=True) as db:
        nodes = db.execute("SELECT id,kind,source,label FROM nodes WHERE domain=? AND mask & 2 != 0 AND kind!='document' ORDER BY id",
                           (catalog.domain,)).fetchall()
        positions = {node[0]: i for i, node in enumerate(nodes)}
        names = defaultdict(list)
        for i, (_, kind, doc, label) in enumerate(nodes):
            if kind == 'entity':
                names[' '.join(label.casefold().split())].append((str(i), doc))
        mention_query = ('SELECT m.rowid,m.chunk_id,m.entity,m.start_char,m.end_char FROM mentions m '
                         'JOIN chunks c ON m.chunk_id=c.id WHERE c.domain=? ORDER BY m.rowid')
        for row, pid, entity, start, end in db.execute(mention_query,(catalog.domain,)):
            position = positions[entity]
            passage = by_id[pid]
            checked(nodes[position][2] == passage.document, 'Mention document mismatch')
            mentions[position].append(record(f'entity:{row}', 'entity', passage, start, end))
    # The sealed triplet sidecar identifies the projected passage, endpoint pair and exact text span.
    for ordinal, (pair, node, (start, end), _) in enumerate(archive._triplets):
        p = by_node[node]
        checked(all(nodes[i][1] == 'entity' and nodes[i][2] == p.document for i in pair), 'Triplet endpoint document mismatch')
        record(f'triplet:{ordinal}', 'triplet', p, start, end)
    versions = {'vector': digest(data['embeddings.npy']), 'entity': BASE_HASH, 'triplet': SCI002B_SHA256}
    raw = encoded(dict(corpus_version=catalog.corpus_version, index_version=f'W005-{catalog.domain}-v1',
                       channel_versions=versions, rows=rows))
    pin = WIndexBinding(W_SOURCE_PINS[catalog.domain], f'W005-{catalog.domain}-v1', tuple(sorted(versions.items())))
    checked(digest(raw) == pin.sha256, 'Rebuilt W source grid does not match the trusted configuration')
    (OUT/'local_only'/f'W_INDEX_{catalog.domain}.json').write_bytes(raw)
    return pin, names, ids, mentions


def wider_direct(index, binding, et25, ordered, vector_ids, mention_ids):
    """Trusted provider core. Use W-index lookups only and reuse current ET25 evidence targets."""
    direct = {r.passage.passage_id for r in et25.ranking}
    entity_rows = (key for e in et25.resolved_entities for key in mention_ids.get(int(e.node), ()))
    triplet_rows = (f'triplet:{hit.ordinal}' for hit in et25.relation_candidates)
    streams = {'vector': (vector_ids[pid] for pid in ordered), 'entity': entity_rows, 'triplet': triplet_rows}
    rows, by_channel, examined = defaultdict(list), Counter(), Counter()
    versions = dict(binding.channel_versions)
    for channel in ORDER:
        for key in islice(streams[channel], QUOTAS[channel]):
            examined[channel] += 1
            row = index.rows[key]
            checked(row.channel == channel, 'W source channel mismatch')
            if row.passage in direct:
                continue
            by_channel[channel] += 1
            rows[channel].append(row)
    selected = set()
    for channel in ORDER:
        distinct = dict.fromkeys(row.passage for row in rows[channel] if row.passage not in selected)
        selected.update(list(distinct)[:PASSAGE_QUOTAS[channel]])
    for channel in ORDER:
        for row in rows[channel]:
            if len(selected) == 40:
                break
            selected.add(row.passage)
    accepted = [DirectCandidate(channel, Evidence(row.passage, row.start, row.end, row.source),
                                binding.index_version, versions[channel]) for channel in ORDER for row in rows[channel]
                if row.passage in selected]
    return accepted, examined, by_channel


class QueryWProvider:
    """Caller supplies the same trusted ET25 object when preparing the R1 execution."""

    def __init__(self, question, ranked, scope, index, binding, ordered, vector_ids, mention_ids):
        self.question, self.ranked, self.scope = question, ranked, scope
        self.inputs = index, binding, ranked, tuple(ordered), vector_ids, mention_ids

    def inspect(self, question, ranked, scope):
        checked(question == self.question and ranked is self.ranked and scope == self.scope,
                'Foreign W question, ET25 object or document scope')
        return wider_direct(*self.inputs)

    def __call__(self, prepared):
        checked(prepared.arm == 'W', 'Prepared execution is not a W request')
        request = prepared.request
        return self.inspect(request.question, request.et25, request.scope)[0]


class CommonCosine:
    """Trusted, query-bound lookup for qualified Services.score using verified corpus rows."""

    def __init__(self, question, scores, positions, metadata):
        self.question, self.scores, self.positions, self.metadata = question, scores, positions, metadata

    def __call__(self, question, source):
        pid = source.passage.passage_id
        if question != self.question or pid not in self.positions:
            return None
        row = self.metadata[pid]
        if source.text != row['text'] or (source.passage.document, source.passage.start, source.passage.end) != (
                row['source'], row['start_char'], row['end_char']):
            return None
        return float(self.scores[self.positions[pid]])


def run():
    base, g5, assets, data, chunks, emb, dev = prepare_assets()
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1',
                      TOKENIZERS_PARALLELISM='false')
    import faiss
    import torch
    from sentence_transformers import SentenceTransformer
    from transformers import AutoTokenizer
    from rag_engine.frozen_core import QUERY_INSTRUCTION, build_messages
    from rag_engine.integration_provenance import SourcePassage

    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    faiss.omp_set_num_threads(4)
    began = perf_counter()
    scorer = SentenceTransformer(str(assets/'embedding'), device='cpu', local_files_only=True, trust_remote_code=False,
                                 model_kwargs={'use_safetensors':True})
    scorer.eval()
    context_tokenizer = AutoTokenizer.from_pretrained(str(assets/'tokenizer'), local_files_only=True, trust_remote_code=False)
    model_ms = milliseconds(began)
    metadata = {row['chunk_id']: row for row in chunks}
    global_rows = {row['chunk_id']: i for i, row in enumerate(chunks)}
    probes, numeric, pins, embedding_checks = [], [], {}, []
    for domain in DOMAINS:
        started = perf_counter()
        archived = load_archived_domain(BUNDLE, LOCAL/'AGR-SCI-002.zip', LOCAL/'AGR-SCI-002-B-experiment.zip', domain)
        graph = load_g5(archived.catalog, base=base, g5=g5, sci002=LOCAL/'AGR-SCI-002.zip')
        faiss_rows = array(data[f'faiss_rows_{domain}.npy'])
        faiss_index = faiss.deserialize_index(np.frombuffer(data[f'faiss_{domain}.index'], dtype=np.uint8).copy())
        checked(np.array_equal(faiss_rows, np.flatnonzero([row['domain'] == domain for row in chunks]))
                and faiss_index.d == 768 and faiss_index.metric_type == faiss.METRIC_INNER_PRODUCT
                and faiss_index.ntotal == len(faiss_rows) and np.array_equal(faiss_index.reconstruct_n(), emb[faiss_rows]),
                'FAISS index does not match the archived embedding rows exactly')
        binding, names, vec_ids, men_ids = source_indexes(archived, chunks, base, data)
        # Reload the provider index against the pin from the verified source builder, before query scoring.
        index = WSourceIndex((OUT/'local_only'/f'W_INDEX_{domain}.json').read_bytes(), trusted_sha256=binding.sha256)
        checked(index.matches(binding, archived.catalog.corpus_version), 'W binding mismatch')
        pins[domain] = dict(sha256=binding.sha256, rows=len(index.rows), index=binding.index_version,
                            channels=dict(Counter(row.channel for row in index.rows.values())), load_ms=milliseconds(started),
                            passages=len(faiss_rows), graph_receipt=graph.receipt)
        scope = frozenset(p.document for p in archived.catalog.passages)
        for item in (r for r in dev if r['domain'] == domain):
            query = item['question']
            alias = qid(item['uid'])
            started = perf_counter()
            ranked = retrieve(archived.catalog, archived.signals(alias))
            et25_ms = milliseconds(started)
            started = perf_counter()
            first = scorer.encode([QUERY_INSTRUCTION+query.strip()], normalize_embeddings=True, convert_to_numpy=True,
                                  prompt='', show_progress_bar=False)[0]
            query_ms = milliseconds(started)
            repeat = scorer.encode([QUERY_INSTRUCTION+query.strip()], normalize_embeddings=True, convert_to_numpy=True,
                                   prompt='', show_progress_bar=False)[0]
            checked(first.shape == (768,) and np.isfinite(first).all() and abs(np.linalg.norm(first)-1) < 1e-5,
                    'Query embedding is malformed')
            started = perf_counter()
            scores = emb[faiss_rows].astype(np.float64) @ first.astype(np.float64)
            scores /= np.linalg.norm(emb[faiss_rows].astype(np.float64), axis=1)*np.linalg.norm(first.astype(np.float64))
            checked(np.isfinite(scores).all() and np.max(np.abs(scores)) <= 1+1e-12, 'Invalid cosine')
            positions = {chunks[i]['chunk_id']: pos for pos,i in enumerate(faiss_rows)}
            cosine_ms = milliseconds(started)
            started = perf_counter()
            _, order = faiss_index.search(np.ascontiguousarray(first[None, :], dtype=np.float32), 50)
            passage_ids = [chunks[faiss_rows[i]]['chunk_id'] for i in order[0]]
            vector_ms = milliseconds(started)
            frozen_nodes = [hit.passage_node for hit in ranked.vector_hits]
            by_node = {p.node:p.passage_id for p in archived.catalog.passages}
            historical_vector = [by_node[n] for n in frozen_nodes]
            vector_match = passage_ids[:10] == historical_vector
            started = perf_counter()
            provider = QueryWProvider(query, ranked, scope, index, binding, passage_ids[10:], vec_ids, men_ids)
            rows, examined, channels = provider.inspect(query, ranked, scope)
            w_ms = milliseconds(started)
            checked(rows == provider.inspect(query, ranked, scope)[0], 'Non-deterministic W candidate order')
            try:
                provider.inspect(query + ' ', ranked, scope)
            except ValueError:
                pass
            else:
                raise ValueError('W provider accepted substituted question')
            started = perf_counter()
            for row in rows:
                original = index.rows[row.evidence.source]
                got = row.evidence
                table_row = metadata[got.passage]
                checked((row.channel,got.passage,got.start,got.end,table_row['source']) ==
                        (original.channel,original.passage,original.start,original.end,original.document) and
                        0 <= got.start < got.end <= len(table_row['text']), 'Unverifiable W source row')
            validation_ms = milliseconds(started)
            started = perf_counter()
            fitted, blocks = [], []
            direct = [r.passage.passage_id for r in ranked.ranking]
            tokens = 0
            for pid in direct:
                p = metadata[pid]
                block = f"[S{len(blocks)+1}]\nDocument: {p['source']}\nPassage: {pid}\nText: {p['text']}"
                messages = build_messages(query, [*blocks, block])
                count = len(context_tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True,
                                                                   return_dict=True)['input_ids'])
                if count <= 4096:
                    blocks.append(block)
                    fitted.append(pid)
                    tokens = count
            fit_ms = milliseconds(started)
            started = perf_counter()
            targets = extract_targets(query)
            matches = [EntityMatch(t.key,node,doc,'sealed_entity_label') for t in targets.entities
                       for node,doc in names.get(' '.join(query[slice(*t.span)].casefold().split()), ())]
            request = prepare_request(query,ranked,graph,document_scope=scope,context=DirectContext(tuple(fitted)),
                                      entity_matches=matches,budget=ExplorationBudget(2,200,600,40,1000))
            decision = request.decision
            detector_ms = milliseconds(started)
            relevant = tuple(dict.fromkeys(row.evidence.passage for row in rows))
            catalog_by_id = {p.passage_id:p for p in archived.catalog.passages}
            source = {}
            for pid in dict.fromkeys((*direct,*relevant)):
                text = metadata[pid]['text']
                source[pid] = SourcePassage(catalog_by_id[pid], text, digest(text.encode()))
            common = CommonCosine(query, scores, positions, metadata)
            started = perf_counter()
            direct_vectors = [common(query,source[pid]) for pid in direct]
            supp_vectors = [common(query,source[pid]) for pid in relevant]
            lookup_ms = milliseconds(started)
            if not any(check['domain'] == domain for check in embedding_checks) and relevant:
                verified_ids = [direct[0], relevant[0]]
                reencoded = scorer.encode([metadata[pid]['text'] for pid in verified_ids], normalize_embeddings=True,
                                         convert_to_numpy=True, prompt='', show_progress_bar=False)
                for channel, pid, vec in zip(('direct','w_candidate'), verified_ids, reencoded, strict=True):
                    cached = emb[global_rows[pid]]
                    a, b = cached.astype(np.float64), vec.astype(np.float64)
                    agreement = float(np.dot(a,b)/(np.linalg.norm(a)*np.linalg.norm(b)))
                    embedding_checks.append(dict(domain=domain,channel=channel,cosine=agreement,
                                                 max_abs=float(np.max(np.abs(a-b)))))
            reps = [_representation(metadata[pid]['text']) for pid in fitted]
            novelty = [1-max((_similarity(_representation(metadata[pid]['text']), rep) for rep in reps), default=0.) for pid in relevant]
            protected = set(direct[:5]) | set(fitted[:5])
            victim = next((pid for pid in reversed(direct) if pid not in protected), None) if len(direct)==10 else None
            victim_score = common(query,source[victim]) if victim else None
            probes.append(dict(alias=alias, domain=domain, label=item['label'], reliable_entities=sum(t.reliable for t in targets.entities),
                               entities=len(targets.entities), unresolved_or_ambiguous=sum(len({m.node for m in matches if m.target==t.key})!=1
                                                                                          for t in targets.entities),
                               relations=len(targets.relations), decision=decision.status.value, decision_reason=decision.reason,
                               entity_coverage=decision.indicators['entity_coverage'].value,
                               relation_coverage=decision.indicators['relation_coverage'].value,
                               potential_seeds=len(decision.structurally_exploitable_seeds), eligible_seeds=len(decision.eligible_seeds),
                               fitted=len(fitted), tokens=tokens, w_distinct=len(relevant), rows=len(rows),
                               channel_distinct_after_cap={channel:len({r.evidence.passage for r in rows if r.channel==channel})
                                                           for channel in ORDER},
                               channels_before_passage_cap=dict(channels), examined=dict(examined), vector_top10_same=vector_match,
                               vector_overlap_top10=len(set(passage_ids[:10]) & set(historical_vector)),
                               w_repeat_exact=True, w_foreign_query_rejected=True,
                               embedding_repeat_exact=bool(np.array_equal(first,repeat)),
                               embedding_repeat_max_abs=float(np.max(np.abs(first-repeat))), et25_ms=et25_ms,query_encode_ms=query_ms,
                               cosine_ms=cosine_ms,vector_index_ms=vector_ms,w_provider_ms=w_ms,validation_ms=validation_ms,lookup_ms=lookup_ms,
                               direct_fit_ms=fit_ms,detector_ms=detector_ms,g_ms=None,integration_ms=None))
            numeric.append(dict(alias=alias,direct_cosine=direct_vectors,w_candidate_cosine=supp_vectors,
                                candidate_novelty=novelty,eligible_slot_cosine=victim_score,
                                candidate_minus_slot=[v-victim_score for v in supp_vectors] if victim_score is not None else None))
    save('W_TRUST_PINS.json', pins)
    save('EMBEDDING_PARITY.json', embedding_checks)
    save('DEVELOPMENT_PROBES.json', probes)
    save('CALIBRATION_NUMERIC.json', numeric)
    save('RUNTIME.json', dict(platform=platform.platform(), processor=os.environ.get('PROCESSOR_IDENTIFIER'),
                              cpu_logical=os.cpu_count(), inference_threads=4, torch=str(torch.__version__),
                              sentence_transformers=sys.modules['sentence_transformers'].__version__,
                              transformers=sys.modules['transformers'].__version__, faiss=faiss.__version__,
                              model_and_tokenizer_setup_ms=model_ms, query_prefix=QUERY_INSTRUCTION,
                              max_seq_length=scorer.max_seq_length, dtype='float32 encoder, float64 cosine',
                              peak_process_working_set_bytes=peak_working_set()))


if __name__ == '__main__':
    if '--inventory-only' in sys.argv:
        prepare_assets()
    else:
        run()
