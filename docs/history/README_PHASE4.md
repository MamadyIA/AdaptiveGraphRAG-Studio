# AdaptiveGraphRAG Studio - Phase 4 (v0.4)

Extension du projet Phase1 + Phase2 + Phase3. Rejeu des 64 questions autorisées, sans LLM ni GPU. Ne pas redistribuer le bundle de recherche et ne pas exposer le port 8000 aux évaluateurs.

## Installation Windows

1. Arrêter le serveur du port 8000 (`Ctrl+C`). Conserver le port 8001 et sa base d'annotations.
2. Dans la racine `AdaptiveGraphRAG_Studio_Phase1`, extraire ce ZIP directement dans ce dossier (accepter le remplacement de `dashboard_app/server.py` et `dashboard_app/web/index.html`).
3. Vérifier `Test-Path .\playground_app\web\index.html`.
4. Démarrer `.\.venv\Scripts\python.exe run_dashboard.py`.
5. Ouvrir http://127.0.0.1:8000/ puis choisir RAG Playground, ou http://127.0.0.1:8000/playground.

Aucune nouvelle dépendance de production. Aucun changement de base SQLite ni de données expérimentales. Le ZIP contient seulement l'extension; conserver les phases précédentes.

## Fonctionnalités

- Filtrer par domaine et catégorie, rechercher dans les questions, passer à la question précédente/suivante.
- Consulter la question et, sur demande, la référence et les éléments attendus du benchmark.
- Visualiser les étapes D2 : catégorie de référence, signaux non archivés, route et budget enregistrés, génération archivée.
- Comparer les six systèmes sur la question sélectionnée (tokens, ROUGE-L, overlap lexical, source hit, présence de citations).
- Comparer deux réponses et leurs contextes effectivement fournis au LLM. Les citations [S#] reconnues ouvrent le passage local; elles ne prouvent pas sa pertinence. Les identifiants de passage servent à calculer les passages communs et exclusifs.
- La nouvelle API `GET /api/playground/{uid}` respecte la même liste autorisée que `/api/replay/{uid}`. Les 16 questions réservées sont refusées (404), y compris via les endpoints de graphe existants.

## Limites

Pas de génération en direct, pas de nouvelles questions libres. Les probabilités du classificateur et les signaux de risque ne sont pas archivés pour les questions du test final; aucun chiffre n'est inventé. Le label affiché est la référence du benchmark, pas la prédiction. Les routes et budgets proviennent de l'expérience, pas d'une reconstruction. Les scores sémantiques individuels ne sont pas présentés: les questions annotées sont réservées. Aucun temps de génération comparatif, compte tenu de la réutilisation des prompts.

## Tests

Linux: `STUDIO_RESOURCES=/chemin/AdaptiveGraphRAG_Studio_Resources.zip python -m pytest -q`.
PowerShell (avec pytest de requirements-dev): `$env:STUDIO_RESOURCES = "$PWD\data\AdaptiveGraphRAG_Studio_Resources.zip"`, puis `.\.venv\Scripts\python.exe -m pytest -q`.

Test optionnel Chromium hors ligne: `python tests/playground_browser_smoke.py` avec Playwright et Chromium installés; renseigner `CHROMIUM_PATH` si nécessaire. Le script utilise les réponses TestClient réelles et simule uniquement le transport fetch. Il ne valide pas la connexion réelle du navigateur au serveur Windows. Les tests API utilisent le vrai ResourceStore.
