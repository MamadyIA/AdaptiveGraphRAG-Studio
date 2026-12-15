from dataclasses import replace
from hashlib import sha256
import json

import pytest

from rag_engine.et25 import Passage, PassageCatalog, QuerySignals, VectorHit, retrieve
from rag_engine.information_gap import DirectContext, EntityMatch, EntityTarget, ExplorationBudget, Targets
from rag_engine.integration_provenance import Authorities, ContentIndex, TrustedGraph
from rag_engine.network_exploration import (DirectCandidate, Evidence, Incidence, acquire_wider_direct, build_index, explore,
                                            prepare_request)
from rag_engine.protected_integration import (Assessment, Block, Placement, Policy, Rendered, Services, Snapshot, Versions,
                                               plan, remaining_acquisition_budget)
from rag_engine.w_provenance import WIndexBinding, WSourceIndex


def render(question, items):
    prompt = f'Instructions for context\nQuestion: {question}\n'
    placements = []
    for block, item in items:
        block_start = len(prompt)
        prompt += f'[{block.block_id}] ({item.passage.document})\n'
        placements.append(Placement(block, len(prompt), len(prompt)+len(item.text), block_start, len(prompt)+len(item.text)+1))
        prompt += item.text + '\n'
    return Rendered(prompt+'End of context', tuple(placements))


def setup(*, size=10, fitted=None, entrants=(10, 11), redacted_copy=False, shared_anchor=False):
    texts = [' '.join(f'w{i}{letter}' for letter in 'abcdefg') for i in range(14)]
    if redacted_copy:
        texts[10] = texts[0]
    starts = [100*i for i in range(14)]
    if shared_anchor:
        texts[10] = 'w0a ' + texts[10][4:]
        starts[10] = starts[0]
    passages = tuple(Passage(f'p{i}', i, 'doc', starts[i], starts[i]+len(t), len(t.split())) for i,t in enumerate(texts))
    catalog = PassageCatalog('fiction', 'corpus-v1', 'graph-v1', 14, passages)
    et25 = retrieve(catalog, QuerySignals(tuple(VectorHit(i, 1, i) for i in range(size)), (), (), 'v', 'e', 't'))
    edges = [Incidence(f'r{i}', 'seed', f'n{i}', 'mention', Evidence(f'p{i}', 0, 3, f'src{i}')) for i in entrants]
    graph = build_index(catalog, 'sealed-graph', {'seed':'doc', **{f'n{i}':'doc' for i in entrants}}, edges)
    fitted = tuple(range(size)) if fitted is None else fitted
    fitted_ids = tuple(f'p{i}' for i in fitted)
    question = 'Need Acme'
    budget = ExplorationBudget(2, 100, 200, 40, 100)
    request = prepare_request(question, et25, graph, document_scope={'doc'}, budget=budget,
                              context=DirectContext(fitted_ids, True, True),
                              extractor=lambda q: Targets((EntityTarget('acme',(5,9),True), EntityTarget('old',(0,4),True))),
                              entity_matches=(EntityMatch('acme','seed','doc','resolved'),))
    blob = json.dumps({'corpus_version':catalog.corpus_version,'domain':catalog.domain,'passages': [
        {'passage_id':p.passage_id,'document':p.document,'start':p.start,'end':p.end,'text':t,
         'sha256':sha256(t.encode()).hexdigest()} for p,t in zip(passages,texts,strict=True)]}).encode()
    content = ContentIndex(blob, catalog, trusted_sha256=sha256(blob).hexdigest())
    rows = tuple(DirectCandidate('vector', e.evidence, 'i1', 'v1') for e in edges)
    w_blob = json.dumps({'corpus_version':catalog.corpus_version,'index_version':'i1','channel_versions':{'vector':'v1'},
                         'rows':[{'source':r.evidence.source,'channel':'vector','passage':r.evidence.passage,'document':'doc',
                                  'start':r.evidence.start,'end':r.evidence.end} for r in rows]}).encode()
    digest = sha256(w_blob).hexdigest()
    index = WSourceIndex(w_blob, trusted_sha256=digest)
    binding = WIndexBinding(digest,'i1',(('vector','v1'),))
    authorities = Authorities(content, TrustedGraph(graph, expected_receipt='sealed-graph'), index, binding)
    g = explore(request, compatibility=lambda q,e:1, type_weight=lambda k:1, clock=lambda:0)
    w = acquire_wider_direct(request, rows, source_index=index, binding=binding, clock=lambda:0)
    context = render(question, tuple((Block(pid,f'D{i}'), content.passages[pid]) for i,pid in enumerate(fitted_ids)))
    versions = Versions(catalog.corpus_version,catalog.graph_version,content.digest,graph.receipt,'renderer','tokenizer')
    baseline = Snapshot(tuple(row.passage.passage_id for row in et25.ranking),context,len(context.prompt.split()),versions)

    def score(q,p):
        return .9 if p.passage.passage_id == 'p10' else .8 if p.passage.passage_id == 'p11' else .4

    def assess(q,p):
        return Assessment(frozenset({'acme'}) if p.passage.passage_id in ('p10','p11') else frozenset(), ((0,3),), True)

    services = Services('synthetic-common',score,assess,'renderer',render,'tokenizer',lambda text:len(text.split()))
    return request, baseline, g, w, authorities, services


def run(fixture, *, arm='G', policy=Policy(.6,.3,.1,600), **kwargs):
    request, base, g, w, auth, services = fixture
    options = dict(arm=arm, authorities=auth, services=services, policy=policy, enabled=True, deadline=1, clock=lambda:0)
    return plan(request, base, g if arm=='G' else w, **(options | kwargs))


def test_append_and_common_w_g_decisions_ignore_incomparable_acquisition_scores():
    fixture = setup(size=3)
    g = replace(fixture[2], candidates=tuple(replace(c, relevance=-999, cost=500) for c in fixture[2].candidates))
    fixture = (*fixture[:2], g, *fixture[3:])
    left, right = run(fixture), run(fixture, arm='W')
    assert left.output == right.output and left.events == right.events and left.changes == 2
    assert left.output.ranked == ('p0','p1','p2','p10','p11')
    assert left.output.rendered.placements[:3] == fixture[1].rendered.placements


def test_two_replacements_and_fitted_prefix_is_independent_of_ranking():
    fixture = setup(fitted=(1,2,3,4,5,6,7,8,9))  # p5 is protected only by its fitted position.
    got = run(fixture)
    assert got.changes == 2 and got.output.ranked[-2:] == ('p11','p10')
    assert got.output.ranked[:6] == fixture[1].ranked[:6]
    assert got.output.rendered.placements[:5] == fixture[1].rendered.placements[:5]


def test_all_rank_slots_can_be_protected_across_the_two_prefixes():
    fixture = setup(fitted=tuple(range(5,10)))
    got = run(fixture)
    assert got.output is fixture[1]
    assert all(e.reason=='no_unprotected_direct_slot' for e in got.events)


@pytest.mark.parametrize('similar, anchored', [(True,False),(False,True)])
def test_deduplication_uses_text_and_absolute_evidence_spans(similar,anchored):
    fixture = setup(size=3, entrants=(10,), redacted_copy=similar, shared_anchor=anchored)
    result = run(fixture)
    assert result.output is fixture[1]
    assert result.events[-1].reason == 'redundant_evidence'


@pytest.mark.parametrize('value',[.5,None,float('nan'),True])
def test_low_or_unavailable_common_score_blocks_candidate(value):
    fixture = setup(size=3, entrants=(10,))
    result = run(fixture, services=replace(fixture[-1], score=lambda q,p: value))
    assert result.output is fixture[1]
    assert result.events[-1].reason == 'relevance_unavailable_or_below_floor'


def test_replacement_margin_and_unknown_victim():
    fixture = setup(entrants=(10,))
    assert run(fixture, policy=Policy(.6,.3,.51,600)).events[-1].reason == 'replacement_score_unavailable_or_margin_not_met'
    services = fixture[-1]
    def assess(q,p):
        return Assessment(complete=False) if p.passage.passage_id == 'p9' else services.assess(q,p)
    assert run(fixture, services=replace(services,assess=assess)).output is fixture[1]


def test_protects_only_available_target_coverage():
    fixture = setup(entrants=(10,))
    services = fixture[-1]
    def assess(q,p):
        return Assessment(frozenset({'old'}), ((0,3),), True) if p.passage.passage_id == 'p9' else services.assess(q,p)
    result = run(fixture, services=replace(services,assess=assess))
    assert result.output is fixture[1]
    assert result.events[-1].reason=='unique_or_indeterminate_coverage'


@pytest.mark.parametrize('tamper',['g_row','g_version','w_row','w_index','text'])
def test_untrusted_candidate_receipts_and_source_digest(tamper):
    fixture = setup(entrants=(10,))
    req, base, g, w, auth, services = fixture
    if tamper=='text':
        with pytest.raises(ValueError, match='digest mismatch'):
            ContentIndex(b'{}', req.et25.catalog, trusted_sha256=auth.content.digest)
        return
    if tamper=='g_row':
        g = replace(g,candidates=(replace(g.candidates[0],path=(replace(g.candidates[0].path[0],row_id='forged'),)),))
    elif tamper=='g_version':
        g = replace(g,candidates=(replace(g.candidates[0],graph_version='stale'),))
    elif tamper=='w_row':
        c = w.candidates[0]
        w = replace(w,candidates=(replace(c,evidence=replace(c.evidence,source='forged')),))
    else:
        w = replace(w,w_index_receipt=None)
    got = run((req,base,g,w,auth,services),arm=tamper[0].upper())
    assert got.status == 'integrity_fallback' and got.output is base


def test_token_cap_counts_full_prompt_and_rejects_optional_block_only():
    fixture = setup(size=3,entrants=(10,))
    counter = lambda text: 4097 if 'extra:p10' in text else len(text.split())
    result = run(fixture,services=replace(fixture[-1],count_tokens=counter))
    assert result.output is fixture[1] and result.events[-1].reason=='token_budget'


@pytest.mark.parametrize('mode',['late','dropped','truncated','metadata','recount'])
def test_atomic_rollback_after_first_staged_change(mode):
    fixture = setup(size=3)
    now, calls, final_counts = [0.0], [0], [0]
    def renderer(q,items):
        calls[0] += 1
        result = render(q,items)
        if calls[0] == 2:
            if mode=='late':
                now[0] = 1
            elif mode=='dropped':
                return render(q,items[1:])
            elif mode=='truncated':
                return replace(result,prompt=result.prompt.replace('w11a','X',1))
            elif mode=='metadata':
                return replace(result,prompt=result.prompt.replace('[D0]', '[XX]',1))
        return result
    def count(prompt):
        if 'extra:p11' in prompt:
            final_counts[0] += 1
        return len(prompt.split()) + int(mode=='recount' and final_counts[0]>1)
    result = run(fixture, services=replace(fixture[-1],render=renderer,count_tokens=count),clock=lambda:now[0])
    assert any(e.reason=='staged' for e in result.events)
    assert result.status == ('deadline_fallback' if mode=='late' else 'integrity_fallback')
    assert result.output is fixture[1] and result.changes == 0


def test_disabled_by_default_and_no_evaluator_inputs():
    request, base, g, _,auth,services = setup()
    result = plan(request,base,g,arm='G',authorities=auth,services=services,policy=Policy(.6,.3,.1,10),deadline=0)
    assert result.output is base and result.status == 'disabled'
    with pytest.raises(TypeError,match='unexpected keyword'):
        run(setup(),reference_answer='private')
    with pytest.raises(TypeError,match='unexpected keyword'):
        run(setup(),annotations={'gold':'private'})
    assert remaining_acquisition_budget(request.budget,1,clock=lambda:.95).remaining_ms==50


def test_w_budget_is_separate_from_graph_incidences():
    fixture = setup()
    assert run(fixture,arm='W',policy=Policy(.6,.3,.1,1)).status == 'acquisition_budget_fallback'
    assert run(fixture,arm='G',policy=Policy(.6,.3,.1,1)).status == 'integrated'
