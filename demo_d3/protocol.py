"""Rules fixed independently of the D3 evaluation results."""

from rag_engine.config import D2_BASE

VERSION = 'AGR-D3-FINAL-v1'
PRIMARY = ('vector', 'rerank', 'graph', 'd2', 'd3')
CONTROLS = ('unprotected_g1', 'unprotected_g5', 'd3_g5')
PROTECTED_PREFIX = 5
MAX_COMPLEMENTS = 2
MAX_PATH_EDGES = 4
RELEVANCE_FLOOR = 0.55
NOVELTY_FLOOR = 0.90
REPLACEMENT_MARGIN = 0.025
GENERATION_LIMIT = 128


def parameters():
    return {
        'version': VERSION, 'd2': D2_BASE, 'primary': PRIMARY, 'controls': CONTROLS,
        'protected_rendered_prefix': PROTECTED_PREFIX, 'max_complements': MAX_COMPLEMENTS,
        'max_provenance_path_edges': MAX_PATH_EDGES,
        'relevance_floor': RELEVANCE_FLOOR, 'novelty_floor': NOVELTY_FLOOR,
        'replacement_margin': REPLACEMENT_MARGIN,
        'relevance': 'inner product with the same normalized BGE query and archived FAISS passage vectors',
        'novelty': 'one minus maximum D2 five-word shingle Jaccard against rendered passages',
        'coverage': 'exact contiguous normalized words for reliable V2 entity targets; relations indeterminate',
        'routing': 'D2 plus missing reliable entity; dispersed reliable entities add low coverage only for reasoning or summarization',
        'integration': 'PPR rank order; append first, then replace one trailing eligible rendered source in place; exact token recount',
        'cohort': '46 sealed V2 evaluation aliases on the 80-case historical D2 set, excluding blind reservations',
        'generation_cohort': 'lowest alias in each domain and reference-category stratum of the retrieval cohort',
        'generation_limit': GENERATION_LIMIT,
    }
