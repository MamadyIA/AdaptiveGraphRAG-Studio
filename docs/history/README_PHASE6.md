# AdaptiveGraphRAG Studio v0.6 — Analyse humaine privée

Extension des phases 1 à 5. Tous les fichiers du ZIP sont nouveaux. Aucune modification de la base, des ressources, du moteur RAG, des services 8000 et 8001. Pas de dépendance Python additionnelle, GPU ou npm. Cette version est locale uniquement.

## Installation et suivi sur Windows

Depuis la racine du projet existant dans PowerShell :

```powershell
$zip = "$HOME\Downloads\AdaptiveGraphRAG_Studio_Phase6.zip"
Expand-Archive -LiteralPath $zip -DestinationPath $PWD.Path -Force
Test-Path .\run_human_analysis.py
.\.venv\Scripts\python.exe run_human_analysis.py
```

Ouvrir http://127.0.0.1:8002/ ; identifiant `admin`, mot de passe temporaire aléatoire affiché dans le terminal à chaque démarrage. Ne pas transmettre ce mot de passe aux évaluateurs. Les services 8000 (dashboard) et 8001 (évaluation) peuvent continuer à tourner. Le mode suivi lit `data/evaluation.sqlite3` en lecture seule, ignore `STUDIO_EVAL_DB` et ne crée pas la base si elle est absente. `--db <chemin>` permet de spécifier explicitement une autre base réelle. Le fichier de test précédent est exclu. Une base portant un nom de test/démo/simulation ou des participants aux pseudonymes commençant par TEST/DEMO/SIMUL/FAKE est refusée. Il reste de la responsabilité du propriétaire de ne jamais présenter des données fictives comme des annotations humaines.

## Préparer une vraie collecte

Avant toute collecte, valider le consentement, le protocole de recrutement et de retrait, et les droits d'utilisation des textes avec l'encadrant. Prévoir au moins deux évaluateurs indépendants qui annotent les mêmes 66 dossiers. L'évaluation ne porte pas sur la validité médicale des recommandations. Ne montrer ni les notes de ChatGPT, ni les correspondances, ni les résultats désanonymisés aux participants. Le serveur est uniquement local : ne pas ouvrir de port, tunnel ni partager les archives. Pour un accès distant, il faudra une phase de déploiement sécurisée. Sur une seule machine, le propriétaire supervise et les évaluateurs utilisent exclusivement l'interface 8001, sans accès aux fichiers ou aux autres services.

Arrêter seulement le serveur d'évaluation 8001 si celui-ci utilise encore la base de test. Dans son terminal :

```powershell
$env:STUDIO_EVAL_DB = "$PWD\data\evaluation.sqlite3"
.\.venv\Scripts\python.exe evaluation_admin.py create EVAL-001
.\.venv\Scripts\python.exe evaluation_admin.py create EVAL-002
.\.venv\Scripts\python.exe run_evaluation.py
```

Les pseudonymes ne doivent pas correspondre aux noms réels. Conserver les codes individuels secrets. Si les comptes existent, ne pas les recréer. Dans le suivi 8002, cliquer sur Actualiser pour voir les progrès. Les résultats qualitatifs restent verrouillés même si tous les participants ont terminé.

## Clôture et analyse

Après la fin de tous les participants inscrits et au moins deux consentants complets, arrêter le serveur évaluateur pour figer la collecte. Dans un terminal séparé, pointer explicitement vers la base réelle puis exporter :

```powershell
$env:STUDIO_EVAL_DB = "$PWD\data\evaluation.sqlite3"
.\.venv\Scripts\python.exe evaluation_admin.py status
.\.venv\Scripts\python.exe evaluation_admin.py export --out data/human_exports
```

Conserver le JSON original et son empreinte. Arrêter le serveur 8002 (Ctrl+C), puis relancer en remplaçant le nom ci-dessous par le nom exact du JSON réel affiché par la commande export (ne jamais utiliser un export de test) :

```powershell
.\.venv\Scripts\python.exe run_human_analysis.py --export-file "data\human_exports\human_DATE.json" --release-results
```

L'option `--release-results` confirme explicitement la clôture et exige un instantané JSON. Le serveur ne relit pas l'export pendant cette session. Il vérifie le protocole, l'empreinte du lot de dossiers, les affectations, consentements, notes, citations N/A et doublons. L'empreinte de l'export est affichée et intégrée au rapport, mais ne constitue pas une preuve d'authenticité ni d'indépendance des participants. Une étude comportant des retraits/non-réponses demande de définir une règle d'inclusion avant la collecte ; cette version ne contourne pas la condition de complétude de tous les inscrits. Aucun résultat avant satisfaction des conditions. L'analyse peut exporter le rapport agrégé JSON et trois tableaux CSV (scores, accord humain-humain et humain-IA). Aucune note par dossier, texte, mapping, commentaire ou code secret dans ces exports agrégés. Les pseudonymes et scores agrégés restent privés. Les graphiques sont interactifs dans l'interface ; les tableaux CSV permettent de recréer les graphiques du mémoire.

## Méthodes et interprétation

- Accord par paire sur les 66 dossiers distincts, pour chacun des quatre critères. Kappa de Cohen à pondération linéaire : 1 - désaccord absolu moyen observé / désaccord absolu attendu à partir des marges des paires numériques. Rapporter l'accord exact, le nombre de paires numériques, les deux N/A et les discordances d'applicabilité. Kappa indéfini si aucune paire numérique ou désaccord attendu nul.
- Les annotations de ChatGPT proviennent du fichier IA déjà figé et sont séparées des évaluations humaines. Elles ne constituent pas une vérité terrain.
- Pour les six architectures, le mapping vérifié transforme les 66 dossiers uniques en 96 observations. Chaque architecture a 16 questions. Pour chaque critère, le score affiché est 50 × moyenne des notes numériques de tous les évaluateurs et observations du système. Les N/A sont exclus et comptés séparément. La différence appariée humains–IA n'utilise que les paires numériques et peut différer de l'écart des moyennes marginales. Les nombres d'observations ne représentent pas des observations statistiquement indépendantes.
- Pas de test d'hypothèse ou de généralisation au benchmark complet : petit échantillon et évaluations ordinales potentiellement subjectives. Deux évaluateurs constituent un minimum pratique, pas une garantie de validation scientifique.
- Authentification HTTP Basic avec mot de passe aléatoire éphémère (boucle locale seulement), réponses no-store et aucune mutation de la base réelle. Il ne s'agit pas d'une solution de production HTTPS ; fermer le serveur après usage. Ne pas donner aux participants accès au dashboard scientifique ou aux fichiers privés.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q tests/test_human_analysis.py
```

Les tests créent uniquement des bases temporaires avec notes synthétiques. Ils vérifient les résultats agrégés de ChatGPT par rapport aux CSV historiques et les cas limites du kappa. Le test navigateur facultatif emploie Playwright/Chromium et une réponse réelle de l'API de test avec transport fetch simulé. Le serveur Windows en direct reste à vérifier.
