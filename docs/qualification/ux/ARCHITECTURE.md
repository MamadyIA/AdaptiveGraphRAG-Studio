# Architecture frontend

## Points d’entrée

| Module | Route | Périmètre |
|---|---|---|
| Accueil et campagne | `/`, `/?vue=performance`, `/?vue=routing`, `/?vue=statistics`, `/?vue=classification` | Rejeu historique, métriques, ablations et intervalles de confiance |
| Analyse des réponses et méthode | `/?vue=semantic`, `/?vue=method` | Évaluation exploratoire des réponses et protocole figé |
| Playground | `/playground` | Comparaison de réponses pour une des 64 questions de démonstration |
| Explorateur | `/graph-explorer` | Sous-graphe du contexte et provenance, de 15 à 100 entités selon le filtre |
| Topologie | `/network-analysis` | Mesures par couche et domaine, figures de référence, CSV et JSON |
| Graph Lab | `/graph-lab` | Comparaison G0–G5, passages, audit, pilote et protocole |
| Relations G5 | `/graph-lab-spacy` | Recherche, tri, pagination, qualificatifs et liens vers les passages |
| Rapport | `/scientific-report` | Rapport interactif, sommaire et impression A4 |
| Système | `/studio/diagnostic`, `/docs`, `/redoc`, `/openapi.json` | État des fichiers, provenance et référence locale des API |
| Mode direct | `/studio/live` sur 8000, puis `/` sur 8003 via le lanceur | Instructions de changement de mode et formulaire CPU |

## Composants et responsabilités

- [shell.py](../../../studio_ui/shell.py) définit les destinations scientifiques, les onglets de Graph Lab et le rendu du shell. Les réponses HTML contiennent des liens natifs, un fil d’Ariane, un lien d’évitement et un `main`. Les modèles insèrent le shell avant le contenu et réutilisent leurs scripts et feuilles métier.
- [tokens.css](../../../studio_ui/web/tokens.css) contient la palette, les dimensions, la typographie et les couleurs de séries. [shell.css](../../../studio_ui/web/shell.css) rend le layout et les états visuels. [shell.js](../../../studio_ui/web/shell.js) règle le thème, la navigation et la présentation. Les préférences de thème et de barre latérale restent sur l’origine locale où elles ont été enregistrées. Échap referme le menu tablette ou quitte la présentation.
- [data.js](../../../studio_ui/web/data.js) fournit les requêtes JSON et le formatage numérique de l’accueil et de Graph Lab. Chaque module possède son état et son rendu. Le tableau de bord et Graph Lab synchronisent leurs filtres de comparaison avec l’URL. L’explorateur conserve le couplage actionnel Playground ↔ contexte via `uid` et `system`. Les URL G5 transportent domaine, recherche, tri et page.
- [system.py](../../../studio_ui/system.py) calcule l’inventaire à partir du graphe de rejeu et de la présence des fichiers. L’état « Vérifiée » concerne l’archive de rejeu chargée, le nombre de graphes concerne les fichiers présents. L’intégrité de G0–G5 est contrôlée à l’accès aux résultats. La documentation API expose le schéma OpenAPI depuis le service local.
- [enriched_web.py](../../../graph_lab_app/enriched_web.py) vérifie le manifeste G5, publie uniquement les agrégats sélectionnés et interroge SQLite en lecture seule. La pagination contient au plus 25 relations. Les paramètres de recherche sont liés, le tri passe par une liste fixe et le texte affiché est échappé. Les mesures de récupération G5 sont affichées avec G0–G4 lorsque le contrôle G1 concorde sur les agrégats communs. La robustesse et les métriques appariées de G5 restent absentes.
- Les SVG et tableaux historiques sont conservés. La distribution de degré utilise le CSV vérifié, avec les axes en log, une légende de périmètre et la figure d’origine comme référence. L’exploration progressive suit les voisins du sous-graphe de contexte. Les modules et algorithmes d’extraction, de récupération et de propagation restent indépendants de l’interface.
- À l’impression, les commandes, la navigation et le sommaire sont masqués par CSS. Le rapport conserve son propre format, ses règles A4 et ses filtres d’impression. Les figures techniques et l’article gardent une surface claire pour préserver les annotations.

## Mise en service et retour à l’état de départ

1. À la racine du dépôt, exécuter `Lancer_Studio.cmd`. Choisir **1** pour l’espace scientifique. Pour changer de mode, arrêter la session active en appuyant sur Entrée dans le terminal, puis choisir **2** pour le RAG en direct. Les modes privés suivent la même procédure dans le lanceur.
2. Le shell est inclus dans le code local. L’environnement Python déjà utilisé par le lanceur suffit. Les bases et le bundle utilisés par la plateforme se trouvent toujours dans `data/`. L’écran Diagnostic indique les fichiers requis par Graph Lab.
3. Pour revenir au code exact d’avant la refonte pendant cette session, arrêter Studio et sauvegarder le travail courant. Les copies des fichiers modifiés qui existaient au départ se trouvent sous `.cache/studio-ux-original/`, avec les chemins relatifs d’origine. Restaurer uniquement les fichiers de cette sauvegarde. Les ajouts `studio_ui/`, `graph_lab_app/enriched_web.py`, les scripts de qualification UX et leur documentation peuvent ensuite être archivés. La sauvegarde inclut les variantes locales préexistantes de Graph Lab et du tableau de bord. Laisser les données et les résultats en place.

## Périmètre des comparaisons

La campagne historique D2 Qwen 7B, le rejeu vectoriel du laboratoire G0–G5 et l’inférence en direct Qwen 1.5B ont des conditions différentes. Graph Lab indique les graines, le top 10, PPR et le contrôle G1 à côté des résultats. Les extractions listées dans le catalogue G5 restent des relations candidates avec preuve textuelle. Les annotations du juge IA sont signalées comme telles dans l’audit G0–G4.
