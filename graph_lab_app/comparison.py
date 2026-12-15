"""Server-side qualification and exports of Graph Lab aggregates."""

import csv
import io
import sqlite3
from threading import Lock
from typing import Annotated, Literal

from fastapi import HTTPException, Query
from fastapi.responses import Response

from rag_engine.config import LABELS

from .protocol import VARIANTS, protocol
from .spacy_enriched import CORPUS_SHA, VERSION as G5_VERSION, corpus_fingerprint
from .verified import ResourceError

Domain = Literal['novel', 'medical', 'all']
QuestionType = Literal['all', 'fact_retrieval', 'complex_reasoning', 'contextual_summarize', 'creative_generation']
GraphVariant = Literal['G0', 'G1', 'G2', 'G3', 'G4', 'G5']
ALL_GRAPHS = (*VARIANTS, 'G5')
DOMAINS = ('novel', 'medical')
RETRIEVAL = ('domain', 'label', 'variant', 'n', 'overlap', 'source_hit', 'mrr', 'converged')
TOPOLOGY = ('domain', 'variant', 'nodes', 'simple_edges', 'mean_degree', 'components')
PROVENANCE = ('protocol', 'source_graph_sha256', 'results_sha256')
G5_PROTOCOL = (
    'Graph Lab G1 vector-only replay, fixed mentions and document scope; relation weight 0.25; alpha 0.85; '
    'top10; no gold input to extraction; benchmark labels only for evaluation'
)
G5_UNAVAILABLE = 'Les résultats G5 sont manquants ou leur intégrité ne peut pas être vérifiée.'


def _control_rows(rows, dimensions, metrics):
    index = {}
    for row in rows:
        key = tuple(row[name] for name in dimensions)
        if key in index:
            raise ValueError('Périmètre de contrôle G1 dupliqué.')
        index[key] = tuple(row[name] for name in metrics)
    return index


class Comparison:
    def __init__(self, base, enriched):
        self.base = base
        self.enriched = enriched
        self.lock = Lock()
        self.qualified_pair = None

    def verified(self):
        base = self.base.verified()
        try:
            enriched = self.enriched.verified()
        except ResourceError as error:
            raise HTTPException(503, f'Vérification G5 : {error}') from None
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise HTTPException(503, G5_UNAVAILABLE) from None

        with self.lock:
            if self.qualified_pair is None or any(
                previous is not current for previous, current in zip(self.qualified_pair, (base, enriched))
            ):
                self._check(base, enriched)
                self.qualified_pair = (base, enriched)

        # Comparison must refer to the snapshots still in use when the response is produced.
        if base is not self.base.verified():
            raise HTTPException(503, 'La base G0–G4 a changé pendant le contrôle G5. Réessayez.')
        try:
            if enriched is not self.enriched.verified():
                raise HTTPException(503, 'Les résultats G5 ont changé pendant le contrôle. Réessayez.')
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise HTTPException(503, G5_UNAVAILABLE) from None
        return base, enriched

    def _check(self, base, enriched):
        try:
            source = enriched.summary
            if source['source_graph_sha256'] != base.digests['lab.sqlite']:
                raise ValueError('Empreinte source G5 différente de la base G0–G4 vérifiée.')

            with self.base.connection() as database:
                corpus, _ = corpus_fingerprint(database)
            if source['corpus_sha256'] != corpus or corpus != CORPUS_SHA:
                raise ValueError('Corpus G5 incompatible avec le corpus vérifié de G0–G4.')

            base_protocol = {k: value for k, value in base.summary['protocol'].items() if k != 'fingerprint'}
            if (base_protocol != protocol() or source['protocol'] != G5_PROTOCOL
                    or source['new_generation'] is not False):
                raise ValueError('Protocoles de récupération G0–G4 et G5 incompatibles.')

            for category in ('retrieval', 'topology'):
                if {row['variant'] for row in source[category]} != {'G1', 'G5'}:
                    raise ValueError('Variantes G5 publiées incompatibles.')
            retrieval = ('n', 'overlap', 'source_hit', 'mrr', 'converged')
            expected_scopes = {(dom, label) for dom in (*DOMAINS, 'all') for label in ('all', *LABELS)}
            for variant, snapshot in (('G1', base), ('G1', enriched), ('G5', enriched)):
                rows = [row for row in snapshot.summary['retrieval'] if row['variant'] == variant]
                index = _control_rows(rows, ('domain', 'label'), retrieval)
                if index.keys() != expected_scopes:
                    raise ValueError(f'Périmètres de récupération {variant} incomplets.')
                if snapshot is base:
                    reference = index
                elif variant == 'G1' and index != reference:
                    raise ValueError('Agrégats de récupération de contrôle G1 différents.')

            topology = ('nodes', 'simple_edges', 'mean_degree', 'components')
            for variant, snapshot in (('G1', base), ('G1', enriched), ('G5', enriched)):
                rows = [row for row in snapshot.summary['topology'] if row['variant'] == variant]
                index = _control_rows(rows, ('domain',), topology)
                if index.keys() != {(domain,) for domain in DOMAINS}:
                    raise ValueError(f'Périmètres topologiques {variant} incomplets.')
                if snapshot is base:
                    reference = index
                elif variant == 'G1' and index != reference:
                    raise ValueError('Agrégats topologiques de contrôle G1 différents.')
        except (OSError, KeyError, TypeError, AttributeError, sqlite3.Error):
            raise HTTPException(503, 'Traçabilité G1–G5 incomplète ou base illisible.') from None
        except ValueError as error:
            raise HTTPException(503, str(error)) from None

    def _inputs(self, variants):
        base, enriched = self.verified() if 'G5' in variants else (self.base.verified(), None)
        return base, enriched

    @staticmethod
    def _provenance(snapshot, base, variant):
        return {
            'protocol': G5_VERSION if variant == 'G5' else base.summary['protocol']['fingerprint'],
            'source_graph_sha256': base.digests['lab.sqlite'],
            'results_sha256': snapshot.digests['summary.json'],
        }

    def _rows(self, category, variants, base, enriched):
        for variant in ALL_GRAPHS:
            if variant not in variants:
                continue
            snapshot = enriched if variant == 'G5' else base
            provenance = self._provenance(snapshot, base, variant)
            for row in snapshot.summary[category]:
                if row['variant'] == variant:
                    yield row, provenance

    def retrieval(self, domain, label, variants):
        base, enriched = self._inputs(variants)
        metrics = (*RETRIEVAL, 'paired_delta_vs_G1', 'new_passages')
        rows = ({**{name: row.get(name) for name in metrics}, **provenance}
                for row, provenance in self._rows('retrieval', variants, base, enriched)
                if (row['domain'], row['label']) == (domain, label))
        return _csv('graph_lab_recuperation.csv', (*metrics, *PROVENANCE), rows)

    def topology(self, domain, variants):
        base, enriched = self._inputs(variants)
        metrics = (*TOPOLOGY, 'pairs_retained_targeted_5pct')
        rows = [{**{name: row.get(name) for name in metrics}, **provenance}
                for row, provenance in self._rows('topology', variants, base, enriched)
                if domain == 'all' or row['domain'] == domain]
        if domain == 'all':
            global_rows = []
            for variant in ALL_GRAPHS:
                scoped = [row for row in rows if row['variant'] == variant]
                if not scoped:
                    continue
                nodes = sum(row['nodes'] for row in scoped)
                edges = sum(row['simple_edges'] for row in scoped)
                global_rows.append({
                    'domain': 'all', 'variant': variant, 'nodes': nodes, 'simple_edges': edges,
                    'mean_degree': 2 * edges / nodes if nodes else None,
                    'components': sum(row['components'] for row in scoped),
                    **{field: scoped[0][field] for field in PROVENANCE},
                })
            rows = global_rows + rows
        return _csv('graph_lab_topologie.csv', (*metrics, *PROVENANCE), rows)


def _csv(filename, fields, rows):
    body = io.StringIO()
    writer = csv.DictWriter(body, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return Response(body.getvalue(), media_type='text/csv',
                    headers={'Content-Disposition': f'attachment; filename="{filename}"'})


def install_exports(app, comparison):
    @app.get('/api/graph-lab/export/retrieval.csv')
    def export_retrieval(domain: Domain = 'all', label: QuestionType = 'all',
                         variant: Annotated[list[GraphVariant] | None, Query()] = None):
        return comparison.retrieval(domain, label, variant or ALL_GRAPHS)

    @app.get('/api/graph-lab/export/topology.csv')
    def export_topology(domain: Domain = 'all',
                        variant: Annotated[list[GraphVariant] | None, Query()] = None):
        return comparison.topology(domain, variant or ALL_GRAPHS)
