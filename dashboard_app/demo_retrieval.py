"""Model-free retrieval demo over the distributable synthetic corpus."""
import json
import re
from collections import Counter
from math import sqrt
from pathlib import Path
from zipfile import ZipFile

import networkx as nx

ARCHIVE = Path(__file__).resolve().parent / 'demo_data/AdaptiveGraphRAG_Studio_Demo.zip'
EXAMPLE = 'Comment rejoindre le marché depuis la place des Tilleuls ?'
STOP_WORDS = frozenset('a au aux ce cet cette dans de des du en est et l la le les par pour que quel quelle qui sur un une vers'.split())


def terms(text):
    return Counter(word for word in re.findall(r'[^\W_]+', text.casefold()) if word not in STOP_WORDS)


def similarity(left, right):
    product = sum(count * right[word] for word, count in left.items())
    if product == 0:
        return 0.0
    return product / sqrt(sum(x*x for x in left.values()) * sum(x*x for x in right.values()))


class DemoRetrieval:
    def __init__(self, archive=ARCHIVE):
        with ZipFile(archive) as source:
            if source.namelist() != ['corpus.json']:
                raise ValueError('Inventaire de l’archive de démonstration invalide.')
            self.passages = {item['id']: item for item in json.loads(source.read('corpus.json'))}
        self.vectors = {key: terms(row['text']) for key, row in self.passages.items()}
        self.graph = nx.Graph()
        for key, row in self.passages.items():
            self.graph.add_node(key)
            for entity in row['entities']:
                self.graph.add_edge(key, f'entité:{entity}')

    def search(self, query):
        query_terms = terms(query)
        seeds = {key: similarity(query_terms, vector) for key, vector in self.vectors.items()}
        if not any(seeds.values()):
            return {'mode': 'synthetic_demo', 'lexical': [], 'graph': []}
        reachable = set().union(*(nx.node_connected_component(self.graph, key) for key, score in seeds.items() if score))
        graph_scores = nx.pagerank(self.graph.subgraph(reachable), personalization=seeds)

        def ranked(scores):
            candidates = [key for key in self.passages if scores.get(key, 0) > 0]
            ids = sorted(candidates, key=lambda key: (-scores[key], key))[:3]
            return [self.passages[key] | {'score': round(scores[key], 6)} for key in ids]

        return {'mode': 'synthetic_demo', 'lexical': ranked(seeds), 'graph': ranked(graph_scores)}
