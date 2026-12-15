"""Verified private archive reader; never extracts or deserializes pickle/joblib.

All data originate in the user's frozen campaign. Only replay is implemented here.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import zipfile
from collections import Counter
from pathlib import Path

from . import frozen_core as core
from .config import (EXPECTED_BUNDLE_SHA256, EXPECTED_PROTOCOL_SHA256,
                     EXPECTED_CAMPAIGN_ID, EXPECTED_ANNOTATION_SHA256,
                     SYSTEMS, LABELS, GRAPH_CONFIG)

SEM = 'semantic_evaluation/human_evaluation_v1/'
METRICS = ('correctness', 'faithfulness', 'evidence_sufficiency', 'citation_correctness')


class IntegrityError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise IntegrityError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fp(value):
    return sha(json.dumps(value, sort_keys=True, ensure_ascii=False,
                          separators=(',', ':'), allow_nan=False).encode('utf-8'))


def jread(z, name):
    return json.loads(z.read(name))


def csvread(z, name):
    return list(csv.DictReader(io.StringIO(z.read(name).decode('utf-8-sig'))))


def numeric_csv(z, name):
    def number(value):
        if value == '':
            return None
        try:
            n = float(value)
        except (TypeError, ValueError):
            return value
        if not math.isfinite(n):
            return None
        return int(n) if n.is_integer() else n
    return [{k: number(v) for k, v in row.items()} for row in csvread(z, name)]


def members(z):
    names = [i.filename for i in z.infolist() if not i.is_dir()]
    require(len(names) == len(set(names)), 'Duplicate ZIP member')
    return set(names)


class ResourceStore:
    """Immutable-by-convention research data, loaded and checked at startup.

    Private evaluation mapping never returned by the demo API. Do not deploy
    this first version publicly: it is a local administrator-only prototype.
    """
    def __init__(self, path: Path | str, *, verify_full_graph: bool = False):
        self.path = Path(path)
        raw = self.path.read_bytes()
        require(sha(raw) == EXPECTED_BUNDLE_SHA256, 'Unexpected Studio bundle SHA-256')
        with zipfile.ZipFile(io.BytesIO(raw)) as bundle:
            require(bundle.testzip() is None, 'Corrupt Studio ZIP')
            manifest = jread(bundle, 'resource_manifest.json')
            wanted = {'resource_manifest.json'}
            archive_data = {}
            for desc in manifest['archives']:
                name = 'archives/' + desc['archive']
                data = bundle.read(name)
                require(len(data) == desc['size_bytes'] and sha(data) == desc['sha256'], name)
                with zipfile.ZipFile(io.BytesIO(data)) as inner:
                    require(inner.testzip() is None, 'Corrupt nested ZIP: '+name)
                    expected = {x['path']: x['size_bytes'] for x in desc['members']}
                    actual = {x.filename: x.file_size for x in inner.infolist() if not x.is_dir()}
                    require(expected == actual and len(actual) == len(members(inner)), 'Inventory mismatch: '+name)
                wanted.add(name)
                archive_data[desc['archive']] = data
            for desc in manifest['semantic_files']:
                name = 'semantic_evaluation/' + desc['path']
                data = bundle.read(name)
                require(len(data) == desc['size_bytes'] and sha(data) == desc['sha256'], name)
                wanted.add(name)
            require(wanted == members(bundle), 'Extra or missing outer members')
            with zipfile.ZipFile(io.BytesIO(archive_data['AdaptiveGraphRAG_Resultats_Complets.zip'])) as retrieval, \
                 zipfile.ZipFile(io.BytesIO(archive_data['generation_cuda_39bd153b0fc72999.zip'])) as generation:
                self._load(retrieval, generation, bundle,
                           sha(archive_data['AdaptiveGraphRAG_Resultats_Complets.zip']))
            self.archive_count = len(archive_data)
            self.semantic_file_count = len(manifest['semantic_files'])
        if verify_full_graph:
            self.verify_full_graph()

    def _load(self, retrieval, generation, bundle, retrieval_sha):
        names = [n for n in retrieval.namelist() if n.endswith('/final_retrieval_cpu_v1/frozen_protocol.json')]
        require(len(names) == 1, 'Frozen protocol missing/ambiguous')
        final = names[0].rsplit('/', 1)[0] + '/'
        base = final.removesuffix('final_retrieval_cpu_v1/')
        self.protocol = jread(retrieval, names[0])
        require(self.protocol['protocol_sha256'] == EXPECTED_PROTOCOL_SHA256, 'Protocol hash mismatch')
        require(fp({k:v for k,v in self.protocol.items() if k != 'protocol_sha256'}) == EXPECTED_PROTOCOL_SHA256, 'Invalid protocol fingerprint')
        require(self.protocol['selected_policy'] == 'adaptive_d2' and self.protocol['systems'] == SYSTEMS, 'Unexpected policy/systems')
        require(self.protocol['d2_budgets'] == core.D2_BUDGETS and self.protocol['d2_thresholds'] == core.D2_THRESHOLDS, 'D2 config mismatch')
        require(self.protocol['d2_fact_expanded_budget'] == core.D2_FACT_EXPANDED_BUDGET, 'Expanded budget mismatch')
        require(self.protocol['graph_seed_k'] == core.GRAPH_SEED_K and self.protocol['max_input_tokens'] == core.MAX_INPUT_TOKENS, 'Retrieval budget/seed mismatch')
        require(self.protocol['embedding_revision'] == core.EMBEDDING_REVISION and self.protocol['reranker_revision'] == core.RERANKER_REVISION and self.protocol['llm_tokenizer_revision'] == core.LLM_REVISION, 'Model revision mismatch')
        self.runtime = jread(retrieval, base+'runtime.json')
        require(sha(core.SYSTEM_PROMPT.encode()) == self.runtime['prompt_sha256'], 'Prompt changed')
        qrows = jread(retrieval, final+'test_questions.json')
        self.questions = {q['uid']:q for q in qrows}
        require(len(qrows) == len(self.questions) == 80 and fp(qrows) == self.protocol['questions_sha256'], 'Question inventory mismatch')
        groups = Counter((q['domain'],q['label']) for q in qrows)
        require(set(groups) == {(d,l) for d in ('novel','medical') for l in LABELS} and set(groups.values()) == {10}, 'Unbalanced test set')
        expected = {(uid,s) for uid in self.questions for s in SYSTEMS}
        crows = jread(retrieval, final+'contexts.json')
        self.contexts = {(c['uid'],c['system']):c for c in crows}
        require(len(crows) == len(self.contexts) == 480 and set(self.contexts) == expected, 'Context inventory mismatch')
        restored = {}
        checkpoints = [n for n in retrieval.namelist() if n.startswith(final+'checkpoints/') and n.endswith('.json')]
        require(len(checkpoints) == 80, 'Retrieval checkpoint count')
        for name in checkpoints:
            data = jread(retrieval,name)
            require(data['protocol_sha256'] == EXPECTED_PROTOCOL_SHA256 and len(data['records']) == 6, 'Retrieval checkpoint protocol')
            for row in data['records']:
                key = row['uid'],row['system']
                require(key not in restored,'Duplicate retrieval checkpoint row')
                restored[key] = row
        require(restored == self.contexts, 'Context/checkpoint mismatch')
        gm = jread(generation,'manifest.json')
        self.generation_manifest = gm
        require(gm['campaign_id'] == EXPECTED_CAMPAIGN_ID and fp(gm['config']) == EXPECTED_CAMPAIGN_ID, 'Generation campaign mismatch')
        require(gm['config']['archive_sha256'] == retrieval_sha and gm['config']['retrieval_protocol_sha256'] == EXPECTED_PROTOCOL_SHA256, 'Generation/retrieval provenance mismatch')
        grows = jread(generation,'generation_details.json')
        self.generations = {(v['uid'],v['system']):v for v in grows}
        require(len(grows) == len(self.generations) == 480 and set(self.generations) == expected, 'Generation inventory mismatch')
        job_ids = {row['job_id'] for row in grows}
        require(len(job_ids) == gm['config']['jobs'] == 343 and gm['config']['observations'] == 480, 'Unique generation count')
        jobs = {jid:jread(generation,'runs/'+jid+'.json') for jid in job_ids}
        for jid,job in jobs.items():
            require(job['job_id']==jid and job['campaign_id']==EXPECTED_CAMPAIGN_ID, 'Generation checkpoint identity')
            require(job['output_tokens']==len(job['generated_token_ids']), 'Generated token count')
            require(fp({k:v for k,v in job.items() if k!='payload_sha256'})==job['payload_sha256'], 'Generation checkpoint fingerprint')
        for key,row in self.generations.items():
            context = self.contexts[key]
            q = self.questions[key[0]]
            job = jobs[row['job_id']]
            require(row['question']==q['question'] and row['label']==q['label'] and row['domain']==q['domain'], 'Question mismatch')
            require(row['answer']==job['answer'] and row['prompt_id']==job['prompt_id'], 'Generation/checkpoint answer mismatch')
            for field in ('input_tokens','output_tokens','total_tokens'):
                require(row[field]==job[field], 'Generation/checkpoint token mismatch')
            require(row['total_tokens']==row['input_tokens']+row['output_tokens'], 'Invalid token total')
            for field in ('route','input_budget','prompt_tokens','selected_chunks','source_hit','source_rr','evidence_term_overlap'):
                require(row[field]==context[field], 'Generation/context mismatch: '+field)
            require(row['input_tokens']==context['prompt_tokens']<=context['input_budget'], 'Prompt token budget mismatch')
            require(len(context['sources'])==context['selected_chunks'], 'Selected source count mismatch')
        # Keep the identity mapping solely on the server; reserve every question
        # represented in the blind sample, not merely the exact displayed answer.
        blind = jread(bundle,SEM+'human_blind_sample.json')
        self._blind = {c['review_id']: c for c in blind}
        self._private_mapping = jread(bundle,SEM+'private_mapping.json')
        manifest = jread(bundle,SEM+'manifest.json')
        require(len(blind)==len(self._blind)==len(self._private_mapping)==66 and set(self._blind)==set(self._private_mapping), 'Blind inventory mismatch')
        require(fp(blind)==manifest['sample_sha256'], 'Blind sample fingerprint')
        raw_annotations = bundle.read(SEM+'human_blind_sample_annotations.json')
        require(sha(raw_annotations)==EXPECTED_ANNOTATION_SHA256,'Annotation file fingerprint')
        annotation_rows = json.loads(raw_annotations)['annotations']
        annotations = {a['review_id']:a for a in annotation_rows}
        require(len(annotation_rows)==len(annotations)==66 and set(annotations)==set(self._blind), 'Annotation inventory mismatch')
        for rid,a in annotations.items():
            payload=self._blind[rid]['payload']
            require(a['payload_sha256']==fp(payload), 'Annotation payload fingerprint')
            for metric in METRICS:
                score=a['annotation'][metric]
                require(score is None or type(score) is int and score in (0,1,2), 'Annotation score outside rubric')
            require(a['annotation']['correctness'] is not None and a['annotation']['evidence_sufficiency'] is not None, 'Missing required annotation')
            require((a['annotation']['citation_correctness'] is None)==(not payload['bracketed_citations']), 'Citation applicability mismatch')
        mapping_rows = csvread(generation,'review_mapping.csv')
        original_mapping = {row['review_id']:row for row in mapping_rows}
        require(len(mapping_rows)==len(original_mapping)==480, 'Review mapping mismatch')
        reserved_pairs = set()
        for rid,mapping in self._private_mapping.items():
            payload = self._blind[rid]['payload']
            for review_id in mapping['cases']:
                row = original_mapping[review_id]
                pair = row['uid'], row['system']
                require(pair not in reserved_pairs, 'Duplicate mapped observation')
                reserved_pairs.add(pair)
                c = self.contexts[pair]
                gen = self.generations[pair]
                require(fp(payload)==mapping['job_id'] and gen['question']==payload['question'] and gen['answer']==payload['candidate_answer'], 'Blind case generation mismatch')
                require(payload['task_type']==gen['label'] and payload['reference_answer']==self.questions[pair[0]]['answer'] and payload['reference_evidence']==self.questions[pair[0]]['evidence'], 'Blind case reference mismatch')
                require([{'source_id':s['source_id'],'text':s['text']} for s in c['sources']]==payload['retrieved_passages'], 'Blind case context mismatch')
        self.reserved_uids = {uid for uid,_ in reserved_pairs}
        require(len(reserved_pairs)==96 and len(self.reserved_uids)==16 and reserved_pairs=={(uid,s) for uid in self.reserved_uids for s in SYSTEMS}, 'Blind reservation mismatch')
        self.public_uids = frozenset(self.questions) - self.reserved_uids
        require(len(self.public_uids)==64,'Replay availability mismatch')
        self.graph_config = jread(retrieval,base+'03_graph_rag/lightweight_v1/full_v1/config.json')
        require(self.graph_config==GRAPH_CONFIG, 'Graph configuration mismatch')
        graph_folder = base+'03_graph_rag/lightweight_v1/full_v1/'
        shard_names = sorted(n for n in retrieval.namelist() if n.startswith(graph_folder+'shards/') and n.endswith('.json'))
        require(len(shard_names)==17,'Graph shard count mismatch')
        records = [row for name in shard_names for row in jread(retrieval,name)['records']]
        self.records = {row['chunk_id']:row for row in records}
        require(len(records)==len(self.records)==4319,'Graph chunk count mismatch')
        # Count original document-scoped IDs, and verify relation endpoints.
        entities = set()
        mentions = relations = 0
        domains = Counter()
        for row in records:
            domains[row['domain']]+=1
            ids={core.make_entity_id(row['domain'],row['source'],m['key']) for m in row['mentions']}
            entities.update(ids)
            mentions+=len(row['mentions']); relations+=len(row['relations'])
            for relation in row['relations']:
                require(relation['relation_type']=='syntactic_candidate','Unexpected relation kind')
                require(all(core.make_entity_id(row['domain'],row['source'],relation[field]) in ids for field in ('subject_key','object_key')), 'Relation endpoint missing in chunk')
        self.graph_stats = {'chunks':len(records),'entities':len(entities), 'nodes':len(records)+len(entities), 'mentions':mentions,'syntactic_relations':relations,'edges':mentions+relations,'shards':len(shard_names),'domain_chunks':dict(domains)}
        require((self.graph_stats['nodes'],self.graph_stats['edges'])==(108399,282293),'Graph size mismatch')
        # Check every selected passage against its archived graph offsets. The
        # entire parquet corpus and FAISS indices are intentionally not loaded.
        checked_chunks = set()
        for c in crows:
            for passage in c['sources']:
                record=self.records[passage['chunk_id']]
                require(record['domain']==c['domain'] and record['source']==passage['source'], 'Cross-domain or source mismatch')
                text=passage['text']
                if record['chunk_id'] in checked_chunks:
                    continue
                for mention in record['mentions']:
                    require(text[mention['start_char']:mention['end_char']]==mention['entity'], 'Mention offset mismatch')
                for relation in record['relations']:
                    require(text[relation['start_char']:relation['end_char']]==relation['evidence'], 'Relation offset mismatch')
                checked_chunks.add(record['chunk_id'])
        self.checked_chunks = len(checked_chunks)
        self.summaries = {
            'generation': {group:numeric_csv(generation,filename) for group,filename in {'global':'global_summary.csv','domain':'domain_summary.csv','complexity':'complexity_summary.csv'}.items()},
            'retrieval': {group:numeric_csv(retrieval,final+filename) for group,filename in {'global':'global_summary.csv','domain':'domain_summary.csv','complexity':'complexity_summary.csv','routing':'routing_distribution.csv','d2_gains':'d2_gains.csv'}.items()},
            'semantic': {group:numeric_csv(bundle,SEM+'semantic_comparison_v1/'+filename) for group,filename in {'global':'semantic_global.csv','domain':'semantic_by_domain.csv','complexity':'semantic_by_complexity.csv','paired':'semantic_d2_paired.csv','ablation':'semantic_ablation.csv'}.items()},
            'semantic_metadata':jread(bundle,SEM+'semantic_comparison_v1/metadata.json'),
            'classification_validation':numeric_csv(retrieval,'archive_audit/classification_validation.csv'),
            'pilot_systems':numeric_csv(retrieval,'archive_audit/six_systems_summary.csv')
        }
        self._full_graph_verified = False

    def verify_full_graph(self):
        """Use the unchanged original graph builder on all 17 archived shards."""
        graph = core.build_light_graph(list(self.records.values()))
        require(graph.number_of_nodes()==self.graph_stats['nodes'] and graph.number_of_edges()==self.graph_stats['edges'],'Full graph rebuild mismatch')
        actual=Counter(d['kind'] for _,d in graph.nodes(data=True))
        require(actual['entity']==self.graph_stats['entities'] and actual['chunk']==self.graph_stats['chunks'],'Full graph types mismatch')
        self._full_graph_verified=True
        return {'nodes':graph.number_of_nodes(),'edges':graph.number_of_edges(),'weak_components':core.nx.number_weakly_connected_components(graph)}

    def audit(self):
        return {'bundle_sha256':EXPECTED_BUNDLE_SHA256,'protocol_sha256':EXPECTED_PROTOCOL_SHA256,
                'generation_campaign':EXPECTED_CAMPAIGN_ID,'archives_verified':self.archive_count,
                'semantic_files_verified':self.semantic_file_count,'questions':len(self.questions),
                'contexts':len(self.contexts),'generations':len(self.generations),
                'unique_generations':self.generation_manifest['config']['jobs'], 'blind_cases':len(self._blind),
                'reserved_questions':len(self.reserved_uids),'replay_questions':len(self.public_uids),
                'graph':self.graph_stats,'graph_offsets_verified_chunks':self.checked_chunks,
                'full_graph_rebuilt':self._full_graph_verified,
                'live_model_loaded':False,'human_evaluation_collection':False}

    def list_questions(self, domain=None, label=None):
        return [{k:self.questions[uid][k] for k in ('uid','domain','label','question')}
                for uid in sorted(self.public_uids)
                if (domain is None or self.questions[uid]['domain']==domain)
                and (label is None or self.questions[uid]['label']==label)]

    def replay(self, uid):
        if uid not in self.public_uids:
            raise KeyError(uid)
        q=self.questions[uid]
        fields=('system','route','input_budget','input_tokens','output_tokens','total_tokens','selected_chunks',
                'answer','rouge_l_local','source_hit','source_rr','evidence_term_overlap','has_citation',
                'has_invalid_citation','abstention_prefix')
        return {'mode':'archived_replay','question':{k:q[k] for k in ('uid','domain','label','question')},
                'benchmark_reference':q['answer'], 'classification_probabilities':None,'risk_signals':None,
                'trace_note':'Predicted probabilities and risk signals were not archived in this final context file; the label is the benchmark category.',
                'systems':[{**{k:self.generations[(uid,s)][k] for k in fields},'sources':self.contexts[(uid,s)]['sources']} for s in SYSTEMS]}

    def subgraph(self, uid, system, max_entities=35):
        if uid not in self.public_uids or system not in SYSTEMS:
            raise KeyError((uid,system))
        if not 1 <= max_entities <= 100:
            raise ValueError('max_entities must be between 1 and 100')
        sources=self.contexts[(uid,system)]['sources']
        records=[self.records[s['chunk_id']] for s in sources]
        graph=core.build_light_graph(records)
        candidates=[n for n,attr in graph.nodes(data=True) if attr['kind']=='entity']
        # DISPLAY filter, not a retrieval algorithm: favor mentions shared by
        # several retrieved passages, then total degree, then stable ID.
        def key(n):
            distinct_chunks={v for _,v,d in graph.out_edges(n,data=True) if d['kind']=='mention'}
            return (-len(distinct_chunks),-graph.degree(n),n)
        chosen=set(sorted(candidates,key=key)[:max_entities])
        chosen.update(n for n,d in graph.nodes(data=True) if d['kind']=='chunk')
        graph_view=graph.subgraph(chosen)
        return {'mode':'archived_passage_subgraph','system':system,'uid':uid,
                'layout_note':'Display subset selected by shared mentions and degree; these are not archived PPR scores or verified factual triples.',
                'total_entities':len(candidates),'shown_entities':min(len(candidates),max_entities),
                'truncated':len(candidates)>max_entities,
                'nodes':[{'id':n,**dict(d)} for n,d in graph_view.nodes(data=True)],
                'edges':[{'id':f'e{i}','from':u,'to':v,**dict(d)} for i,(u,v,d) in enumerate(graph_view.edges(data=True))]}
