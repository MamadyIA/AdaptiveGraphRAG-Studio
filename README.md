# AdaptiveGraphRAG Studio

**Version cible : 1.0.0 — Projet du module Réseaux complexes, Master 2 Intelligence artificielle.**

Conception et évaluation d'un système RAG adaptatif fondé sur la complexité des requêtes et les graphes documentaires. L'objectif est d'étudier quand une récupération vectorielle, un reclassement ou une propagation sur graphe sont utiles, tout en maîtrisant le budget contextuel.

Article de référence : Xiang et al., *When to Use Graphs in RAG: A Comprehensive Analysis for Graph Retrieval-Augmented Generation*, ICLR 2026. [GraphRAG-Bench](https://github.com/GraphRAG-Bench/GraphRAG-Benchmark).

## Démarrer après un clone

**Pour découvrir le Studio**, installer Python 3.11 ou ultérieur et ouvrir `Lancer_Studio.cmd` sous Windows. Le lanceur prépare l’environnement Python au besoin. En l’absence de l’archive de recherche, il ouvre la démonstration publique sur [127.0.0.1:8000](http://127.0.0.1:8000/). Elle compare la recherche lexicale et la propagation PageRank sur un [corpus fictif](dashboard_app/demo_data/corpus.json) et permet de consulter la [topologie versionnée](http://127.0.0.1:8000/network-analysis).

Sous Linux ou macOS, exécuter depuis la racine du clone.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run_dashboard.py --public
```

Sous Windows, on peut aussi lancer explicitement la démonstration avec `& .\.venv\Scripts\python.exe run_dashboard.py --public` après installation. Arrêter le serveur avec Ctrl+C.

### Accéder au Studio scientifique

Les personnes disposant des ressources qualifiées copient l’archive originale dans `data/AdaptiveGraphRAG_Studio_Resources.zip` **sans l’extraire**. Vérifier l’archive après installation des dépendances, puis lancer le mode 1.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe verify_data.py
.\Lancer_Studio.cmd
```

Sur Linux ou macOS, utiliser `.venv/bin/python` et lancer `studio_launcher.py`. Pour lancer directement le mode scientifique, utiliser `python run_dashboard.py` dans l’environnement du projet. Ce point d’entrée accepte aussi `STUDIO_RESOURCES` avec le chemin absolu de l’archive. Le rejeu s’exécute sur CPU sans poids LLM.

| Ressource à fournir séparément | Fonction |
|---|---|
| `data/AdaptiveGraphRAG_Studio_Resources.zip` | Démarrage scientifique, corpus, index et rejeu D2. L’empreinte de l’archive est vérifiée par `verify_data.py`. |
| `data/graph_lab_v1/` et `data/graph_lab_spacy_v1/` | Comparaison G0–G5, provenance des passages et G5 réel. |
| `docs/qualification/AGR-D3-FINAL/results/question_results.json` | Rejeu D3 question par question et filtres appariés. Utiliser l’export qualifié vérifié par `demo_d3/archive.py`. Les agrégats sont versionnés. |
| `qualification_local/` | Archives scellées V2 et SCI-002 pour les exécutions V2 et G5. [Préparation V2](docs/DEMO_V2_LANCEMENT.md) |
| `.venv_live`, modèles BGE, spaCy et tokenizer Qwen | Récupération réelle sur CPU. [Dépendances CPU](requirements-live.txt) · [Guide du mode direct](docs/history/README_PHASE7.md) |
| Qwen GGUF et llama.cpp | Génération locale facultative. |

## Utilisation

Le lanceur ne démarre qu'un service à la fois. Pour revenir au menu, appuyer sur Entrée dans le terminal, puis fermer l'ancien onglet ; choisir 0 pour quitter. Les ports 8000–8003 et 8080 doivent être libres avant lancement. Les services restent sur `127.0.0.1`.

| Choix | Fonction | Adresse / port |
|---|---|---|
| 1 | Architectures, réseaux G0–G5, résultats, démonstrations D3 et V2, outils scientifiques | [Parcours du Studio](http://127.0.0.1:8000/overview) |
| 2 | Inférence D2 réelle sur CPU | [RAG Live](http://127.0.0.1:8003/) |
| 3 | Évaluation de test, données fictives | 8001 |
| 4 | Collecte humaine réelle (facultative, après validation du protocole) | 8001 |
| 5 | Suivi privé | 8002 |
| 6 | Gestion des évaluateurs et exports | terminal |
| 7 | Analyse privée après clôture explicite | 8002 |
| 8 | Diagnostic | terminal |
| 0 | Quitter | — |

Le [rapport scientifique](http://127.0.0.1:8000/scientific-report) est le support de présentation du module : six sections, graphiques filtrables, architecture détaillée et simulateur D2. Pour l'imprimer, choisir A4, échelle 100 %, sans en-têtes et pieds de page du navigateur. Les réglages du navigateur peuvent modifier la pagination. L'[analyse topologique](http://127.0.0.1:8000/network-analysis) donne accès aux mesures et à la robustesse du réseau.

## Démonstration V2

Dans le mode 1, ouvrir [Démonstration V2](http://127.0.0.1:8000/v2). Le tableau de bord présente les exports vérifiés de l’étude des 46 questions historiques. ET25 est sélectionné par défaut. Les six bras sont consultables dans les archives et sélectionnables pour une exécution CPU locale lorsque les ressources qualifiées sont disponibles. L’exécution interactive est une récupération sur un seul cas et un seul bras, sans génération. Le mode 2 reste consacré au pipeline D2.

Dans l’étude archivée, W, G et G-noHub ont fourni le même classement et le même contexte ET25 sur les 46 questions. Trois explorations ont été autorisées et aucun complément n’a été admis. Le recouvrement lexical affiché est un proxy. Les métriques sémantiques sont indisponibles pour ce lot.

Le mode 1 propose aussi la [démonstration D3](http://127.0.0.1:8000/d3). Cette expérience combine le routage D2 et les cibles fiables de V2 avec une intégration protégée des passages PPR. G1 sert à la comparaison principale, G5 à l’analyse de l’effet du graphe. Le [guide D3](docs/qualification/AGR-D3-FINAL/DEMONSTRATION.md) documente l’interface et la reproduction locale.

Le [parcours du Studio](http://127.0.0.1:8000/overview) ouvre le mode 1. Il réunit l’article, les schémas interactifs des architectures, la construction des réseaux G0 à G5, les résultats filtrables et le rejeu D3. Le [guide de présentation](docs/qualification/AGR-STUDIO-OVERVIEW-001/GUIDE.md) propose un parcours de 12 minutes.

Consulter les [instructions de lancement V2](docs/DEMO_V2_LANCEMENT.md), le [parcours de présentation](docs/DEMO_V2_GUIDE.md) et le [rapport scientifique final](docs/DEMO_V2_RAPPORT_SCIENTIFIQUE.md).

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
| `dashboard_app/`, `studio_ui/` | Dashboard, parcours `/overview`, démonstration publique et navigation |
| `playground_app/`, `graph_explorer_app/`, `graph_lab_app/` | Rejeu et exploration scientifique G0–G5 |
| `network_analysis_app/` | Topologie, résultats vérifiés par SHA-256 et scripts de reproduction |
| `scientific_report_app/` | Rapport interactif et simulateur pédagogique |
| `demo_v2/` | Démonstration V2, exports scientifiques en lecture seule et exécution CPU isolée |
| `demo_d3/` | Protocole D3, routage, PPR, protection et évaluation appariée |
| `research_sources/v2/` | Sources de recherche vérifiées pour la revue. Le worker charge les modules depuis l’archive scellée. |
| `live_app/` | Récupération et génération locale |
| `eval_app/`, `human_analysis_app/` | Collecte et analyse privées |
| `tests/` | Tests de non-régression et contrôles navigateur |
| `docs/` | Provenance, historique et rapports de qualification |
| `data/`, `models/`, `llama_cpp/`, `.venv*` | Ressources locales, à sauvegarder séparément de Git |

## Vérification et reproductibilité

Après un clone, installer `requirements-dev.txt` avec le Python de l’environnement virtuel. Les tests suivants couvrent la démo publique ainsi que les cas synthétiques et les agrégats V2/D3, à partir des seuls fichiers versionnés.

```text
python -m pip install -r requirements-dev.txt
python -m pip check
python -m pytest -q tests/test_public_dashboard.py tests/test_launcher.py tests/test_demo_d3.py tests/test_demo_v2.py tests/test_live.py tests/test_et25.py tests/test_information_gap.py tests/test_integration_execution.py tests/test_network_exploration.py tests/test_protected_integration.py -k "not test_verified_archive"
```

Avec les ressources du Studio scientifique, lancer la suite complète. Exemple PowerShell.

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install --no-cache-dir -r requirements-dev.txt
$env:STUDIO_RESOURCES = (Resolve-Path ".\data\AdaptiveGraphRAG_Studio_Resources.zip").Path
& $py -m pip check
& $py -m pytest -q tests --tb=short
& $py verify_data.py
```

La vérification standard des données contrôle l’archive et ses manifestes. L’option `verify_data.py --full-graph` reconstruit le graphe et utilise plus de RAM. Pour reproduire la topologie dans un autre dossier, lancer la commande suivante.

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

Le Studio est un prototype pédagogique exécuté sur le poste local. Conserver les corpus de recherche, modèles, réponses de référence, correspondances, bases SQLite, identifiants et exports d’évaluation sur les postes autorisés. Les modes évaluateurs sont isolés des écrans scientifiques. La collecte réelle nécessite l’accord de l’encadrant, des consignes et le consentement. [Protocole de collecte](docs/history/README_PHASE6.md) · [Précautions du lanceur](docs/history/README_PHASE8.md)

## Refonte de l’espace scientifique

Consulter le [dossier UX](docs/qualification/ux/README.md) pour l’audit, les parcours, le design system, les captures et les résultats de qualification.
