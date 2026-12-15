"""Local diagnostics and API reference for the scientific services."""

from html import escape
from pathlib import Path

from fastapi import Request

from .shell import document

ROOT = Path(__file__).resolve().parents[1]
RESOURCES = (
    ("Graph Lab · G0–G4", "graph_lab_v1", ("manifest.json", "summary.json", "lab.sqlite"), "/graph-lab", 5),
    ("Graph Lab · G5", "graph_lab_spacy_v1", ("manifest.json", "summary.json", "graph.sqlite"), "/graph-lab-spacy", 1),
)


def graph_resources():
    return [
        {"label": label, "present": all((ROOT / "data" / folder / name).is_file() for name in files), "href": href, "variants": variants}
        for label, folder, files, href, variants in RESOURCES
    ]


def catalog_summary(store):
    return {
        "documents": len({(row["domain"], row["source"]) for row in store.records.values()}),
        "domains": len(store.graph_stats["domain_chunks"]),
        "graphs_present": sum(resource["variants"] for resource in graph_resources() if resource["present"]),
        "graphs_expected": 6,
    }


def install_api_reference(app, *, live=False):
    def reference():
        rows = []
        for path, operations in sorted(app.openapi()["paths"].items()):
            for method, operation in operations.items():
                label = escape(operation["summary"])
                rows.append(f'<tr><th scope="row"><code>{escape(path)}</code></th>'
                            f'<td>{method.upper()}</td><td>{label}</td></tr>')
        body = f'''
<div class="page-head"><h1>Documentation API</h1></div>
<p>Le schéma OpenAPI local décrit les paramètres, les réponses et leurs formats.</p>
<p><a class="secondary-button" href="/openapi.json">Schéma OpenAPI (JSON)</a></p>
<div class="panel"><div class="table-wrap" tabindex="0" role="region" aria-label="Routes API">
<table><thead><tr><th scope="col">Route</th><th scope="col">Méthode</th><th scope="col">Opération</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table></div></div>'''
        return document("Documentation API", body, "docs", live=live)

    app.add_api_route("/docs", reference, methods=["GET"], include_in_schema=False)
    app.add_api_route("/redoc", reference, methods=["GET"], include_in_schema=False)


def install_system(app):
    install_api_reference(app)

    @app.get("/api/studio/catalog")
    def catalog(request: Request):
        return catalog_summary(request.app.state.store)

    @app.get("/studio/diagnostic", include_in_schema=False)
    def diagnostic(request: Request):
        audit = request.app.state.store.audit()
        rows = ['<tr><th scope="row">Archive de rejeu</th><td>Vérifiée au démarrage</td>'
                '<td><a href="/?vue=method">Empreintes et protocole</a></td></tr>']
        for resource in graph_resources():
            status = "Fichiers présents" if resource["present"] else "Fichiers manquants"
            rows.append(f'<tr><th scope="row">{resource["label"]}</th><td>{status}</td>'
                        f'<td><a href="{resource["href"]}">Vérifier dans {resource["label"]}</a></td></tr>')
        rows.append('<tr><th scope="row">RAG en direct</th><td>Mode séparé</td>'
                    '<td><a href="/studio/live">Changer de mode</a></td></tr>')
        body = f'''
<div class="page-head"><div><h1>État du système</h1>
<p id="subtitle">État de la session scientifique locale et des données disponibles.</p></div></div>
<section class="panel"><h2>Ressources</h2>
<div class="table-wrap" tabindex="0" role="region" aria-label="État des ressources">
<table><thead><tr><th scope="col">Ressource</th><th scope="col">État</th><th scope="col">Accès</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table></div>
<p class="description">Graph Lab vérifie les empreintes à l’ouverture des résultats.</p></section>
<section class="panel"><h2>Session de rejeu</h2>
<dl class="definition"><dt>Archives vérifiées</dt><dd>{audit["archives_verified"]}</dd>
<dt>Fichiers sémantiques vérifiés</dt><dd>{audit["semantic_files_verified"]}</dd>
<dt>Empreinte SHA-256 du bundle</dt><dd><code>{audit["bundle_sha256"]}</code></dd></dl>
<p><a href="/api/health">État du service (JSON)</a> · <a href="/docs">Documentation API</a></p></section>'''
        return document("État du système", body, "diagnostic")

    @app.get("/studio/live", include_in_schema=False)
    def live_guide():
        return document("RAG en direct", '''
<div class="page-head"><div><h1>RAG en direct</h1>
<p id="subtitle">Interroger le corpus avec Adaptive D2 et les modèles CPU du poste local.</p></div></div>
<section class="panel"><h2>Ouvrir le mode direct</h2>
<ol><li>Revenez au terminal de <code>Lancer_Studio.cmd</code>.</li>
<li>Appuyez sur Entrée pour fermer l’espace scientifique.</li>
<li>Choisissez <strong>2 · RAG en direct (CPU)</strong>. Le lanceur ouvre le navigateur sur le port 8003.</li></ol>
<p class="note">Le modèle Qwen 1.5B du mode direct sert à la démonstration. La campagne archivée utilise Qwen 7B et reste consultable dans le Playground.</p>
<a class="secondary-button" href="/playground">Consulter le rejeu expérimental</a>
</section>''', "live-guide")
