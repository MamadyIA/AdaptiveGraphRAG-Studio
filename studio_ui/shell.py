"""Server-side navigation for the scientific workspace and the standalone live mode."""

from dataclasses import dataclass
from html import escape
from pathlib import Path

from fastapi.responses import FileResponse, HTMLResponse

WEB = Path(__file__).resolve().parent / "web"


@dataclass(frozen=True)
class Destination:
    key: str
    label: str
    href: str
    icon: str


PRIMARY_NAV = (
    Destination("overview", "Vue d’ensemble", "/overview", "▦"),
    Destination("article", "Article de référence", "/overview#article", "▤"),
    Destination("architecture", "Notre architecture D3", "/overview#architecture", "⇄"),
    Destination("networks", "Réseaux complexes", "/overview#reseaux", "⊛"),
    Destination("results", "Résultats expérimentaux", "/overview#resultats", "▥"),
    Destination("demonstration", "Démonstration interactive", "/overview#demonstration", "▷"),
    Destination("conclusion", "Conclusion", "/overview#perspectives", "✓"),
)

ADVANCED_GROUPS = (
    ("Démonstrations et essais", (
        Destination("playground", "Tester une question", "/playground", "▷"),
        Destination("demo-v2", "Démonstration V2", "/v2", "⟡"),
        Destination("demo-d3", "Démonstration D3 autonome", "/d3", "⇢"),
        Destination("live-guide", "RAG en direct", "/studio/live", "◉"),
    )),
    ("Investigation des réseaux", (
        Destination("lab", "Comparaison des graphes", "/graph-lab", "⊛"),
        Destination("explorer", "Explorer le réseau", "/graph-explorer", "⌘"),
        Destination("topology", "Analyse topologique", "/network-analysis", "∿"),
        Destination("g5", "Relations entre les entités", "/graph-lab-spacy", "⇢"),
        Destination("evidence", "Sources documentaires", "/graph-lab#explore", "▤"),
        Destination("audit", "Vérification des relations", "/graph-lab#audit", "✓"),
    )),
    ("Détails scientifiques", (
        Destination("performance", "Résultats comparatifs", "/?vue=performance", "▥"),
        Destination("routing", "Choix des stratégies et rôle des composants", "/?vue=routing", "⇄"),
        Destination("statistics", "Analyse statistique", "/?vue=statistics", "±"),
        Destination("classification", "Classification des questions", "/?vue=classification", "⊞"),
        Destination("semantic", "Analyse des réponses", "/?vue=semantic", "≋"),
        Destination("report", "Rapport scientifique", "/scientific-report", "▤"),
        Destination("method", "Méthodologie détaillée", "/?vue=method", "≡"),
        Destination("repro", "Protocoles et exports", "/graph-lab#protocol-section", "⇩"),
    )),
    ("Système", (
        Destination("diagnostic", "État du système", "/studio/diagnostic", "◎"),
        Destination("docs", "Documentation API", "/docs", "{}"),
    )),
)

LIVE_GROUPS = (
    ("Inférence locale", (
        Destination("live", "RAG en direct", "/", "◉"),
        Destination("docs", "Documentation API", "/docs", "{}"),
    )),
)

LAB_SECTIONS = (
    ("Comparaison G0–G5", "/graph-lab#compare"),
    ("Relations entre les entités", "/graph-lab-spacy#relations"),
    ("Sources documentaires", "/graph-lab#explore"),
    ("Vérification des relations", "/graph-lab#audit"),
    ("Pilote", "/graph-lab#pilot"),
    ("Protocole", "/graph-lab#protocol-section"),
)


def section_links(label, sections):
    links = "".join(f'<a href="{escape(href)}">{escape(name)}</a>' for name, href in sections)
    return f'<nav class="stu-section-links" aria-label="{escape(label)}">{links}</nav>'


def shell(active, *, live=False):
    def items(destinations):
        links = []
        for item in destinations:
            selected = ' aria-current="page"' if item.key == active else ""
            links.append(
                f'<li><a href="{escape(item.href)}" data-destination="{item.key}"{selected}>'
                f'<span class="stu-nav-icon" aria-hidden="true">{escape(item.icon)}</span>'
                f'<span class="stu-nav-label">{escape(item.label)}</span></a></li>'
            )
        return "".join(links)

    groups = LIVE_GROUPS if live else ADVANCED_GROUPS
    grouped = "".join(f'<div class="stu-nav-group"><p id="stu-group-{index}">{group}</p>'
                      f'<ul aria-labelledby="stu-group-{index}" role="list">{items(destinations)}</ul></div>'
                      for index, (group, destinations) in enumerate(groups))
    navigation = grouped if live else (
        f'<ul class="stu-nav-primary" aria-label="Parcours scientifique" role="list">{items(PRIMARY_NAV)}</ul>'
        f'<details class="stu-advanced"><summary>Outils avancés</summary>{grouped}</details>'
    )
    current_group, current_label = next(
        ((group, item.label) for group, destinations in (groups if live else (("", PRIMARY_NAV), *groups))
         for item in destinations if item.key == active),
        ("", ""),
    )

    footer = ("Arrêtez le mode 2 dans le lanceur, puis choisissez le mode 1 pour l’espace scientifique."
              if live else "Poste local · Espace scientifique")
    group_crumb = (f'<span>{current_group}</span><span aria-hidden="true">/</span>'
                   if current_group and current_group != current_label else "")
    return f'''
<a class="stu-skip" href="#main">Aller au contenu</a>
<div class="stu-shell">
<aside class="stu-sidebar" id="stu-sidebar" aria-label="Barre latérale">
  <a class="stu-brand" href="{"/" if live else "/overview"}"><span class="stu-mark" aria-hidden="true">A<span>G</span></span>
    <span><strong>AdaptiveGraphRAG</strong><small>Studio de recherche</small></span></a>
  <nav class="stu-nav" aria-label="Navigation scientifique">{navigation}</nav>
  <div class="stu-sidebar-footer">{footer}</div>
</aside>
<div class="stu-workspace">
<header class="stu-topbar">
  <button type="button" id="stu-nav-toggle" class="stu-control" aria-controls="stu-sidebar" aria-expanded="true" hidden>
    <span aria-hidden="true">☰</span><span class="stu-hide-small"> Navigation</span><span class="stu-sr-only stu-only-small">Navigation</span>
  </button>
  <nav class="stu-breadcrumb" aria-label="Fil d’Ariane">
    <a href="{"/" if live else "/overview"}">Studio</a><span aria-hidden="true">/</span>{group_crumb}<span id="stu-location" aria-current="page">{current_label}</span>
  </nav>
  <div class="stu-utilities">
    <label class="stu-sr-only" for="stu-theme">Thème</label>
    <select id="stu-theme" class="stu-control" hidden>
      <option value="system">Système</option><option value="light">Clair</option><option value="dark">Sombre</option>
    </select>
    <button type="button" id="stu-present" class="stu-control" aria-pressed="false" hidden>Présentation</button>
  </div>
</header>'''


ASSETS = '''<link rel="stylesheet" href="/studio/tokens.css" media="screen">
<link rel="stylesheet" href="/studio/shell.css">
<script src="/studio/shell.js" defer></script>'''


def page_response(template, active, *, live=False, status_code=200):
    """Render trusted local templates. Escape user data before passing markup."""
    markup = template.read_text(encoding="utf-8") if isinstance(template, Path) else template
    markup = markup.replace("<!-- studio:assets -->", ASSETS)
    markup = markup.replace("<!-- studio:shell -->", shell(active, live=live))
    markup = markup.replace("<!-- studio:end -->", "</div></div>")
    return HTMLResponse(markup, status_code=status_code)


def document(title, body, active, *, live=False, status_code=200):
    return page_response(f'''<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} | AdaptiveGraphRAG Studio</title>
<link rel="stylesheet" href="/dashboard.css">
<!-- studio:assets --></head>
<body><!-- studio:shell -->
<main id="main" tabindex="-1">{body}</main>
<!-- studio:end --></body></html>''', active, live=live, status_code=status_code)


def install_assets(app):
    @app.get("/studio/tokens.css", include_in_schema=False)
    def tokens():
        return FileResponse(WEB / "tokens.css", media_type="text/css")

    @app.get("/studio/shell.css", include_in_schema=False)
    def stylesheet():
        return FileResponse(WEB / "shell.css", media_type="text/css")

    @app.get("/studio/data.js", include_in_schema=False)
    def data_client():
        return FileResponse(WEB / "data.js", media_type="application/javascript")

    @app.get("/studio/shell.js", include_in_schema=False)
    def script():
        return FileResponse(WEB / "shell.js", media_type="application/javascript")

    @app.get("/studio/d3-flow.js", include_in_schema=False)
    def d3_flow():
        return FileResponse(WEB / "d3-flow.js", media_type="application/javascript")
