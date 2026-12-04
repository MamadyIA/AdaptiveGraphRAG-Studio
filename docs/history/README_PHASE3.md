# AdaptiveGraphRAG Studio — Phase 3

Extension du projet local Phase 1 + Phase 2. Ne remplace aucun fichier des deux phases précédentes. Ne contient ni corpus, ni archive de recherche, ni base d'annotations. Le bundle original doit rester dans `data/AdaptiveGraphRAG_Studio_Resources.zip`.

## Installation Windows

Dans le terminal PowerShell, depuis `AdaptiveGraphRAG_Studio_Phase1` (celui qui contient `run_local.py` et `.venv`), arrêtez uniquement le serveur scientifique (port 8000) avec Ctrl+C dans son terminal. Le service d'annotation (8001) peut continuer à tourner.

```powershell
$zip = "$HOME\Downloads\AdaptiveGraphRAG_Studio_Phase3.zip"
Expand-Archive -LiteralPath $zip -DestinationPath $PWD.Path -Force
Test-Path .\run_dashboard.py
Test-Path .\dashboard_app\web\index.html
.\.venv\Scripts\python.exe run_dashboard.py
```

Adaptez le chemin du ZIP s'il est ailleurs. Les deux `Test-Path` doivent retourner `True`. Aucune nouvelle dépendance ni npm n'est nécessaire : Python, FastAPI, NumPy et le moteur vérifié de Phase 1 suffisent. Ouvrir http://127.0.0.1:8000/ ; Swagger reste sur http://127.0.0.1:8000/docs. Pour revenir au backend seul, arrêter le dashboard et relancer `run_local.py`.

## Pages et données

- Vue d'ensemble : économie de tokens, ROUGE-L, métriques du classificateur, diagramme de l'architecture D2 et inventaire des nœuds/arêtes. Le diagramme est explicatif, pas la trace d'une requête.
- Performances : comparaisons des six systèmes, métrique au choix, graphique coût/ROUGE-L, tableaux et filtres domaine/complexité. Les 480 observations archivées sont agrégées à partir des lignes de génération vérifiées. Toutes les métriques de proportion sont exprimées en pourcentage dans l'API `scope`.
- Routage et ablation : distribution des routes D2 dans le périmètre, budgets figés, quatre configurations d'ablation ; résultats du pilote de 20 questions dans un tableau distinct, non filtré par le test final.
- Analyse statistique : différences D2 moins chaque référence sur les questions appariées ; intervalles percentile à 95 % via 20 000 réplications bootstrap stratifiées par domaine et catégorie, seed 20261128. Les comparaisons relatives de tokens utilisent le rapport des moyennes. Pas de p-values, d'ajustement de multiplicité, de bootstrap par document ni de démonstration de non-infériorité. Les IC sont recalculés et non copiés de fichiers externes.
- Classification : accuracy, macro-F1, baseline majoritaire et taille de l'échantillon de validation archivé. Pas de scores de test final inventés, ni de matrice de confusion non archivée.
- Analyse sémantique : les agrégats existants sur 16 questions et 96 observations (66 dossiers distincts) ; choix global, par domaine OU par complexité ; notes non applicables exclues et effectifs indiqués. Le tableau apparié est global et reste identifié comme tel. Les annotations sont assistées par IA, pas humaines ni cliniquement validées. La collecte humaine réelle n'est pas encore agrégée.
- Méthodologie : provenance, empreintes, paramètres et limites scientifiques.

Les exports CSV concernent les tableaux agrégés actifs. Les colonnes conservent leurs noms de données et unités (classification en proportions, évaluation qualitative et API quantitative en pourcentages). Aucun identifiant de dossier, texte source, réponse ni mapping privé n'est exporté par les nouvelles routes.

## API

`GET /api/dashboard/overview` : audit, paramètres D2, classification, pilote, agrégats sémantiques.

`GET /api/dashboard/scope?domain=medical&label=fact_retrieval` : métriques, distribution des routes, comparaisons appariées, IC. Les deux paramètres sont facultatifs. Les résultats sont mis en cache uniquement en mémoire du processus. Les anciennes routes restent disponibles.

## Protection de l'expérience

Le port 8000 reste réservé au chercheur et lié à 127.0.0.1. Pas d'authentification administrateur ni de déploiement public pour cette version. Le service d'évaluation distinct ne contient pas les routes du dashboard. Les 16 questions réservées restent exclues des endpoints replay et graph, mais leurs observations contribuent aux agrégats finaux. Une personne disposant d'un accès à la machine, au port 8000 ou aux archives n'est pas isolée par cette architecture : ne pas partager ces accès avec les évaluateurs. Ne pas publier les données de corpus avant vérification de leurs droits.

## Vérifications sur Windows

1. Ouvrir la vue d'ensemble : 80 questions, 480 observations, économie globale de tokens D2 de 11,99 %.
2. Performances : sélectionner Medical puis Fact Retrieval, vérifier 10 questions/architecture et 60 observations ; changer la métrique puis exporter un CSV.
3. Analyse statistique : comparer D2 vs Vector, puis réinitialiser les filtres. Tokens totaux : différence globale -492,2125 tokens ; IC descriptif [-565,60 ; -422,55].
4. Analyse sémantique : choisir Creative Generation puis le critère Citations ; les architectures sans citations doivent afficher N/A, pas zéro.
5. Vérifier que le port 8001 répond toujours et qu'une session d'annotation de test peut reprendre. Ne pas utiliser la base de test pour l'étude réelle.

## Tests

Le fichier `tests/test_dashboard.py` couvre les 15 combinaisons de filtres, la reproduction des résumés originaux, la stabilité des intervalles, l'absence d'identifiants privés et les accès distincts. Dans un environnement avec pytest et httpx (`requirements-dev.txt` de Phase 1) :

```powershell
$env:STUDIO_RESOURCES = "$PWD\data\AdaptiveGraphRAG_Studio_Resources.zip"
.\.venv\Scripts\python.exe -m pytest tests/test_dashboard.py tests/test_replay.py tests/test_evaluation.py -q
```

Tests effectués sous Linux avec le bundle original : 36 réussis, contrôle syntaxique JavaScript avec Node réussi. Le lancement de Chromium a été bloqué par `ERR_BLOCKED_BY_ADMINISTRATOR` lors de la navigation HTTP locale ; rendu, navigation et export dans le navigateur non vérifiés. La validation visuelle sur Windows reste nécessaire. Pas de GPU, pas de nouvelle génération, pas de mutation des données d'origine.

## Périmètre

Comme en phase 2, HTML/CSS/JS natifs sans dépendances réseau, au lieu de React ; SQLite reste le stockage de l'espace évaluateur. Ce choix évite une compilation npm indisponible dans l'environnement de création. Migration React/PostgreSQL et hébergement sécurisé non réalisés. Le Playground et le Graph Explorer visuels sont prévus dans les prochaines phases ; la phase 1 fournit déjà leurs API de rejeu.
