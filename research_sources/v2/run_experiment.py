"""Reproduce the paired historical exploratory experiment, offline and without generation."""

import ast
from collections import Counter, defaultdict
from contextlib import ExitStack
import csv
from dataclasses import replace
from hashlib import sha256
import inspect
import io
import json
import os
from pathlib import Path
import re
import sys
from time import monotonic, perf_counter
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
from scipy.sparse import csr_matrix

import feasibility as f

from rag_engine.config import GRAPH_CONFIG
from rag_engine.et25 import VectorHit, retrieve
from rag_engine.information_gap import (CandidateRelation, DirectContext, EntityMatch, ExplorationBudget, RelationTarget,
                                        extract_targets, named_entity_targets)
from rag_engine import integration_execution as binding
from rag_engine.integration_provenance import Authorities, ContentIndex, TrustedGraph
from rag_engine import network_exploration as exploration
from rag_engine.protected_integration import Assessment, Block, Placement, Policy, Rendered, Services, Snapshot, Versions


OUT = Path(__file__).resolve().parents[1]
ROOT = f.ROOT
ARMS = ('V', 'E', 'P', 'W', 'G', 'G-noHub')
BUDGET = ExplorationBudget(2, 200, 600, 40, 2000)
POLICIES = ((.55, .90, .025), (.45, .90, .025), (.65, .90, .025), (.55, .50, .025), (.55, .90, 0), (.55, .90, .05))
FEASIBILITY_PIN = '95b31720e6d143fd24c9b9d041ea37c83fff46b37e1d38516f1769c5ce32b4a8'
G_SOURCE_PIN = '335b130cc57023c5816a4d09b7ae84d0375683349be17a332f4d65e12c02af63'


def save(name, value):
    (OUT / name).write_bytes(json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False).encode() + b'\n')


def fingerprint(values):
    return f.digest(f.encoded(values))


def nohub_function():
    """Derive the sole experimental cost ablation from the sealed G implementation."""
    f.checked(f.file_sha(Path(inspect.getfile(exploration))) == G_SOURCE_PIN, 'Unexpected G implementation')
    tree = ast.parse(inspect.getsource(exploration.explore))
    original = ast.dump(ast.parse('log1p(log1p(graph.degrees[edge.target]))', mode='eval').body)

    class OmitDegree(ast.NodeTransformer):
        changed = 0

        def visit_Call(self, node):
            if ast.dump(node) == original:
                self.changed += 1
                return ast.copy_location(ast.Constant(0.0), node)
            return self.generic_visit(node)

    transform = OmitDegree()
    tree = transform.visit(tree)
    f.checked(transform.changed == 1, 'Ablation must remove exactly one degree term')
    namespace = vars(exploration).copy()
    exec(compile(ast.fix_missing_locations(tree), '<sealed-G-noHub>', 'exec'), namespace)
    return namespace['explore']


def readout(values, nodes):
    scores = values[nodes]
    order = np.argsort(-scores, kind='stable')[:10]
    return nodes[order[scores[order] > 0]].tolist()


def ppr(transition, dangling, restart, alpha=.85):
    values = restart.copy()
    for iteration in range(1, 301):
        next_values = (1-alpha)*restart + alpha*(transition @ values + restart*values[dangling].sum())
        residual = float(np.abs(next_values-values).sum())
        values = next_values
        if residual <= 1e-13:
            f.checked(np.isfinite(values).all() and np.all(values >= 0) and abs(values.sum()-1) < 1e-12,
                      'Invalid stationary distribution')
            return values, iteration, residual
    raise ValueError('PPR convergence failure')


def transition(archive, domain, size):
    entry = f'prive/entrees/{domain}.npz'
    with np.load(io.BytesIO(archive.read(entry)), allow_pickle=False) as x:
        u,v = x['mention_src'],x['mention_dst']
        a,b = x['g5_pairs'].T
        rows,cols = np.r_[u,v,a,b],np.r_[v,u,b,a]
        weights = np.r_[x['mention_fwd'],x['mention_rev'],np.full(2*len(a),.25)]
    matrix = csr_matrix((weights,(rows,cols)),shape=(size,size))
    total = np.asarray(matrix.sum(axis=1)).ravel()
    inverse = np.divide(1.,total,out=np.zeros_like(total),where=total>0)
    trans = matrix.multiply(inverse[:,None]).tocsr()
    f.checked(np.allclose(np.asarray(trans.sum(axis=1)).ravel(),total>0,rtol=0,atol=1e-12),'Invalid transitions')
    return trans.T.tocsr(), total==0


def selections(domain, questions, nlp, graph, trusted, entity_names):
    """Exact entity resolution, conservative one-hop syntax, and source-backed evidence sets."""
    question = questions['question']
    doc = nlp(question)
    literal = extract_targets(question)
    targets = literal if literal.relations else named_entity_targets(question, lambda _: doc, GRAPH_CONFIG['named_entity_types'])
    candidates = {}
    for target in targets.entities:
        key = ' '.join(question[slice(*target.span)].casefold().split())
        candidates[target.key] = entity_names.get(key, ())
    related = []
    if not targets.relations:
        # A literal wh-subject or wh-object and exactly one named counterpart are sufficient.
        for verb in doc:
            if verb.dep_ != 'ROOT' or verb.pos_ != 'VERB' or any(child.dep_ in ('neg','auxpass','nsubjpass')
                                                               for child in verb.children):
                continue
            roles = {}
            for child in verb.children:
                role = 'subject' if child.dep_ == 'nsubj' else 'object' if child.dep_ in ('dobj','obj') else None
                if role is None:
                    continue
                if child.lower_ in ('who','what','which'):
                    roles[role] = None
                else:
                    found = [t.key for t in targets.entities if t.span[0] <= child.idx < t.span[1]]
                    if len(found) == 1:
                        roles[role] = found[0]
            if len(roles) == 2 and sum(v is None for v in roles.values()) == 1:
                key = next(v for v in roles.values() if v is not None)
                names = {e.predicate for n,_ in candidates[key] for e in graph.adjacency[n] if e.kind=='relation'}
                if verb.lemma_ in names:
                    related.append(RelationTarget('r0',(verb.idx,verb.idx+len(verb)),verb.lemma_,
                                                  roles['subject'],roles['object'],True,True))
        targets = replace(targets, relations=tuple(related))
    matches, relations = [], []
    coverage, anchors = defaultdict(set), defaultdict(set)
    resolved_targets = {target.key: candidates[target.key][0][0] for target in targets.entities
                        if target.reliable and len(candidates[target.key])==1}
    for t in targets.entities:
        for node, source_doc in candidates[t.key]:
            for edge in graph.adjacency[node]:
                if edge.kind != 'mention':
                    continue
                e = edge.evidence
                matches.append(EntityMatch(t.key,node,source_doc,e.source,e.passage))
                if t.key in resolved_targets:
                    coverage[e.passage].add(t.key)
                    anchors[e.passage].add((e.start,e.end))
    for target in targets.relations:
        endpoint = resolved_targets.get(target.subject or target.object)
        if endpoint is None:
            continue
        seen = set()
        for edge in graph.adjacency[endpoint]:
            if edge.kind != 'relation' or edge.predicate != target.predicate or edge.evidence.source in seen:
                continue
            e = edge.evidence
            left,right = edge.semantic_endpoints
            relations.append(CandidateRelation(edge.predicate,left,right,edge.polarity,e.passage,e.source))
            seen.add(e.source)
            if exploration._compatible(edge,(target,),resolved_targets):
                coverage[e.passage].add(target.key)
                anchors[e.passage].add((e.start,e.end))
    relevant = lambda q,source: Assessment(frozenset(coverage[source.passage.passage_id]),
                                            tuple(sorted(anchors[source.passage.passage_id])),True)
    return targets, tuple(matches), tuple(relations), relevant, len(resolved_targets)


class Prompt:
    def __init__(self, tokenizer, messages):
        self.tokenizer, self.messages = tokenizer, messages

    def tokens(self, text):
        return len(self.tokenizer(text, add_special_tokens=False)['input_ids'])

    def render(self, question, items):
        blocks = [f'[{b.block_id}]\nDocument: {s.passage.document}\nPassage: {b.passage_id}\nText: {s.text}' for b,s in items]
        rendered = self.tokenizer.apply_chat_template(self.messages(question,blocks),tokenize=False,add_generation_prompt=True)
        offsets, cursor = [], 0
        for (b,s), text in zip(items, blocks, strict=True):
            start = rendered.index(text,cursor)
            end = start+len(text)
            offsets.append(Placement(b,end-len(s.text),end,start,end))
            cursor = end
        return Rendered(rendered,tuple(offsets))

    def fit(self, question, ranking, authorities, versions):
        items = []
        rendered = self.render(question,())
        for pid in ranking:
            item = Block(pid,f'S{len(items)+1}'), authorities.content.passages[pid]
            candidate = self.render(question,(*items,item))
            if self.tokens(candidate.prompt) <= 4096:
                items.append(item)
                rendered = candidate
        return Snapshot(tuple(ranking),rendered,self.tokens(rendered.prompt),versions)


def adaptive(case, model, policy, arm, nohub):
    clock = monotonic()
    prompt, authorities, snapshot = model['prompt'], model['authorities'], case['direct']
    et25, question = case['et25'], case['question']
    services = Services('BGE-archive-cosine',case['score'],case['assess'],'historical-template',prompt.render,
                        'historical-qwen-tokenizer',prompt.tokens)
    runner = binding.ExecutionOrchestrator(authorities=authorities,services=services,policy=policy,enabled=True,
                                           w_provider=case['provider'])
    deadline = clock + max(0.,2.-case['common_seconds'])
    timings = {}

    def measured(label, fn):
        def invoke(*args, **kwargs):
            start = perf_counter()
            try:
                return fn(*args, **kwargs)
            finally:
                timings[label] = f.milliseconds(start)
        return invoke

    started = perf_counter()
    with ExitStack() as stack:
        for name,label,fun in [('explore','acquire',nohub if arm=='G-noHub' else exploration.explore),
                               ('acquire_wider_direct','acquire',exploration.acquire_wider_direct),
                               ('validate_acquisition','validate_trace',binding.validate_acquisition),('plan','planner',binding.plan)]:
            stack.enter_context(patch.object(binding,name,measured(label,fun)))
        handle = runner.prepare(question,et25,snapshot,arm='W' if arm=='W' else 'G',document_scope=model['scope'],
                                budget=BUDGET,deadline=deadline,extractor=lambda _:case['targets'],
                                entity_matches=case['matches'],relations=case['relations'],entities_complete=True,
                                relations_complete=True)
        receipt = runner.acquire(handle,compatibility=lambda q,e:1.,type_weight=lambda k:1.)
        outcome = runner.integrate(handle,receipt)
    end = f.milliseconds(started)
    original = model['graph']
    decision = handle.request.decision
    result = outcome.plan
    out = result.output
    f.checked(out.ranked[:5]==snapshot.ranked[:5] and out.tokens<=4096 and len(out.ranked)<=10 and result.changes<=2,
              'Protected output violates caps')
    baseline = tuple(p.block for p in snapshot.rendered.placements[:5])
    f.checked(tuple(p.block for p in out.rendered.placements[:len(baseline)])==baseline,'Changed protected fitted prefix')
    if result.status != 'integrated':
        f.checked(out is snapshot,'Fallback did not restore original snapshot')
    a = receipt.acquisition
    traces = () if a is None else tuple(e for e in a.events if e.path)
    checked_rows = 0 if a is None else a.examined
    item = dict(arm=arm,ranking=list(out.ranked),fitted=[p.block.passage_id for p in out.rendered.placements],
                tokens=out.tokens,status=result.status,reason=outcome.reason,changes=result.changes,
                decision=decision.status.value,decision_reason=decision.reason,eligible=decision.exploration_eligible,
                seed_degrees=[original.degrees[node] for node,_ in decision.eligible_seeds],
                trace_sha256=receipt.trace_sha256,visited=a.visited if a else 0,examined=checked_rows,
                candidates=len(a.candidates) if a else 0,limits=list(a.limits_hit) if a else [],
                paths=dict(Counter(len(event.path) for event in traces)),
                path_terminal_degrees=[original.degrees[p.path[-1].target] for p in traces],
                path_kinds=dict(Counter(edge.kind for p in traces for edge in p.path)),
                distinct_trace_nodes=len({e.target for p in traces for e in p.path}),
                scorer_calls=outcome.scoring.started,scorer_completed=outcome.scoring.completed,
                scorer_distinct=len(outcome.scoring.distinct_passages),late=outcome.scoring.late_completed,
                admission_reasons=dict(Counter(e.reason for e in result.events)),ms=round(end+case['common_seconds']*1000,3),
                adaptive_ms=end,phase_ms=timings)
    return item


def baseline(case, model, arm):
    started = perf_counter()
    extra = {}
    if arm=='V':
        rank = case['vector']
    elif arm=='E':
        rank = case['direct'].ranked
    else:
        result = case['et25']
        p = result.restart_distribution
        trans, dangling = model['transition']
        zero, _, _ = ppr(trans,dangling,p,0.)
        nodes = model['passage_nodes']
        names = model['node_ids']
        f.checked(zero.tobytes()==p.tobytes() and [names[i] for i in readout(zero,nodes)]==list(case['direct'].ranked),
                  'Matched projection zero-damping mismatch')
        stationary, steps, error = ppr(trans,dangling,p)
        rank = [names[i] for i in readout(stationary,nodes)]
        extra = dict(iterations=steps,residual=error,stationary_tv=float(np.abs(stationary-p).sum()/2))
    snap = case['direct'] if arm=='E' else model['prompt'].fit(case['question'],rank,model['authorities'],model['versions'])
    return dict(arm=arm,ranking=list(rank),fitted=[x.block.passage_id for x in snap.rendered.placements],tokens=snap.tokens,
                status='complete',ms=round(f.milliseconds(started)+case['common_seconds']*1000,3),**extra)


def load_cohorts(raw, dev):
    with ZipFile(io.BytesIO(raw)) as z:
        raw_questions = json.loads(f.member(z,'test_questions.json'))
    path = f.OUT/'local_only/QUESTION_INVENTORY.tsv'
    allowed = set()
    with path.open(encoding='utf-8',newline='') as src:
        for row in csv.DictReader(src,delimiter='\t'):
            if row['observed_exposure']=='known_exposed':
                allowed.add(row['uid'])
    test = [{k:r[k] for k in ('uid','domain','source','label','question')} for r in raw_questions if r['uid'] in allowed]
    f.checked(len(test)==46 and len({r['uid'] for r in test})==46 and not ({r['uid'] for r in dev}&allowed),
              'Cohort separation check failed')
    return test


def model_scope(domain, prompt, base, g5, raw, chunks, emb):
    archive = f.load_archived_domain(f.BUNDLE,f.LOCAL/'AGR-SCI-002.zip',f.LOCAL/'AGR-SCI-002-B-experiment.zip',domain)
    catalog = archive.catalog
    graph = f.load_g5(catalog,base=base,g5=g5,sci002=f.LOCAL/'AGR-SCI-002.zip')
    metadata = {r['chunk_id']:r for r in chunks if r['domain']==domain}
    source = f.encoded(dict(corpus_version=catalog.corpus_version,domain=domain,passages=[
        dict(passage_id=p.passage_id,document=p.document,start=p.start,end=p.end,text=metadata[p.passage_id]['text'],
             sha256=f.digest(metadata[p.passage_id]['text'].encode())) for p in catalog.passages]))
    content = ContentIndex(source,catalog,trusted_sha256=f.digest(source))
    pin,names,vector_ids,mentions = f.source_indexes(archive,chunks,base,raw)
    w_index = f.WSourceIndex((f.OUT/'local_only'/f'W_INDEX_{domain}.json').read_bytes(),trusted_sha256=pin.sha256)
    authorities = Authorities(content,TrustedGraph(graph,expected_receipt=graph.receipt),w_index,pin)
    versions = Versions(catalog.corpus_version,catalog.graph_version,content.digest,graph.receipt,
                        'historical-template','historical-qwen-tokenizer')
    with ZipFile(f.LOCAL/'AGR-SCI-002.zip') as z:
        ppr_parts = transition(z,domain,catalog.node_count)
    import faiss
    vector_index = faiss.deserialize_index(np.frombuffer(raw[f'faiss_{domain}.index'],dtype=np.uint8).copy())
    vector_rows = f.array(raw[f'faiss_rows_{domain}.npy'])
    f.checked(np.array_equal(vector_index.reconstruct_n(),emb[vector_rows]),'FAISS input does not match archive')
    return dict(archive=archive,scope=frozenset(p.document for p in catalog.passages),graph=graph,metadata=metadata,
                prompt=prompt,authorities=authorities,versions=versions,transition=ppr_parts,pin=pin,names=names,
                vector_ids=vector_ids,mentions=mentions,faiss=vector_index,rows=vector_rows,
                node_ids={p.node:p.passage_id for p in catalog.passages},
                passage_nodes=np.array([p.node for p in catalog.passages]))


def context(item, model, encoder, nlp, table, matrix, instruction):
    started = perf_counter()
    q, alias = item['question'], f.qid(item['uid'])
    vector = encoder.encode([instruction+q.strip()],normalize_embeddings=True,convert_to_numpy=True,
                            prompt='',show_progress_bar=False)[0]
    distances, indices = model['faiss'].search(np.ascontiguousarray(vector[None,:],dtype=np.float32),50)
    # The historical archive has no full query vector. Freeze the new FAISS scores and tie rule once for every arm.
    ordered = sorted(zip(distances[0],indices[0]),key=lambda x:(-float(x[0]),table[model['rows'][x[1]]]['chunk_id']))
    ids = [table[model['rows'][loc]]['chunk_id'] for _,loc in ordered]
    positions = {table[i]['chunk_id']: k for k,i in enumerate(model['rows'])}
    lookup = {p.passage_id:p.node for p in model['archive'].catalog.passages}
    old = model['archive'].signals(alias)
    v = tuple(VectorHit(lookup[pid],rank,rank-1,float(ordered[rank-1][0])) for rank,pid in enumerate(ids[:10],1))
    et25 = retrieve(model['archive'].catalog,replace(old,vector=v,vector_source='BGE-005-FINAL:pinned-FAISS'))
    prompt = model['prompt']
    direct = prompt.fit(q,[r.passage.passage_id for r in et25.ranking],model['authorities'],model['versions'])
    targets,matches,relations,assess,resolved = selections(item['domain'],item,nlp,model['graph'],model['authorities'],model['names'])
    embs = matrix[model['rows']].astype(np.float64)
    vec = vector.astype(np.float64)
    scores = (embs@vec)/(np.linalg.norm(embs,axis=1)*np.linalg.norm(vec))
    f.checked(np.isfinite(scores).all() and bool(np.max(np.abs(scores))<=1+1e-12),'Cosine failure')
    provider = f.QueryWProvider(q,et25,model['scope'],model['authorities'].w_index,model['pin'],ids[10:],
                                model['vector_ids'],model['mentions'])
    return dict(question=q,alias=alias,et25=et25,direct=direct,vector=ids[:10],targets=targets,matches=matches,
                relations=relations,assess=assess,resolved=resolved,provider=provider,
                score=f.CommonCosine(q,scores,positions,model['metadata']),
                vector_scores=[(pid,float(x[0])) for pid,x in zip(ids,ordered,strict=True)],
                vector_digest=fingerprint([(pid,float(x[0])) for pid,x in zip(ids,ordered,strict=True)]),
                query_digest=f.digest(vector.tobytes()),common_seconds=perf_counter()-started)


def main():
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false',HF_HUB_DISABLE_TELEMETRY='1')
    import torch, spacy, faiss
    from sentence_transformers import SentenceTransformer
    from transformers import AutoTokenizer
    from rag_engine.frozen_core import QUERY_INSTRUCTION, build_messages

    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    faiss.omp_set_num_threads(4)
    qualified = f.LOCAL/'AGR-ARCH-V2-005-O-independent-review.zip'
    f.checked(f.file_sha(qualified)==FEASIBILITY_PIN,'Unexpected feasibility archive')
    with ZipFile(qualified) as z:
        f.checked(z.read('tools/feasibility.py')==Path(f.__file__).read_bytes(),'Feasibility provider copied incorrectly')
    f.OUT = OUT/'local_input_verification'
    f.OUT.mkdir(exist_ok=True)
    base,g5,assets,data,table,matrix,dev = f.prepare_assets()
    with ZipFile(f.BUNDLE) as z:
        raw = z.read(f.RETRIEVAL_ARCHIVE)
    test = load_cohorts(raw,dev)
    print('Verified separated cohort sizes',len(dev),len(test),flush=True)
    encoder = SentenceTransformer(str(assets/'embedding'),device='cpu',local_files_only=True,trust_remote_code=False,
                                  model_kwargs={'use_safetensors':True})
    encoder.eval()
    tokenizer = AutoTokenizer.from_pretrained(str(assets/'tokenizer'),local_files_only=True,trust_remote_code=False)
    prompt = Prompt(tokenizer,build_messages)
    nlp = spacy.load('en_core_web_sm')
    f.checked(nlp.meta['version']=='3.8.0','Unexpected NLP model revision')
    nohub = nohub_function()
    models = {d:model_scope(d,prompt,base,g5,data,table,matrix) for d in f.DOMAINS}
    development = []
    for i,row in enumerate(dev):
        model = models[row['domain']]
        case = context(row,model,encoder,nlp,table,matrix,QUERY_INSTRUCTION)
        outcomes = []
        for j,thresholds in enumerate(POLICIES):
            policy = Policy(*thresholds,250)
            arms = ('W','G') if i%2==0 else ('G','W')
            outcomes.extend(dict(**adaptive(case,model,policy,arm,nohub),configuration=j) for arm in arms)
        development.append(dict(alias=case['alias'],label=row['label'],domain=row['domain'],resolved=case['resolved'],
                                entities=len(case['targets'].entities),relations=len(case['targets'].relations),arms=outcomes))
        print('Calibrated',i+1,flush=True)
    save('CALIBRATION_PRIVATE.json',development)
    # Freeze the baseline as the prespecified default unless it fails structural execution checks.
    f.checked(not any(r['status'] in ('execution_binding_fallback','acquisition_validation_fallback','integrity_fallback')
                      for row in development for r in row['arms'] if r['configuration']==0),
              'Baseline calibration integrity failure')
    freeze = dict(configuration=0,thresholds=POLICIES[0],sensitivity=POLICIES,w_rows=250,w_distinct=40,
                  wall_deadline_ms=2000,development=sorted(f.qid(r['uid']) for r in dev),
                  evaluation=sorted(f.qid(r['uid']) for r in test),feasibility_sha256=FEASIBILITY_PIN,
                  algorithm_sha256=f.file_sha(Path(__file__)),nohub_source_sha256=G_SOURCE_PIN,
                  scikit_ner=nlp.meta['version'],embedding_revision=f.BASE['embedding_revision'],
                  evaluation_reference_access='after all rankings are frozen')
    save('FROZEN_PARAMETERS.json',freeze)
    print('Parameters frozen',f.file_sha(OUT/'FROZEN_PARAMETERS.json'),flush=True)
    evaluation, vectors = [], []
    policy = Policy(*POLICIES[0],250)
    for i,row in enumerate(test):
        model = models[row['domain']]
        case = context(row,model,encoder,nlp,table,matrix,QUERY_INSTRUCTION)
        arms = [baseline(case,model,arm) for arm in ARMS[:3]]
        adaptive_order = np.roll(np.array(ARMS[3:]),i%3).tolist()
        arms.extend(adaptive(case,model,policy,arm,nohub) for arm in adaptive_order)
        f.checked(all(a.get('status') not in ('integrity_fallback','execution_binding_fallback','acquisition_validation_fallback')
                      for a in arms),'Evaluation integrity failure')
        decisions = {(a['decision'],a['decision_reason']) for a in arms if a['arm'] in ARMS[3:]}
        f.checked(len(decisions)==1,'Adaptive arms disagreed on the shared decision')
        evaluation.append(dict(alias=case['alias'],label=row['label'],domain=row['domain'],resolved=case['resolved'],
                               entities=len(case['targets'].entities),relations=len(case['targets'].relations),arms=arms))
        vectors.append(dict(alias=case['alias'],query_sha256=case['query_digest'],top50_sha256=case['vector_digest'],
                            ordered_top50=[(f.digest(('AGR-V2-005-FINAL:'+pid).encode())[:20],score)
                                           for pid,score in case['vector_scores']]))
        print('Evaluated',i+1,flush=True)
    save('RANKINGS_PRIVATE.json',evaluation)
    save('VECTOR_REFERENCE.json',vectors)
    save('RESULT_FREEZE.json',{name:f.file_sha(OUT/name) for name in ('FROZEN_PARAMETERS.json','RANKINGS_PRIVATE.json','VECTOR_REFERENCE.json')})


if __name__=='__main__':
    main()
