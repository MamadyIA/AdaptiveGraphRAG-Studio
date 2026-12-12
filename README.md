# AdaptiveGraphRAG Studio

**Version cible : 1.0.0 — Projet du module Réseaux complexes, Master 2 Intelligence artificielle.**

Conception et évaluation d'un système RAG adaptatif fondé sur la complexité des requêtes et les graphes documentaires. L'objectif est d'étudier quand une récupération vectorielle, un reclassement ou une propagation sur graphe sont utiles, tout en maîtrisant le budget contextuel.

Article de référence : Xiang et al., *When to Use Graphs in RAG: A Comprehensive Analysis for Graph Retrieval-Augmented Generation*, ICLR 2026. [GraphRAG-Bench](https://github.com/GraphRAG-Bench/GraphRAG-Benchmark).

## Démarrage rapide (Windows)

Pour une installation déjà opérationnelle, ouvrir `Lancer_Studio.cmd`. Ne pas réinstaller les modèles ni les environnements.

Pour un nouveau checkout, Python 3.11+ et l'archive privée originale `AdaptiveGraphRAG_Studio_Resources.zip` sont nécessaires. Copier l'archive **sans l'extraire** dans `data/`. Les résultats topologiques versionnés sont nécessaires au dashboard. Depuis la racine, dans PowerShell :

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe verify_data.py
.\Lancer_Studio.cmd
```

Sur Linux/macOS, utiliser `.venv/bin/python` et lancer `studio_launcher.py` (les procédures du mode direct sont documentées pour Windows). La partie scientifique en rejeu ne nécessite ni GPU ni poids LLM. Pour l'inférence locale réelle, préparer séparément `.venv_live`, les modèles BGE, le tokenizer Qwen original, le GGUF Qwen 1.5B et l'exécutable llama.cpp ; voir [le guide du mode direct](docs/history/README_PHASE7.md), en ignorant l'ancienne étape de décompression de la phase 7.

## Utilisation

Le lanceur ne démarre qu'un service à la fois. Pour revenir au menu, appuyer sur Entrée dans le terminal, puis fermer l'ancien onglet ; choisir 0 pour quitter. Les ports 8000–8003 et 8080 doivent être libres avant lancement. Les services restent sur `127.0.0.1`.

| Choix | Fonction | Adresse / port |
|---|---|---|
| 1 | Accueil, Playground, Explorateur, Topologie, Graph Lab G0–G5, Rapport | [Dashboard](http://127.0.0.1:8000/) |
| 2 | Inférence D2 réelle sur CPU | [RAG Live](http://127.0.0.1:8003/) |
| 3 | Évaluation de test, données fictives | 8001 |
| 4 | Collecte humaine réelle (facultative, après validation du protocole) | 8001 |
| 5 | Suivi privé | 8002 |
| 6 | Gestion des évaluateurs et exports | terminal |
| 7 | Analyse privée après clôture explicite | 8002 |
| 8 | Diagnostic | terminal |
| 0 | Quitter | — |

Le [rapport scientifique](http://127.0.0.1:8000/scientific-report) est le support de présentation du module : six sections, graphiques filtrables, architecture détaillée et simulateur D2. Pour l'imprimer, choisir A4, échelle 100 %, sans en-têtes et pieds de page du navigateur. Les réglages du navigateur peuvent modifier la pagination. L'[analyse topologique](http://127.0.0.1:8000/network-analysis) donne accès aux mesures et à la robustesse du réseau.

## Architecture et résultats

Hors ligne : segmentation (384 tokens, chevauchement 64), encodage BGE et index FAISS ; extraction spaCy des mentions et des relations syntaxiques candidates ; classificateur TF-IDF + régression logistique. Les entités sont délimitées par document.

À l'inférence, la classe prédite fixe le budget initial. Une recherche vectorielle fournit dix passages et des signaux de risque (similarité, marge, couverture des termes et entités, confiance de classification, redondance). D2 conserve le vectoriel ou déclenche le reranking ou le graphe. Le graphe utilise Personalized PageRank (alpha 0,85 ; graines vectorielles et entités ; relations candidates pondérées à 0,25). Les passages sont fusionnés si nécessaire, dédupliqués puis sélectionnés dans le budget de 2 048, 3 072 ou 4 096 tokens avant une seule génération.

| Indicateur | Résultat archivé |
|---|---:|
| Questions finales / configurations | 80 / 6 |
| Observations / générations distinctes | 480 / 343 |
| Nœuds / arêtes du multigraphe | 108 399 / 282 293 |
| Composantes faiblement connexes | 21 |
| Arêtes simples non orientées | 241 186 |
| Communautés Louvain locales | 459 |
| Tokens totaux moyens Vector RAG / D2 | 4 103,7 / 3 611,5 |
| Réduction des tokens totaux de D2 vs Vector RAG | 11,99 % |
| ROUGE-L Vector RAG / D2 | 20,41 % / 19,94 % |

L'économie de tokens est observée sur le protocole final avec Qwen 7B. La différence de ROUGE-L n'établit ni équivalence ni supériorité générale. Le recouvrement lexical des preuves n'est pas l'Evidence Recall officiel. Les liens syntaxiques ne sont pas des faits vérifiés, les composantes documentaires résultent du choix de construction et la robustesse mesure la connectivité, pas la qualité de génération après perturbation. Le mode live CPU utilise Qwen 1.5B GGUF et ne reproduit pas la campagne Qwen 7B. Les annotations qualitatives assistées par IA ne constituent pas une évaluation humaine indépendante ; celle-ci reste non réalisée. Aucune validation clinique n'est revendiquée.

## Organisation du code

| Chemin | Rôle |
|---|---|
| `rag_engine/`, `backend/` | Fonctions originales, ressources, API de rejeu |
| `dashboard_app/`, `playground_app/`, `graph_explorer_app/` | Exploration et comparaison scientifique |
| `network_analysis_app/` | Topologie, résultats vérifiés par SHA-256 et scripts de reproduction |
| `scientific_report_app/` | Rapport interactif et simulateur pédagogique |
| `live_app/` | Récupération et génération locale |
| `eval_app/`, `human_analysis_app/` | Collecte et analyse privées |
| `tests/` | Tests de non-régression et contrôles navigateur |
| `docs/` | Provenance, historique et rapports de qualification |
| `data/`, `models/`, `llama_cpp/`, `.venv*` | Ressources locales, à sauvegarder séparément de Git |

## Vérification et reproductibilité

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install --no-cache-dir -r requirements-dev.txt
$env:STUDIO_RESOURCES = (Resolve-Path ".\data\AdaptiveGraphRAG_Studio_Resources.zip").Path
& $py -m pip check
& $py -m pytest -q tests --tb=short
& $py verify_data.py
```

La qualification Windows avant consolidation documentaire a donné 77 tests réussis et un avertissement de dépréciation Starlette. Voir [le relevé](docs/qualification/QUALIFICATION_WINDOWS.md). Relancer ces contrôles après la consolidation ou un nouveau checkout. La vérification standard des données ne charge pas les modèles et ne reconstruit pas le graphe complet. L'option `verify_data.py --full-graph` utilise plus de RAM ; elle est facultative. Pour reproduire la topologie sans écraser les résultats livrés :

```powershell
& $py -m network_analysis_app.analyse_reseaux --resources $env:STUDIO_RESOURCES --out .\topology_results
```

L'option `--plots` requiert Matplotlib (facultatif). Ne pas modifier `network_analysis_app/resultats/` : les empreintes sont contrôlées au chargement. Les anciens guides sont des archives historiques ; ne pas réinstaller les phases par-dessus la version consolidée.

- [Historique des phases](docs/history/)
- [Rapports de qualification](docs/qualification/)
- [Provenance du noyau](docs/source_manifest.json)
- [Audit des ressources](docs/audit_report.json)
- [Journal des changements](CHANGELOG.md)

## Confidentialité et livraison

Prototype pédagogique local, pas un service de production. Conserver le dépôt privé ; ne pas publier les corpus, modèles, réponses de référence, mappings, bases SQLite, identifiants ou exports d'évaluation. Les droits de redistribution des corpus doivent être vérifiés. Les modes évaluateurs sont isolés des écrans scientifiques ; la collecte réelle nécessite l'accord de l'encadrant, des consignes et le consentement. Consulter [le protocole de collecte](docs/history/README_PHASE6.md) et [les précautions du lanceur](docs/history/README_PHASE8.md). Les archives et notebooks de recherche, qui ne sont pas inclus dans Git, doivent rester sauvegardés à part. Ne pas exposer les serveurs sur Internet ou le réseau local.

## Refonte de l’espace scientifique

Consulter le [dossier UX](docs/qualification/ux/README.md) pour l’audit, les parcours, le design system, les captures et les résultats de qualification.
