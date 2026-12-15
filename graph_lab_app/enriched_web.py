"""Public G5 aggregates and paged inspection of candidate relations."""

from contextlib import closing
from html import escape
import json
import sqlite3
from pathlib import Path
from typing import Literal
from urllib.parse import urlencode

from fastapi import Query

from studio_ui.shell import LAB_SECTIONS, document, section_links

from .comparison import Comparison, G5_UNAVAILABLE as UNAVAILABLE, RETRIEVAL, TOPOLOGY, install_exports
from .spacy_enriched import CORPUS_SHA, VERSION, ro
from .verified import ResourceError, ResultFiles

DOMAINS = {"all": "Tous les domaines", "novel": "Littéraire", "medical": "Médical"}
ORDERS = {
    "original": ("Ordre du corpus", "id"),
    "predicate": ("Prédicat (A–Z)", "predicate COLLATE NOCASE, id"),
    "subject": ("Sujet (A–Z)", "subject_text COLLATE NOCASE, id"),
    "source": ("Document (A–Z)", "source COLLATE NOCASE, id"),
}
PAGE_SIZE = 25


class EnrichedGraph:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.files = ResultFiles(self.folder, VERSION, 'graph.sqlite', unpublished=('retrieval_private.json',))

    @staticmethod
    def _validate(_manifest, summary):
        if summary["version"] != VERSION or summary["corpus_sha256"] != CORPUS_SHA:
            raise ResourceError('Corpus ou version de G5 incompatible.')

    def verified(self):
        return self.files.verified(self._validate)

    def summary(self, summary=None):
        if summary is None:
            summary = self.verified().summary
        return {
            "version": summary["version"],
            "protocol": summary["protocol"],
            "new_relations": {domain: summary["new_relations"][domain] for domain in ("novel", "medical")},
            "historical_relations": {domain: summary["historical_relations"][domain] for domain in ("novel", "medical")},
            "rule_counts": summary["rule_counts"],
            "topology": [{key: row[key] for key in TOPOLOGY} for row in summary["topology"]],
            "retrieval": [{key: row[key] for key in RETRIEVAL} for row in summary["retrieval"]],
        }

    def rule_counts(self, domain, summary):
        if domain == 'all':
            return sorted(summary['rule_counts'].items())
        with closing(ro(self.folder / 'graph.sqlite')) as database:
            rows = database.execute(
                'SELECT rule, count(*) FROM relations WHERE domain = ? GROUP BY rule ORDER BY rule', (domain,)
            )
            return [(rule, count) for rule, count in rows]

    def relations(self, domain, query, order, page):
        where = """WHERE (? = 'all' OR domain = ?)
          AND instr(lower(subject_text || ' ' || predicate || ' ' || object_text || ' ' || chunk_id), lower(?)) > 0"""
        sort = ORDERS[order][1]
        with closing(ro(self.folder / "graph.sqlite")) as database:
            filtered = (domain, domain, query)
            count = database.execute(f"SELECT count(*) FROM relations {where}", filtered).fetchone()[0]
            actual_page = min(page, max(1, (count + PAGE_SIZE - 1) // PAGE_SIZE))
            rows = database.execute(f"""
                SELECT subject_text, object_text, predicate, chunk_id, source, domain, rule, evidence, qualifiers
                FROM relations {where}
                ORDER BY {sort} LIMIT ? OFFSET ?
                """, (*filtered, PAGE_SIZE, (actual_page - 1) * PAGE_SIZE)).fetchall()
        return rows, count, actual_page


def table(label, headers, rows):
    heading = "".join(f'<th scope="col">{escape(name)}</th>' for name in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(value))}</td>" for value in row) + "</tr>" for row in rows)
    return (f'<div class="table-wrap" tabindex="0" role="region" aria-label="{escape(label)}">'
            f'<table><thead><tr>{heading}</tr></thead><tbody>{body}</tbody></table></div>')


def options(choices, current):
    return "".join(
        f'<option value="{escape(key)}"{" selected" if key == current else ""}>{escape(label)}</option>'
        for key, label in choices.items()
    )


def relation_details(row):
    title = f'{row["subject_text"]} → {row["predicate"]} → {row["object_text"]}'
    reference = f'{row["source"]} · {row["chunk_id"]} · {row["rule"]}'
    qualifiers = json.loads(row["qualifiers"])
    provenance = urlencode({"passage": row["chunk_id"], "preuves_domaine": row["domain"]})
    notes = " · ".join(
        f'{key} : {", ".join(values)}' if isinstance(values, list) else key
        for key, values in qualifiers.items() if values
    )
    return f'''
<li><details><summary>{escape(title)}</summary>
<p class="small">{escape(reference)}</p><blockquote>{escape(row["evidence"])}</blockquote>
<p class="small">Relation candidate · {escape(notes or "Aucun qualificatif détecté")}</p>
<a href="/graph-lab?{escape(provenance)}#explore">Voir le passage et ses mentions</a></details></li>'''


def relation_browser(graph, domain, query, sort, page):
    rows, count, page = graph.relations(domain, query, sort, page)
    pages = max(1, (count + PAGE_SIZE - 1) // PAGE_SIZE)

    def link(target_page, label):
        params = urlencode({"domain": domain, "q": query, "sort": sort, "page": target_page})
        return f'<a class="secondary-button" href="/graph-lab-spacy?{escape(params)}#relations">{label}</a>'

    page_links = []
    if page > 1:
        page_links.append(link(page - 1, "Précédent"))
    if page < pages:
        page_links.append(link(page + 1, "Suivant"))
    found = f"{count:,}".replace(",", "\u202f")
    if count:
        status = f"{found} relations candidates · page {page} sur {pages}"
    else:
        status = "Aucune relation ne correspond à ces filtres."
    domain_options = options(DOMAINS, domain)
    sort_options = options({key: value[0] for key, value in ORDERS.items()}, sort)
    return f'''
<section class="panel" id="relations">
<h2>Relations candidates et preuves</h2>
<form class="stu-toolbar" method="get" action="/graph-lab-spacy#relations">
<label>Domaine<select name="domain">{domain_options}</select></label>
<label>Entité, prédicat ou identifiant<input type="search" name="q" value="{escape(query)}" maxlength="100"></label>
<label>Trier par<select name="sort">{sort_options}</select></label>
<button class="secondary-button" type="submit">Rechercher</button>
<a href="/graph-lab-spacy#relations">Réinitialiser</a>
</form>
<p role="status">{status}</p>
<ul class="stu-relations" role="list">{''.join(relation_details(row) for row in rows)}</ul>
<nav class="stu-toolbar" aria-label="Pages des relations">{''.join(page_links)}</nav>
</section>'''


def results(graph, summary, domain):
    localized = [(DOMAINS[d], summary["new_relations"][d])
                 for d in ("novel", "medical") if domain == "all" or d == domain]
    counts = table("Construction par domaine", ["Domaine", "Relations candidates G5"], localized)
    methods = table("Occurrences par règle", ["Règle", "Occurrences"], graph.rule_counts(domain, summary))
    top = table("Topologie G5", ["Domaine", "Graphe", "Nœuds", "Arêtes simples", "Degré moyen", "Composantes"], [
        (DOMAINS[row["domain"]], row["variant"], row["nodes"], row["simple_edges"],
         f'{row["mean_degree"]:.3f}', row["components"])
        for row in summary["topology"] if row["variant"] == "G5" and (domain == "all" or row["domain"] == domain)
    ])
    replay = table("Récupération G5", ["Domaine", "Type", "Graphe", "N", "Recouvrement lexical", "Source Hit", "MRR"], [
        (DOMAINS[row["domain"]], row["label"], row["variant"], row["n"],
         f'{row["overlap"]:.2%}', f'{row["source_hit"]:.2%}', f'{row["mrr"]:.3f}')
        for row in summary["retrieval"] if row["variant"] == "G5" and row["domain"] == domain
    ])
    return f'''
<section class="panel"><h2>Construction, topologie et récupération</h2>
<p class="note">Rejeu exploratoire à graines vectorielles, PPR α = 0,85 et top 10 sur les 80 questions historiques. Le top 10 fixe le nombre de passages. Ce rejeu est sans nouvelle génération ni budget de tokens égalisé.
G5 substitue les relations spaCy enrichies aux relations historiques. Les mentions historiques restent fixes. La comparaison intergraphes et son contrôle de provenance sont disponibles dans Graph Lab.</p>
<p class="small">Périmètre statistique de cette page : {DOMAINS[domain]}. La recherche, le tri et la pagination s’appliquent au catalogue.</p>
{counts}{top}
<h3>Récupération exploratoire</h3>{replay}
<details><summary>Occurrences par règle d’extraction · {DOMAINS[domain]}</summary>{methods}</details></section>'''


def install_enriched(app, data_path, *, lab=None):
    if lab is None:
        from .routes import Lab
        lab = Lab(Path(data_path).parent / 'graph_lab_v1')
    graph = EnrichedGraph(data_path)
    comparison = Comparison(lab, graph)
    install_exports(app, comparison)

    @app.get("/api/graph-lab/g5/summary")
    def g5_summary():
        _, enriched = comparison.verified()
        return graph.summary(enriched.summary)

    @app.get("/graph-lab-spacy", include_in_schema=False)
    def page(domain: str = "all", q: str = Query("", max_length=100),
             sort: Literal["original", "predicate", "subject", "source"] = "original",
             page: int = Query(1, ge=1, le=100_000)):
        if domain not in DOMAINS:
            domain = "all"
        sections = section_links("Comparaison des graphes", LAB_SECTIONS)
        heading = f'''
<div class="page-head"><div><p class="eyebrow">RÉSEAUX COMPLEXES</p><h1>Relations entre les entités</h1>
<p id="subtitle">Consulter les relations candidates du graphe G5, extraites avec spaCy, et les preuves dans le corpus.</p>
</div><a class="secondary-button" href="/graph-lab#compare">Comparer G0–G5</a></div>{sections}'''
        try:
            summary = graph.summary()
            body = relation_browser(graph, domain, q.strip(), sort, page) + results(graph, summary, domain)
        except FileNotFoundError:
            return document("Relations entre les entités", heading + f'<p role="status">{UNAVAILABLE}</p>', "g5")
        except (OSError, TypeError, ValueError, KeyError, AttributeError, sqlite3.Error):
            return document("Relations entre les entités", heading + f'<p role="alert">{UNAVAILABLE}</p>', "g5", status_code=503)
        return document("Relations entre les entités", heading + body, "g5")
