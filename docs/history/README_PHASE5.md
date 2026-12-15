# AdaptiveGraphRAG Studio - Phase 5 (v0.5)

Extension des phases 1 à 4. Knowledge Graph Explorer, local, lecture seule, sans GPU et sans dépendance de production supplémentaire.

## Installation Windows

1. Arrêter le serveur du port 8000 avec Ctrl+C. Garder le port 8001 et sa base SQLite.
2. Dans la racine du projet `AdaptiveGraphRAG_Studio_Phase1`, décompresser `AdaptiveGraphRAG_Studio_Phase5.zip` directement dans le dossier (accepter le remplacement des quatre fichiers d'intégration du dashboard et du Playground).
3. Vérifier `Test-Path .\graph_explorer_app\web\index.html`.
4. Démarrer `.\.venv\Scripts\python.exe run_dashboard.py`.
5. Ouvrir http://127.0.0.1:8000/graph-explorer ou choisir Knowledge Graph Explorer dans le menu. Depuis les cartes de réponse du Playground, « Explorer ce contexte dans le graphe » transmet la question et l'architecture dans l'URL.

Ne pas recréer l'environnement virtuel. Ne pas remplacer le ZIP original de ressources. Le module d'évaluation du port 8001 est inchangé. Conserver le service de recherche privé, lié à 127.0.0.1. Ne pas donner aux participants l'accès au dashboard, aux archives ou au serveur de démonstration.

## Fonctionnalités

- 64 questions autorisées, six architectures, filtres domaine/complexité/recherche.
- Reconstruction du sous-graphe à partir des passages finaux effectivement fournis au LLM et du constructeur NetworkX original. Le nouveau point d'accès `GET /api/graph-explorer/{uid}?system=adaptive_d2&max_entities=25&selection=shared` n'altère pas l'API `/api/graph/{uid}`.
- Nœuds entités et passages ; liens orientés de mention et relations syntaxiques candidates ; zoom, déplacement, recherche, filtres des arêtes et inspecteur. Chaque arête ouvre l'extrait exact, identifié par ses offsets Unicode d'origine et le passage S# correspondant.
- Priorité « mentions partagées » : nombre de passages distincts, degré, identifiant stable (comme l'ancien endpoint). Priorité « relations candidates » : sélectionner ensemble les extrémités des relations quand la limite le permet, puis compléter par les mentions partagées. Limite de 1 à 100 à l'API, préréglages de 15 à 100 dans l'interface.
- Passages communs/exclusifs au contexte Vector pour la même question ; appartenance aux six architectures, calculée par chunk_id et non par S#.
- Méthode, statistiques du graphe complet et paramètres figés de PPR.

## Limites scientifiques

Les sous-graphes ne sont pas des traces du parcours PPR ; les scores PPR, les graines effectives et les signaux de risque individuels ne sont pas archivés. Les paramètres affichés proviennent du protocole figé. La sélection et la disposition des entités sont uniquement des heuristiques d'affichage. Les relations syntaxiques candidates ne sont ni des faits validés, ni des triples vérifiés cliniquement. Les entités sont locales à un document. Les graphes visualisés pour Vector/Rerank ne signifient pas que ces baselines ont fait une recherche par graphe. Les métriques de comparaison concernent les passages retenus, pas tous les candidats de retrieval. Pas d'inférence en direct. Les 16 questions réservées sont refusées par l'API. Les contrôles locaux ne constituent pas une authentification de production.

## Tests

Linux : `STUDIO_RESOURCES=/chemin/AdaptiveGraphRAG_Studio_Resources.zip python -m pytest -q`.
PowerShell (avec requirements-dev installés) : `$env:STUDIO_RESOURCES = "$PWD\data\AdaptiveGraphRAG_Studio_Resources.zip"`, puis `.\.venv\Scripts\python.exe -m pytest -q`.

`tests/test_graph_explorer.py` contrôle les 384 contextes autorisés et compare les arêtes au graphe original (ordre des identifiants d'affichage non significatif). Vérification des extraits, des modes, des bornes, des liens, de l'isolation. Les tests Chromium sont optionnels, avec Playwright et Chromium installés : `python tests/graph_browser_smoke.py` et `python tests/playground_browser_smoke.py` (variable CHROMIUM_PATH si nécessaire). Ils exécutent le vrai HTML/CSS/JS avec les réponses TestClient et simulent uniquement le transport fetch ; pas de connexion réelle Windows. `STUDIO_GRAPH_SCREENSHOT` permet de sauver une capture.
