"""Retrieval-only D2: same policy and helpers as frozen notebook. No gold data."""
import time
from rag_engine import frozen_core as c

def retrieve(question,domain,progress=lambda _:None):
    start=time.perf_counter()
    progress('classification')
    decision=c.classify_complexity(question)
    label=decision['predicted_label']; budget=c.D2_BUDGETS[label]; initial_budget=budget
    progress('vector')
    vector,vector_time=c.vector_retrieve(question,domain,top_k=c.FINAL_TOP_K)
    initial=c.prepare_d2_context(question,vector,budget)
    features=c.extract_query_features(question)
    signals=c.d2_evidence_signals(features,vector,initial)
    risks=c.identify_retrieval_risks(signals,decision)
    route=c.select_d2_route(decision,risks)
    routed=vector; graph_metrics=None; reranker_metrics=None
    progress(route if route!='vector' else 'context')
    if route=='rerank':
        routed,reranker_metrics=c.vector_retrieve_reranked(question,domain,candidate_k=c.CANDIDATE_K,top_k=c.FINAL_TOP_K)
        if label=='fact_retrieval':budget=c.D2_FACT_EXPANDED_BUDGET
    elif route=='graph':
        graph,graph_metrics=c.graph_retrieve(question,domain,top_k=c.FINAL_TOP_K,seed_k=c.GRAPH_SEED_K)
        routed=c.fuse_passages(vector,graph,top_k=2*c.FINAL_TOP_K)
    final=c.prepare_d2_context(question,routed,budget) if route!='vector' else initial
    ctx=final['context_data']; final_signals=c.d2_evidence_signals(features,vector,final)
    progress('context')
    return {'question':question,'domain':domain,'classification':decision,'query_features':features,
      'initial_route':'vector','route':route,'initial_budget':initial_budget,'budget':budget,
      'initial_signals':signals,'initial_risks':risks,'final_signals':final_signals,
      'final_risks':c.identify_retrieval_risks(final_signals,decision),
      'initial_sources':initial['context_data']['sources'],'sources':ctx['sources'],'messages':ctx['messages'],
      'retrieval_input_tokens':ctx['input_tokens'],'selected_chunks':ctx['selected_chunks'],
      'excluded_chunks':ctx['excluded_chunks'],'removed_duplicates':final['removed_duplicates'],
      'graph_metrics':graph_metrics,'reranker_metrics':reranker_metrics,'vector_time_s':vector_time,
      'retrieval_pipeline_s':time.perf_counter()-start}
