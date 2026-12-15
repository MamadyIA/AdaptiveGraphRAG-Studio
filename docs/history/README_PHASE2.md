# AdaptiveGraphRAG Studio — Phase 2 (espace évaluateur local)

Cette mise à jour s'ajoute à la phase 1 déjà installée. Elle ne remplace aucun fichier de cette phase et ne modifie aucune ressource scientifique. L'espace évaluateur est un service distinct du rejeu des architectures.

## Installation Windows

1. Décompresser le ZIP de la phase 2 directement dans `AdaptiveGraphRAG_Studio_Phase1/`, à côté de `run_local.py`. Les nouveaux fichiers `run_evaluation.py`, `evaluation_admin.py` et le dossier `eval_app/` doivent se trouver à cette racine. Garder `.venv` et `data/AdaptiveGraphRAG_Studio_Resources.zip` existants.
2. Ouvrir PowerShell à la racine du projet. Pour tester sans polluer la future collecte, utiliser une base séparée :

```powershell
$env:STUDIO_EVAL_DB = "$PWD\data\evaluation_test.sqlite3"
.\.venv\Scripts\python.exe evaluation_admin.py create TEST-001
.\.venv\Scripts\python.exe run_evaluation.py
```

Copier le code individuel généré par la commande `create`, puis ouvrir `http://127.0.0.1:8001/`. Ne pas partager le code dans les captures ou les messages publics. Le backend scientifique de phase 1 peut continuer sur le port 8000 (propriétaire uniquement). Aucun modèle, GPU, npm ou nouveau paquet Python n'est nécessaire.

3. Vérifier : connexion, consentement explicite, question, référence, réponse anonyme, passages repliables, barèmes exacts en anglais, quatre critères, commentaires, sauvegarde, déconnexion et reprise. Pour un test, saisir des notes fictives uniquement dans la base de test. Si le compte de test existe déjà, réutiliser son code ou créer un autre pseudonyme. La commande create n'affiche le code qu'une seule fois.
4. Dans un autre PowerShell, à la même racine, sélectionner exactement la même base avant de consulter les progrès ou d'exporter :

```powershell
$env:STUDIO_EVAL_DB = "$PWD\data\evaluation_test.sqlite3"
.\.venv\Scripts\python.exe evaluation_admin.py status
.\.venv\Scripts\python.exe evaluation_admin.py export --out data/test_exports
```

L'export JSON conserve l'ordre d'attribution, les scores (null pour N/A), les pseudonymes, commentaires, dates et empreinte du jeu d'annotation. Le CSV est fourni pour consultation. Les codes secrets et le mapping des architectures ne sont pas exportés. Les exports de test sont à exclure du mémoire. Conserver la base réelle et ses sauvegardes dans un dossier privé.

## Contrat expérimental

- Les 66 dossiers originaux sont chargés après vérification du bundle par `ResourceStore`. Chaque évaluateur reçoit les mêmes 66 dossiers dans un ordre aléatoire individuel conservé en base. Ils correspondent aux 96 observations, 16 questions et 6 architectures du protocole existant.
- Aucun score IA, nom de système, UID d'origine, mapping privé ou données de rejeu n'est retourné par le service évaluateur. Ce dernier ne sert aucun fichier du dossier data, et ses routes de documentation sont désactivées. Le code source et le bundle privé restent réservés au propriétaire. Il n'est pas possible de garantir l'aveugle si les évaluateurs accèdent par ailleurs à ces fichiers ou à une démonstration contenant les questions réservées.
- Les quatre critères restent séparés, notes entières 0/1/2 ; fidélité N/A uniquement lorsque l'évaluateur juge qu'il n'y a pas de faits à évaluer ; citations N/A exactement si aucune citation n'est présente. Un score N/A n'est pas un zéro. Le barème est celui sauvegardé dans le bundle. Le serveur valide les types et l'applicabilité des citations, pas le bien-fondé des notes.
- Consentement enregistré par pseudonyme. Aucun nom ou renseignement personnel demandé. Les commentaires sont facultatifs. Les annotations soumises sont verrouillées et un renvoi identique est idempotent ; un formulaire non soumis n'est pas sauvegardé. La progression survit au redémarrage grâce à SQLite.
- Les deux participants fictifs des tests ne constituent pas une collecte humaine. Après validation locale, créer des comptes réels seulement dans une base distincte. Prévoir au moins deux évaluateurs indépendants annotant les mêmes dossiers. Si l'on réduit l'échantillon, définir et figer un nouveau protocole avant de collecter. Ne pas montrer les notes de ChatGPT ni les résultats individuels avant la fin.

## Sécurité et déploiement

**Cette version est locale uniquement.** Le serveur écoute sur `127.0.0.1:8001`, contrôle les hôtes et les écritures cross-origin, utilise des codes aléatoires de forte entropie dont seuls les condensats sont stockés, des sessions révocables à expiration, des cookies HttpOnly/SameSite strict, et une validation stricte des notes. Le cookie n'est pas Secure car le serveur est limité à HTTP local. Aucun compte administrateur ou endpoint d'administration public : utiliser le CLI sur le poste du propriétaire.

Ne pas changer l'hôte en `0.0.0.0`, ouvrir de tunnel, publier le dossier ou partager l'archive privée. Avant collecte à distance, vérifier les droits de redistribution des textes (notamment les guides médicaux), les exigences institutionnelles de consentement/retrait et conservation des données, et ajouter HTTPS, contrôle de débit/gestion des sessions, révocation des comptes, sauvegardes testées, règles de déploiement et administration sécurisée. Le texte de consentement local est un brouillon à valider avec l'encadrant avant la vraie étude. L'analyse des accords humains et la levée de l'anonymat après gel des annotations feront l'objet d'un module séparé.

## Choix et limites techniques

Le registre npm était inaccessible dans l'environnement de construction. Cette version utilise donc HTML/CSS/JavaScript natifs et FastAPI avec SQLite pour faciliter le test Windows sans dépendances additionnelles. React et PostgreSQL restent des cibles de consolidation ultérieure. Aucun dashboard scientifique visuel, mode direct, analyse d'accord ou hébergement public ajouté ici. Le navigateur de l'environnement de construction a bloqué l'accès à localhost : le rendu et le parcours navigateur n'ont pas pu être confirmés. La syntaxe JavaScript et les parcours API ont été vérifiés. Une vérification visuelle locale reste nécessaire.

## Tests optionnels

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q tests/test_evaluation.py
```

Les tests utilisent des fichiers SQLite temporaires et des scores fictifs, jamais la vraie base. Le script facultatif `tests/browser_smoke.py` utilise également une base temporaire et un port séparé. Pour l'exécuter après installation de Playwright et de Chromium :

```powershell
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe tests/browser_smoke.py
```

Ne pas exposer publiquement le serveur de la phase 1 ni celui de la phase 2.
