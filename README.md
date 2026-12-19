# AdaptiveGraphRAG Studio

**Une application web locale pour comprendre la recherche documentaire avec ou sans graphes.**

Un système RAG recherche des passages dans des documents pour aider un modèle de langage à répondre. AdaptiveGraphRAG étudie comment choisir entre recherche vectorielle, reclassement des passages et exploration de graphe, tout en limitant le nombre de tokens utilisés.

Ce projet du module **Réseaux complexes, Master 2 Intelligence artificielle** propose une démo accessible après un clone et un espace scientifique pour consulter les expériences avec leurs ressources locales.

## Démarrer simplement

### Prérequis

- **Python 3.11 ou plus**, avec `pip` et `venv`. Le projet a été vérifié avec Python 3.12.
- **Git** pour cloner le dépôt. Vous pouvez aussi utiliser **Code → Download ZIP** sur GitHub, puis extraire le dossier.
- Un navigateur et une connexion Internet pour installer les dépendances au premier lancement.

La démo utilise un **petit corpus fictif inclus dans le dépôt**. Elle fonctionne sur CPU, sans GPU, sans clé API et sans téléchargement de modèle de langage.

### Windows — le plus simple

Lors de l’installation de Python, cochez **Add python.exe to PATH**, puis ouvrez un nouveau terminal. Vérifiez que `python --version` affiche une version 3.11 ou supérieure.

Dans PowerShell :

```powershell
git clone https://github.com/MamadyIA/AdaptiveGraphRAG-Studio.git
cd AdaptiveGraphRAG-Studio
.\Lancer_Studio.cmd
```

Vous pouvez aussi ouvrir le dossier téléchargé et **double-cliquer sur `Lancer_Studio.cmd`**.

Le lanceur crée l’environnement `.venv`, installe les dépendances et démarre la démo si les ressources scientifiques ne sont pas présentes. L’installation initiale peut prendre quelques minutes.

Attendez le message `Uvicorn running on http://127.0.0.1:8000`, puis ouvrez **[http://127.0.0.1:8000](http://127.0.0.1:8000/)** dans votre navigateur.

**Gardez le terminal ouvert.** Pour arrêter le serveur, appuyez sur **Ctrl+C** dans ce terminal ; confirmez l’arrêt si Windows le demande. Pour relancer la démo, ouvrez de nouveau `Lancer_Studio.cmd`.

### Linux ou macOS

Dans un terminal :

```sh
git clone https://github.com/MamadyIA/AdaptiveGraphRAG-Studio.git
cd AdaptiveGraphRAG-Studio
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run_dashboard.py --public
```

Attendez le démarrage du serveur, puis ouvrez **[http://127.0.0.1:8000](http://127.0.0.1:8000/)**. Gardez le terminal ouvert et utilisez **Ctrl+C** pour arrêter le serveur.

Aux lancements suivants, depuis le dossier du projet :

```sh
.venv/bin/python run_dashboard.py --public
```

### Que peut-on essayer ?

1. Sur la page d’accueil, lancez la question d’exemple ou saisissez votre question sur le corpus fictif.
2. Comparez les passages trouvés par la recherche lexicale et la propagation PageRank sur le graphe.
3. Consultez **[l’analyse du réseau](http://127.0.0.1:8000/network-analysis)** : mesures topologiques et figures versionnées.

La démo illustre la récupération de passages. La génération de réponses par un LLM et les fonctions scientifiques avancées demandent des ressources supplémentaires, décrites plus bas.

### Si le démarrage bloque

| Problème | Solution |
| --- | --- |
| `python` est introuvable ou ouvre le Microsoft Store | Installez Python avec **Add python.exe to PATH**, rouvrez le terminal et vérifiez `python --version`. |
| `git` est introuvable | Installez Git ou utilisez **Code → Download ZIP** sur GitHub, puis extrayez le dossier. |
| `venv` ou `ensurepip` est absent sous Linux | Installez le paquet `venv` de votre distribution. Sur Debian/Ubuntu : `sudo apt install python3-venv`. Reprenez ensuite l’installation. |
| L’installation des dépendances échoue | Vérifiez Internet et votre version de Python. Relancez `Lancer_Studio.cmd` sous Windows, ou la commande d’installation de `requirements.txt` sous Linux/macOS. |
| Le navigateur affiche « connexion refusée » | Attendez le démarrage du serveur, gardez le terminal ouvert et utilisez `http://127.0.0.1:8000/`. Si le serveur s’est arrêté, l’erreur est affichée dans le terminal. |
| Le port 8000 est déjà utilisé | Arrêtez l’ancien serveur avec **Ctrl+C** dans son terminal, puis relancez le projet. |
| Un menu apparaît au lieu de la démo | Le lanceur a détecté l’archive scientifique. Choisissez **1** pour l’espace scientifique, ou lancez explicitement la démo avec la commande ci-dessous. |

Pour lancer explicitement la démo sous Windows, une fois `.venv` préparé :

```powershell
.\.venv\Scripts\python.exe run_dashboard.py --public
```

Toutes les commandes se lancent **depuis le dossier du projet**, celui qui contient `README.md` et `requirements.txt`. Elles utilisent directement le Python de `.venv` : aucune activation PowerShell n’est nécessaire.

## Accéder au Studio scientifique — facultatif

**Un clone seul ne contient pas les corpus de recherche, les bases Graph Lab ou les modèles.** Le code, la démo fictive, les rapports et des résultats agrégés sont versionnés. Demandez les ressources qualifiées au responsable du projet pour accéder aux autres fonctions.

Pour démarrer le tableau de bord scientifique, créez le dossier `data/` s’il n’existe pas et placez-y l’archive originale **sans l’extraire** :

```text
AdaptiveGraphRAG-Studio/
├── data/
│   └── AdaptiveGraphRAG_Studio_Resources.zip
├── Lancer_Studio.cmd
├── run_dashboard.py
└── README.md
```

Après l’installation des dépendances décrite plus haut, vérifiez l’archive puis lancez le menu.

**Windows — PowerShell :**

```powershell
.\.venv\Scripts\python.exe verify_data.py
.\Lancer_Studio.cmd
```

**Linux ou macOS :**

```sh
.venv/bin/python verify_data.py
.venv/bin/python studio_launcher.py
```

Si la vérification échoue, contrôlez le nom, l’emplacement et la version de l’archive avec le responsable du projet. Une archive différente ou modifiée est refusée.

Choisissez **1 — Espace scientifique**, puis ouvrez **[http://127.0.0.1:8000/overview](http://127.0.0.1:8000/overview)**. Le parcours réunit l’article de référence, les architectures, les réseaux, les résultats et les démonstrations. Appuyez sur **Entrée dans le terminal** pour arrêter le service et revenir au menu, puis choisissez **0** pour quitter.

L’archive principale ne suffit pas à toutes les fonctions :

| Fonction | Ressources supplémentaires |
| --- | --- |
| Exploration et comparaison G0–G5 | Dossiers qualifiés `data/graph_lab_v1/` et `data/graph_lab_spacy_v1/`. [Guide Graph Lab](docs/GRAPH_LAB_V1.md) |
| Rejeu D3 question par question et filtres appariés | Export qualifié `docs/qualification/AGR-D3-FINAL/results/question_results.json`. [Guide D3](docs/qualification/AGR-D3-FINAL/DEMONSTRATION.md) |
| Exécution expérimentale V2/G5 | Archives scellées de recherche sous `qualification_local/`. [Préparation V2](docs/DEMO_V2_LANCEMENT.md) |
| Récupération réelle sur CPU, choix **2** du menu | Environnement `.venv_live`, modèles BGE, spaCy et tokenizer Qwen. [Guide du mode direct](docs/history/README_PHASE7.md) · [Dépendances](requirements-live.txt) |
| Génération locale | Qwen GGUF et llama.cpp ; facultatifs pour consulter les résultats archivés. |

Le lanceur exécute un seul service à la fois et vérifie que les ports 8000–8003 et 8080 sont libres. Les autres choix servent à l’évaluation humaine et à son administration ; ils ne sont pas nécessaires pour découvrir le projet. Les services restent sur votre poste, à l’adresse `127.0.0.1`.

## Comprendre les expériences

Le routeur **D2** choisit de conserver la recherche vectorielle, de reclasser les passages ou d’explorer le graphe avec Personalized PageRank. Les passages sont dédupliqués et sélectionnés dans un budget contextuel avant la génération.

**V2 et D3** étudient l’exploration du graphe et l’intégration de passages supplémentaires. Leurs périmètres d’évaluation sont distincts : la campagne de récupération D3 comporte 46 questions et 368 observations, tandis que son pilote de génération comparative porte sur un seul cas apparié.

Quelques résultats de la campagne finale **D2** :

| Indicateur | Résultat archivé |
| --- | ---: |
| Questions / configurations | 80 / 6 |
| Observations / générations distinctes | 480 / 343 |
| Nœuds / arêtes du multigraphe | 108 399 / 282 293 |
| Tokens totaux moyens — Vector RAG / D2 | 4 103,7 / 3 611,5 |
| Réduction des tokens de D2 par rapport à Vector RAG | 11,99 % |
| ROUGE-L — Vector RAG / D2 | 20,41 % / 19,94 % |

Ces résultats décrivent le protocole archivé avec Qwen 7B et n’établissent pas une supériorité générale de D2. Les liens syntaxiques sont des relations candidates ; le recouvrement lexical des preuves est un indicateur local. Le mode direct Qwen 1.5B ne reproduit pas la campagne Qwen 7B. L’évaluation humaine indépendante reste non réalisée et aucune validation clinique n’est revendiquée.

- [Parcours de présentation du Studio](docs/qualification/AGR-STUDIO-OVERVIEW-001/GUIDE.md)
- [Rapport scientifique V2](docs/DEMO_V2_RAPPORT_SCIENTIFIQUE.md) et [rapport D3](docs/qualification/AGR-D3-FINAL/RAPPORT.md)
- [Article et benchmark de référence — GraphRAG-Bench](https://github.com/GraphRAG-Bench/GraphRAG-Benchmark)
- [Journal des changements](CHANGELOG.md) et [rapports de qualification](docs/qualification/)

## Repères pour développer

| Chemin | Rôle |
| --- | --- |
| `Lancer_Studio.cmd`, `studio_launcher.py`, `run_dashboard.py` | Préparation Windows et lancement local |
| `dashboard_app/`, `studio_ui/` | Démo publique, tableau de bord et parcours scientifique |
| `rag_engine/`, `backend/` | Moteur RAG, ressources et API de rejeu |
| `graph_lab_app/`, `graph_explorer_app/`, `network_analysis_app/` | Exploration et analyse des graphes |
| `demo_v2/`, `demo_d3/`, `research_sources/v2/` | Expériences et sources de recherche |
| `playground_app/`, `scientific_report_app/`, `live_app/` | Rejeu, rapport interactif et mode direct |
| `eval_app/`, `human_analysis_app/` | Collecte et analyse des évaluations |
| `tests/`, `docs/` | Tests, guides et provenance |

Pour **vérifier la démo publique**, depuis PowerShell après la préparation de `.venv` :

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q tests/test_public_dashboard.py
```

Sous Linux/macOS, remplacez `.\.venv\Scripts\python.exe` par `.venv/bin/python`.

Pour la suite complète, installez aussi les ressources scientifiques nécessaires, puis lancez dans PowerShell :

```powershell
$env:STUDIO_RESOURCES = (Resolve-Path 'data/AdaptiveGraphRAG_Studio_Resources.zip').Path
.\.venv\Scripts\python.exe -m pytest -q tests --tb=short
```

Ne modifiez pas les exports sous `network_analysis_app/resultats/` : leurs empreintes sont vérifiées au chargement. Les guides sous [`docs/history/`](docs/history/) décrivent les anciennes phases ; utilisez les commandes de ce README pour la version actuelle.

Conservez les corpus de recherche, modèles, bases SQLite et exports privés sur les postes autorisés, dans les dossiers exclus de Git. La collecte humaine réelle nécessite le protocole et les consentements prévus. [Protocole de collecte](docs/history/README_PHASE6.md)
