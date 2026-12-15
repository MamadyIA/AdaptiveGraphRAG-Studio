# AdaptiveGraphRAG Studio — Phase 1

**Version 0.1.0 — socle Python et API locale de rejeu.**

Projet de recherche Master 2 IA : conception et évaluation d'un système RAG adaptatif basé sur la complexité des requêtes et les graphes de connaissances.

Cette livraison conserve les fonctions originales du notebook consolidé et les paramètres expérimentaux D2. Elle fournit un backend fonctionnel sur CPU qui lit les résultats archivés. Elle ne lance aucun téléchargement de modèle, entraînement, extraction spaCy ou génération Qwen. Le frontend React, la collecte d'annotations humaines et le mode direct restent à intégrer.

## 1. Installation sur Windows

Utiliser Python 3.11 ou plus récent (préférer un environnement virtuel). Décompresser le ZIP de code, puis ouvrir ce dossier dans VS Code. Copier l'archive originale `AdaptiveGraphRAG_Studio_Resources.zip` dans le dossier `data/`, **sans la décompresser**. Elle doit être celle dont l'empreinte est donnée dans `docs/audit_report.json`. Les ressources privées ne sont pas incluses dans le ZIP de code.

Dans le terminal PowerShell, à la racine du projet :

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe verify_data.py
.\.venv\Scripts\python.exe run_local.py
```

Ouvrir `http://127.0.0.1:8000/docs` (Swagger UI) pour essayer les routes. Le serveur doit rester démarré pendant les essais. `Ctrl+C` pour l'arrêter. Aucun GPU n'est nécessaire.

Si l'archive est ailleurs, renseigner `STUDIO_RESOURCES` avec son chemin complet avant `run_local.py`, ou passer son chemin à `verify_data.py`.

```powershell
$env:STUDIO_RESOURCES = "C:\chemin\AdaptiveGraphRAG_Studio_Resources.zip"
.\.venv\Scripts\python.exe verify_data.py $env:STUDIO_RESOURCES --full-graph
```

Sur Linux/macOS, remplacer `\.venv\Scripts\python.exe` par `.venv/bin/python`. L'option `--full-graph` reconstruit effectivement le graphe complet et utilise davantage de RAM ; elle est facultative au démarrage normal. Il n'est pas nécessaire d'installer PyTorch pour le rejeu.

## 2. Organisation

- `rag_engine/config.py` : paramètres gelés, révisions et empreintes.
- `rag_engine/frozen_core.py` : fonctions de calcul extraites des cellules originales (44 définitions conservées sans modification), test synthétique d'origine. Certaines fonctions nécessitent encore les objets de modèle et index du futur runtime direct.
- `rag_engine/resources.py` : contrôles d'intégrité, indexation des expériences, reconstruction et sélection des sous-graphes à afficher.
- `backend/app/main.py` : FastAPI, lecture seule et fonctionnement local.
- `verify_data.py` : audit complet des ressources, sans modèle.
- `run_local.py` : lancement sur 127.0.0.1 uniquement.
- `tests/` : tests sur le véritable jeu de données fourni, y compris les chemins de refus.
- `docs/` : provenance, rapports d'audit et de tests.

Le notebook de génération a servi à vérifier le contrat des messages, empreintes et résultats. Le chargement de Qwen n'est pas encore transféré vers un runtime de production. Les fonctions originales de génération/récupération ne constituent pas encore un service d'inférence autonome.

## 3. API de rejeu locale

| Route GET | Contenu |
|---|---|
| `/api/health` | Mode, inventaire et intégrité du bundle |
| `/api/experiments` | Résumés quantitatifs (80 questions), sémantiques exploratoires (16 questions), routage, ablations et validation de la classification |
| `/api/questions` | 64 questions non réservées, filtres `domain` et `label` |
| `/api/replay/{uid}` | Six architectures, réponses sauvegardées, sources, budgets, routes et métriques |
| `/api/graph/{uid}` | Sous-graphe des passages récupérés, `system` et `max_entities` (1–100) |

Exemple : exécuter `/api/questions` dans Swagger, copier un `uid` disponible, puis appeler `/api/replay/{uid}` et `/api/graph/{uid}`. Les 16 questions de l'évaluation qualitative sont exclues de ces deux routes pour préserver l'aveugle. Les résultats agrégés portent toujours sur la campagne complète. Les correspondances privées ne sont pas retournées par l'API.

### Sémantique des visualisations

- Le label affiché dans le rejeu est la catégorie de référence du benchmark, pas une nouvelle prédiction. Les probabilités de classification et les signaux de risque ne figurent pas dans les traces finales utilisées ; ils sont explicitement `null`.
- Les routes, budgets, textes et tokens sont ceux qui ont été archivés. Le rejeu n'est pas une nouvelle génération et ne constitue pas un benchmark de latence.
- Le sous-graphe est reconstruit à partir des mentions et relations syntaxiques candidates originales des passages sélectionnés. Le nombre d'entités affichées est limité pour la lisibilité, en privilégiant les mentions partagées et le degré ; ce choix d'affichage n'est pas une nouvelle mesure de Personalized PageRank.
- Les relations syntaxiques candidates ne sont pas des faits validés. Le recouvrement lexical des preuves n'est pas l'Evidence Recall officiel du benchmark.
- Les scores qualitatifs existants proviennent d'une annotation assistée par IA. Il ne s'agit pas encore d'une validation humaine indépendante ni clinique. Les scores non applicables restent distincts des scores nuls.

## 4. Tests et reproductibilité

Exécuter depuis la racine du projet avec le ZIP original dans `data/` :

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q tests
.\.venv\Scripts\python.exe verify_data.py --full-graph
```

Le test synthétique historique est optionnel et utilise des modèles factices (pas BGE ou Qwen). Il nécessite les bibliothèques CPU PyTorch, spaCy et scikit-learn. Installer seulement si nécessaire, idéalement dans un environnement séparé :

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-smoke.txt
.\.venv\Scripts\python.exe smoke_original.py
```

Les rapports joints ont été produits avec les vraies archives, dans l'environnement de construction Linux. La reconstruction a retrouvé 108 399 nœuds, 282 293 arêtes et 21 composantes connexes faibles. Les tests ne vérifient pas une inférence réelle des modèles ni l'exécution Windows ; ils contrôlent le rejeu, l'intégrité, le graphe et le contrat de l'API. Les fichiers FAISS, Parquet et Joblib ont été vérifiés par l'intégrité des archives mais pas désérialisés ni exécutés dans cette version. Voir `docs/test_environment.json`.

## 5. Sécurité et limites de la livraison

**Prototype local réservé au propriétaire du projet. Ne pas exposer ce serveur sur Internet ou sur le réseau local.** L'absence de routes privées et le contrôle d'hôte ne remplacent pas une authentification. Le bundle contient des textes de corpus, les réponses de référence, les correspondances d'évaluation et les notes IA. Il ne doit jamais être publié dans un dépôt Git public ou être servi comme ressource statique. Vérifier les droits de redistribution des corpus, en particulier des guides médicaux, avant tout partage avec des évaluateurs.

Aucune donnée humaine n'est collectée dans cette version. Avant le déploiement : espace évaluateur séparé, authentification, attribution aléatoire et persistante des dossiers, PostgreSQL et migrations, validation des notes, export, consentement et protection des résultats privés. React + TypeScript, Recharts et Cytoscape.js seront branchés sur les routes de lecture. Aucun changement des hyperparamètres expérimentaux n'est nécessaire.
