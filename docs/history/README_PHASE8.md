# AdaptiveGraphRAG Studio v0.8 — Lanceur Windows unique

Extension additive des phases 1 à 7. Aucun fichier antérieur n'est remplacé. Aucun modèle, archive de recherche, annotation ou mot de passe n'est inclus dans ce ZIP. Aucun téléchargement ni nouvelle dépendance. Usage privé local uniquement.

## Installation

Arrête les anciens serveurs Studio et llama.cpp dans leurs terminaux avec Ctrl+C (ports 8000, 8001, 8002, 8003, 8080). Si une requête ou une annotation est en cours, attends sa fin et vérifie l'enregistrement avant de fermer.

Depuis le dossier **AdaptiveGraphRAG_Studio_Phase1** dans PowerShell :

```powershell
$zip = "$HOME\Downloads\AdaptiveGraphRAG_Studio_Phase8.zip"
Expand-Archive -LiteralPath $zip -DestinationPath $PWD.Path -Force
Test-Path .\Lancer_Studio.cmd
Test-Path .\studio_launcher.py
```

Les deux réponses doivent être `True`. Double-clique ensuite sur `Lancer_Studio.cmd` dans l'Explorateur Windows. Le fichier utilise automatiquement `.venv\Scripts\python.exe`, même si ton PowerShell n'a pas activé l'environnement. Alternative :

```powershell
.\.venv\Scripts\python.exe studio_launcher.py
```

## Menu

| Choix | Module | Port |
|---|---|---:|
| 1 | Dashboard, Playground, Graph Explorer | 8000 |
| 2 | RAG en direct CPU | 8003 |
| 3 | Évaluation de test | 8001 |
| 4 | Évaluation humaine réelle | 8001 |
| 5 | Suivi administrateur de la collecte réelle | 8002 |
| 6 | Création de codes, état et export des évaluateurs | — |
| 7 | Analyse d'un export réel après clôture explicite | 8002 |
| 8 | Diagnostic des fichiers, du disque et des ports | — |
| 0 | Quitter | — |

Sélectionne un module : le navigateur par défaut s'ouvre après le démarrage du serveur. Si le navigateur ne s'ouvre pas, utilise l'adresse imprimée. Pour changer de module, retourne au terminal et appuie sur **Entrée** ; attends l'arrêt complet, ferme l'ancien onglet, puis choisis un autre module. Le lanceur utilise un verrou local `.studio_launcher.lock` sans contenu sensible, relâché automatiquement par le système à sa fermeture. Ne supprime pas le verrou pendant l'utilisation. Il ne lance qu'un service à la fois pour limiter la RAM et éviter d'exposer les réponses scientifiques pendant une annotation. Il refuse de démarrer si un des cinq ports Studio est occupé ; il ne tue jamais automatiquement les anciens processus.

Le service reçoit la demande d'arrêt par un canal privé. Une requête en cours peut retarder la fermeture, en particulier le RAG local. Le mode direct utilise toujours la phase 7, qui lance et arrête elle-même les processus de recherche et llama.cpp. Le port 8080 doit rester libre avant de le démarrer. Ne ferme pas brutalement la fenêtre du lanceur ; utilise Entrée puis 0. En cas de blocage prolongé, Ctrl+C pendant l'arrêt offre une option de secours `FORCER` qui termine exclusivement le processus enfant lancé et son arbre (taskkill sur Windows). Une fermeture forcée peut perdre les opérations non enregistrées. L'arrêt forcé de l'arbre n'a pas été testé sur Windows.

## Collecte scientifique : séparation obligatoire

Les modes test et réel sélectionnent explicitement `data/evaluation_test.sqlite3` et `data/evaluation.sqlite3`. Une ancienne variable d'environnement PowerShell `STUDIO_EVAL_DB` ne peut pas rediriger le lanceur vers une autre base. Le mode 3 permet de réutiliser les codes TEST déjà créés. Dans le menu 6, les nouveaux codes sont créés avec `TEST-` ou `EVAL-` selon le mode ; les codes et les mots de passe ne sont pas écrits dans les journaux du lanceur.

Avant toute collecte réelle, valide le consentement, les critères d'inclusion et la procédure avec l'encadrant. Ne laisse pas les évaluateurs accéder au terminal, aux fichiers du projet, au mode direct, au dashboard ni au suivi privé. Seul le propriétaire utilise le lanceur. Le mode 4 demande la confirmation `COLLECTE`. Le mode 5 affiche `admin` et un mot de passe temporaire dans le terminal, comme la phase 6. Ferme l'onglet privé avant de passer en mode évaluateur ; les codes de test ne sont pas réutilisables en collecte réelle. Ne partage jamais le mot de passe, les archives, les mappings ou les exports.

Le menu 6 peut exporter la base réelle dans `data/human_exports/`. Le mode 7 demande de choisir un export JSON original produit par la CLI, puis de confirmer `CLOTURE`. Le module de la phase 6 reste responsable de vérifier le protocole, les dossiers, les annotations, l'absence de données de test et la complétude avant de déverrouiller les résultats (au moins deux participants complets). Le lanceur ne fabrique pas d'annotations, ne clôture pas automatiquement la collecte et ne modifie pas le protocole. Il ne peut pas garantir l'indépendance des évaluateurs ni prouver l'authenticité d'un export.

## Diagnostic et limites

Le diagnostic peut aussi être lancé directement :

```powershell
.\.venv\Scripts\python.exe studio_launcher.py --diagnostic
```

Il vérifie la présence des fichiers, pas la validité des poids, des dépendances ou des résultats. Les contrôles d'intégrité des phases précédentes restent actifs. Pour le mode direct, conserve `.venv_live`, `models/live_retrieval/manifest.json`, le GGUF et un unique exécutable `llama-server.exe` dans `llama_cpp/`. Si un élément manque, suis `README_PHASE7.md` : le lanceur n'installe rien automatiquement.

Ce menu ne transforme pas les services en application distribuable ou en hébergement public. Le serveur est toujours limité à la boucle locale ; une collecte à distance nécessite un déploiement sécurisé séparé. Ce n'est pas une véritable authentification de l'ordinateur : protège l'accès physique au terminal. Le choix d'un seul service à la fois limite la consommation mémoire mais ne garantit pas que l'inférence tient dans la RAM. La génération de démonstration reste Qwen 1.5B et non le modèle 7B de l'expérience originale.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_launcher.py
```

Voir `docs/qualification/TEST_REPORT_PHASE8.txt` pour les vérifications réellement exécutées. Les tests HTTP de lancement réalisés sous Linux ne constituent pas un test du fichier `.cmd`, de l'ouverture de navigateur ou de l'inférence Windows. Aucune vraie donnée humaine n'a été collectée par les tests.
