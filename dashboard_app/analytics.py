"""Aggregate verified frozen observations. Never expose raw blind identities."""
from collections import Counter
from itertools import groupby
from math import isfinite
from statistics import median
import numpy as np
from rag_engine.config import SYSTEMS, LABELS, D2_BASE

BOOTSTRAPS = 20_000
BOOT_SEED = 20261128
METRICS = {
    'rouge_l_local': 100, 'evidence_term_overlap': 100,
    'source_hit': 100, 'source_rr': 100,
    'input_tokens': 1, 'output_tokens': 1, 'total_tokens': 1,
    'selected_chunks': 1, 'has_citation': 100,
    'has_invalid_citation': 100, 'abstention_prefix': 100,
}
CI_METRICS = ('rouge_l_local','evidence_term_overlap','source_hit','source_rr','input_tokens','total_tokens')

def summarize(rows):
    return [{'system': system, 'questions': len(rows[system]), **{
        field: float(np.mean([r[field] for r in rows[system]]) * scale)
        for field, scale in METRICS.items()}} for system in SYSTEMS]

def _observations(store, domain, label):
    questions = sorted((q for q in store.questions.values()
                        if (domain is None or q['domain'] == domain)
                        and (label is None or q['label'] == label)),
                        key=lambda q:(q['domain'],q['label'],q['uid']))
    uids = [q['uid'] for q in questions]
    rows = {s:[store.generations[(u,s)] for u in uids] for s in SYSTEMS}
    return questions, rows


def _scope_summary(questions, rows, domain, label):
    return {
        'domain': domain,
        'label': label,
        'questions': len(questions),
        'observations': len(questions) * len(SYSTEMS),
        'unique_generations': len({row['job_id'] for values in rows.values() for row in values}),
    }


def build_home_scope(store, domain=None, label=None):
    questions, rows = _observations(store, domain, label)
    return {
        'scope': _scope_summary(questions, rows, domain, label),
        'systems': summarize(rows),
    }


def build_scope(store, domain=None, label=None, *, interval_metrics=CI_METRICS, baselines=SYSTEMS[:-1]):
    questions, rows = _observations(store, domain, label)
    summary = summarize(rows)
    strata = [list(g) for _,g in groupby(range(len(questions)), key=lambda i:(questions[i]['domain'],questions[i]['label']))]
    rng = np.random.default_rng(BOOT_SEED)
    indices = np.concatenate([rng.choice(g,size=(BOOTSTRAPS,len(g)),replace=True) for g in strata],axis=1)
    paired = []
    for metric in interval_metrics:
        scale = METRICS[metric]
        x = np.array([r[metric] for r in rows['adaptive_d2']],dtype=float)
        for baseline in baselines:
            y = np.array([r[metric] for r in rows[baseline]],dtype=float)
            delta = x-y
            boot = delta[indices].mean(axis=1)*scale
            lo,hi = np.quantile(boot,[.025,.975])
            row = dict(metric=metric,baseline=baseline,n=len(x),d2_mean=float(x.mean()*scale),baseline_mean=float(y.mean()*scale),delta=float(delta.mean()*scale),ci_low=float(lo),ci_high=float(hi),higher=int(np.sum(delta>1e-12)),equal=int(np.sum(np.abs(delta)<=1e-12)),lower=int(np.sum(delta< -1e-12)))
            if metric.endswith('_tokens'):
                reduction = 100*(1-x[indices].mean(axis=1)/y[indices].mean(axis=1))
                rlo,rhi = np.quantile(reduction,[.025,.975])
                row.update(reduction_pct=float(100*(1-x.mean()/y.mean())),reduction_ci_low=float(rlo),reduction_ci_high=float(rhi))
            paired.append(row)
    routes = Counter(r['route'] for r in rows['adaptive_d2'])
    routing = [{'route':r,'count':routes[r]} for r in ('vector','rerank','graph')]
    by_label = []
    for cat in LABELS:
        sub = {s:[r for r in rows[s] if r['label']==cat] for s in SYSTEMS}
        if sub[SYSTEMS[0]]:
            by_label.extend({'label':cat,**r} for r in summarize(sub))
    jobs = {row['job_id']: row.get('generation_time_s_unique_job') for values in rows.values() for row in values}
    times = [value for value in jobs.values() if isinstance(value, (int, float)) and isfinite(value)]
    return {'scope':_scope_summary(questions, rows, domain, label),
            'systems':summary,'routing':routing,'by_label':by_label,'paired':paired,
            'generation_jobs': {'n': len(jobs), 'latency_n': len(times),
                                'latency_median_s': median(times) if times else None},
            'bootstrap':{'resamples':BOOTSTRAPS,'seed':BOOT_SEED,'stratification':'domain,label','unit':'paired question','confidence':.95,'method':'percentile','strata':len(strata)}}

def cached_scope(store, cache, domain=None, label=None, *, report=False):
    # The printable report only shows the two Vector intervals. The complete
    # API keeps every interval and the exact same resample sequence.
    key = (domain, label, 'rapport') if report else (domain, label)
    if key not in cache:
        if report:
            cache[key] = build_scope(
                store, domain, label,
                interval_metrics=('rouge_l_local', 'total_tokens'),
                baselines=('vector',),
            )
        else:
            cache[key] = build_scope(store, domain, label)
    return cache[key]


def build_overview(store):
    audit = store.audit()
    return {'audit':audit,'classification':store.summaries['classification_validation'],
            'semantic':store.summaries['semantic'], 'semantic_metadata':store.summaries['semantic_metadata'],
            'pilot':store.summaries['pilot_systems'],
            'd2_config':{'budgets':D2_BASE['budgets'],'fact_expanded_budget':D2_BASE['fact_expanded_budget'],'thresholds':D2_BASE['thresholds'],'top_k':D2_BASE['top_k'],'candidate_k':D2_BASE['candidate_k'],'graph_config':D2_BASE['graph_config']}}
