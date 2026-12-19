# Dépendances et licences frontend

| Dépendance | Version et licence | Usage et distribution |
|---|---|---|
| HTML, CSS, JavaScript, SVG et polices système | Capacités du navigateur | Exécution locale. Aucun fichier de police, framework, icône ou ressource tierce ajouté |
| FastAPI | 0.128.2 · MIT | Serveur déjà épinglé. Les ressources HTML, CSS et JavaScript sont servies par le service scientifique ou direct |
| Playwright et Playwright Core | 1.60.0 · Apache-2.0 | Qualification seule. Épinglés dans [le fichier de verrouillage](../../../tests/studio-ux-qa/package-lock.json) |
| axe-core | 4.11.1 · MPL-2.0 | Qualification seule. Le script est injecté depuis le paquet local pendant les tests |
| fsevents | 2.3.2 · MIT | Dépendance facultative de Playwright sur macOS |
| Chromium | 151.0.7922.34 · BSD-3-Clause et licences des composants Chromium | Navigateur QA, déjà installé sur le poste qualifié |

Les autres bibliothèques Python existantes suivent `requirements.txt` et `requirements-live.txt`. Le frontend n’ajoute aucune dépendance d’exécution. Swagger/ReDoc sont remplacés dans les deux services scientifiques par un index HTML local et le schéma OpenAPI préexistant. L’index conserve l’inventaire des routes et le schéma conserve les détails des paramètres. La console interactive Swagger et la page ReDoc distante sont retirées de cette interface.

## Bibliothèques évaluées

- Tabler offre un layout et des composants de tableau de bord Bootstrap. Ici, le shell utilise des contrôles natifs et le CSS existant pour éviter une seconde base de styles et les surcharges risquées dans le rapport. Les icônes sont des repères textuels sans paquet. [Tabler](https://tabler.io/) · [Tabler UI](https://docs.tabler.io/ui/) · [Tabler Icons](https://tabler.io/icons)
- ECharts et Cytoscape.js offrent des moteurs spécialisés. Les visualisations actuelles ont des jeux de données bornés, des figures de référence vérifiées et des interactions déjà intégrées au rapport. Les SVG et tableaux restent adaptés à ce périmètre. [Apache ECharts](https://echarts.apache.org/) · [Cytoscape.js](https://js.cytoscape.org/)
- Tabulator offre une grille complète. G5 utilise une requête SQLite en lecture seule et pagine côté serveur, avec des éléments HTML natifs pour les preuves. [Tabulator](https://tabulator.info/)
- Carbon et Storybook apportent respectivement des conventions d’interface et un atelier de composants. Le catalogue est maintenu dans le dépôt et mis en correspondance avec les pages fonctionnelles. [IBM Carbon Design System](https://carbondesignsystem.com/) · [Storybook](https://storybook.js.org/)

## Environnement Python déjà installé

Versions constatées dans l’environnement scientifique utilisé pour cette qualification. Les licences proviennent des métadonnées des distributions installées.

| Paquet | Version | Licence principale |
|---|---|---|
| FastAPI | 0.128.2 | MIT |
| Uvicorn | 0.55.0 | BSD-3-Clause |
| NumPy | 2.5.5 | BSD-3-Clause, 0BSD, MIT, Zlib et CC0 pour les composants distribués |
| pandas | 2.3.3 | BSD-3-Clause |
| SciPy | 1.18.1 | BSD-3-Clause et licences de composants |
| NetworkX | 3.7 | BSD-3-Clause |
| pytest / HTTPX | 9.2.0 / 0.29.0 | MIT / BSD-3-Clause · tests |

Le mode direct utilise son environnement et ses modèles préexistants. Leurs dépendances sont référencées dans [requirements-live.txt](../../../requirements-live.txt) et la [documentation du mode direct](../../history/README_PHASE7.md).
