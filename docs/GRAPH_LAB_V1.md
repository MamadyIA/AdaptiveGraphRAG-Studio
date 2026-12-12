# Graph Lab v1 — Extension expérimentale de Studio

## Installation (Windows)

1. Arrêter Studio et conserver la version stable 1.0.0. Créer de préférence une branche Git `experiment/graph-lab-v1` depuis cette version.
2. Décompresser le ZIP **dans un dossier séparé** (par exemple `Downloads/AdaptiveGraphRAG_GraphLab_v1`), sans recopier par-dessus Studio.
3. Depuis la racine du Studio existant, utiliser le script `installer_graph_lab.py` du dossier décompressé, avec son chemin réel :

```powershell
$py = ".\.venv\Scripts\python.exe"
$patch = "$HOME\Downloads\AdaptiveGraphRAG_GraphLab_v1\installer_graph_lab.py"
& $py $patch --root .
& $py $patch --root . --apply
& $py -m pytest -q tests/test_graph_lab.py
.\Lancer_Studio.cmd
```

Choix 1, puis **Graph Lab · Graphes enrichis** dans le menu. Adresse locale : http://127.0.0.1:8000/graph-lab. Aucun nouveau modèle nécessaire pour les résultats précalculés. L'installation vérifie les empreintes du paquet et de l'archive originale, refuse les conflits, sauvegarde les deux fichiers adaptés dans `data/graph_lab_install_backup/`. Elle ne lance aucun commit ni push. Laisser les données dans `data/` (hors Git). Préserver tous les fichiers du paquet à leur emplacement relatif. Ne pas exposer le serveur à un réseau public.

## Protocole réalisé

- Corpus archivé : 21 documents, 4 319 passages, 104 080 entités délimitées par document, 274 354 occurrences de mentions, 7 939 relations syntaxiques candidates. Vérification exacte des offsets des mentions et relations et des textes de 5 092 occurrences de passages dans les contextes archivés.
- G0 : passages + entités, arêtes de mention dédupliquées pour la propagation. G1 : ajout des paires syntaxiques historiques. G2 : exclusion des occurrences signalées par des marqueurs lexicaux (une paire demeure si une autre occurrence est conservée). G3 : G2 + unités textuelles obtenues par ponctuation et fusion de segments pour préserver les spans. G4 : G3 + réification des relations non signalées en nœuds affirmations reliés au sujet, à l'objet et à l'unité de preuve. Les documents sont des nœuds de provenance hors propagation. Les affirmations signalées restent au catalogue mais hors G4. Pas d'alignement interdocuments. Aucun nouveau fait extrait par LLM dans G4.
- Récupération : mêmes graines issues des passages déjà sélectionnés par Vector RAG dans la campagne finale, poids réciproques du rang, PPR alpha=0,85, résidu L1 <= 1e-7, maximum 150 itérations, top 10 passages. Ni graines entités de requête, ni nouveau FAISS, ni budget de tokens égalisé, ni génération. 80 questions déjà utilisées, 400 observations, toutes convergées. Recouvrement lexical : moyenne du meilleur recouvrement de termes par preuve sur les passages sélectionnés, liste de mots vides propre au laboratoire. Ce n'est ni l'Evidence Recall officiel ni une reproduction de D2. Source Hit et MRR portent sur le document de référence, peu discriminants en médical (un seul document).
- Les règles lexicales ont été motivées par l'audit exploratoire antérieur de 300 relations (un juge IA). Pas de validation indépendante. Sur cet audit, elles signalent 17/46 relations incorrectes et 48/188 relations soutenues. Ni « conservée » ni « signalée » n'est un verdict de vérité. Les catégories de prédicats sont des familles lexicales, pas une ontologie validée. Le poids des nouveaux liens est heuristique.
- Topologie : projection simple non orientée des seuls liens de propagation, sans nœuds document. Robustesse ciblée à 5 % : fraction des paires initialement connectées restant connectées après suppression selon le degré initial, départages déterministes. Il s'agit d'une mesure topologique, pas de qualité RAG.
- Les résultats ne montrent pas d'amélioration du proxy lexical pour G2–G4. Une structure enrichie ne garantit pas une meilleure récupération. Le pilote sémantique puis l'évaluation indépendante sont nécessaires pour étudier des relations réellement enrichies.

## Reproduire sans écraser les résultats livrés

Depuis la racine Studio (PyArrow, NumPy, SciPy requis ; vérifier qu'ils sont installés dans l'environnement choisi), exécuter :

```powershell
& $py -m graph_lab_app.build --bundle .\data\AdaptiveGraphRAG_Studio_Resources.zip --audit .\data\graph_lab_v1\relations_annotees.csv --out .\data\graph_lab_reproduction
```

Le paquet contient la base SQLite calculée et son manifeste, `summary.json` et l'audit source. Ici, faute de PyArrow disponible dans le conteneur, le Parquet gelé a été décodé par un lecteur de récupération strict (format Snappy vérifié) puis confronté à toutes les mentions et relations archivées et aux textes des contextes. Le constructeur standard utilise PyArrow ; sa lecture Parquet n'a pas été exécutée dans cet environnement. Le lecteur de récupération et le journal de construction sont fournis dans `docs/qualification/`. Les résultats scientifiques sont calculés, non simulés. `build.py` reconstruit les résultats et vérifie les empreintes du corpus d'origine. La base privée contient du texte du corpus, pas les questions ou réponses de référence.

## Pilote LLM local (à exécuter après contrôle)

L'extraction de relations sémantiques nouvelles n'a pas été exécutée : aucun serveur LLM local n'était accessible ici. Le script `graph_lab_app/pilot.py` sélectionne une fois 200 passages (100 de chaque domaine), indépendamment des questions et références, et utilise exclusivement le serveur llama.cpp à l'adresse `127.0.0.1:8080` sans proxy ni redirection. Les résultats sont des candidats structurés avec preuves exactes et offsets ; la vérification des citations ne valide pas le sens. Démarrer le serveur local manuellement avec le GGUF Qwen disponible et un contexte suffisant (au moins 4096 tokens). Exécuter d'abord :

```powershell
& $py -m graph_lab_app.pilot --limit 5
```

Puis examiner `data/graph_lab_v1/pilot/records.json`. Le script reprend les calculs en vérifiant l'identité du modèle, l'empreinte du prompt et de l'échantillon. `--limit 200` fixe la cible totale, pas le nombre de nouveaux appels. Le tableau de bord affiche l'avancement après rechargement. Aucun candidat LLM ne modifie les variantes automatiquement. Les sorties invalides sont conservées avec leur statut. Le parseur de sorties est testé ; l'appel réel au modèle local ne l'est pas. Étape suivante : annoter indépendamment et évaluer la précision des candidats, corriger le schéma si nécessaire, calibrer sur validation, puis comparer sur de nouvelles questions réservées. Ne pas confondre ce pilote avec une validation clinique.

## Retour à la version stable

Les originaux des deux fichiers adaptés sont sauvegardés dans `data/graph_lab_install_backup/dashboard_app/`. Arrêter Studio, remettre ces deux fichiers depuis la sauvegarde, puis retirer `graph_lab_app/`, `tests/test_graph_lab.py`, `docs/GRAPH_LAB_V1.md` et, si souhaité après sauvegarde, `data/graph_lab_v1/`. Ne pas supprimer les résultats historiques. Aucune modification du moteur RAG, du rapport existant ou du tag v1.0.0.
