# Résultats des tests

| Vérification | Résultat |
| --- | --- |
| Suite Studio `tests/` avec l’archive originale | 337 réussites, un avertissement de dépréciation Starlette |
| Tests ciblés Vue d’ensemble, D3, V2 et mode direct | 23 réussites, le même avertissement Starlette |
| Analyse syntaxique JavaScript Node | Vue d’ensemble, D3 et diagramme partagés valides |
| Parcours Chromium local | État détaillé dans [BROWSER_CHECKS.json](BROWSER_CHECKS.json) |

Les tests ciblés couvrent les compteurs, les routes existantes, les observations appariées, les quatre rejeux, l’absence de cas réservés dans l’API de rejeu et les voisinages des six variantes. Les contrôles du navigateur inspectent les dimensions 1366 × 768 et 1920 × 1080, l’activation du plein écran, les commandes du parcours, les filtres et les liens vers les traces. Les captures se trouvent dans `captures/`.

Depuis la racine, avec l’archive originale installée, on peut reproduire les vérifications avec les commandes suivantes.

```powershell
$env:STUDIO_RESOURCES = (Resolve-Path 'data/AdaptiveGraphRAG_Studio_Resources.zip').Path
.\.venv\Scripts\python.exe -B -X utf8 -m pytest -q --tb=short -p no:cacheprovider --basetemp .runtime/overview-pytest-relecture tests
node --check dashboard_app/web/overview.js
node --check demo_d3/web/d3.js
node --check studio_ui/web/d3-flow.js
```

Avec le mode 1 en cours, `node tests/overview_browser.cjs --live` contrôle le navigateur local et effectue une seule récupération de vérification, génération désactivée. Le script utilise Node et le Chromium du poste pour enregistrer les PNG dans le dossier de qualification. Il accepte `STUDIO_CHROME` pour le chemin du navigateur et `STUDIO_OVERVIEW_URL` pour l’adresse de test.

L’exécution intégrale de pytest et le lancement de Chromium ont utilisé l’autorisation hors bac à sable du poste Windows. Le Studio et les parcours archivés utilisent leurs fichiers locaux.
