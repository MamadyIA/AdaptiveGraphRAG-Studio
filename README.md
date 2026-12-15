# AdaptiveGraphRAG Studio

Projet du module Réseaux complexes du Master 2 Intelligence artificielle. AdaptiveGraphRAG étudie quand passer de la recherche vectorielle au reclassement ou à la propagation sur un graphe, sous contrainte de budget contextuel.

## Essayer la démonstration publique

Sous Windows, ouvrir `Lancer_Studio.cmd`. Le script prépare l'environnement Python si besoin et lance la démonstration en l'absence de l'archive de recherche.

Sous Linux ou macOS, exécuter les commandes suivantes depuis la racine du projet.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run_dashboard.py --public
```

Ouvrir ensuite [la démonstration locale](http://127.0.0.1:8000/). Elle compare la recherche lexicale et la propagation PageRank sur un [corpus fictif](dashboard_app/demo_data/AdaptiveGraphRAG_Studio_Demo.zip). [L'analyse du réseau](http://127.0.0.1:8000/network-analysis) présente les résultats topologiques versionnés. Le Studio scientifique complet utilise les ressources locales décrites ci-dessous.

## Parcourir le code

| Fonction | Point d’entrée et modules |
| --- | --- |
| Démarrer le Studio local | `Lancer_Studio.cmd` ou `studio_launcher.py` sur Windows. `run_dashboard.py` démarre le service scientifique. |
| Parcours scientifique | `dashboard_app/server.py` installe les API et les pages. `dashboard_app/overview.py` et `dashboard_app/web/overview.*` implémentent `/overview`. `studio_ui/` couvre la navigation et le mode présentation. |
| D2 | `live_app/policy.py` et `rag_engine/frozen_core.py` implémentent le routage historique. `live_app/server.py` sert le mode CPU séparé. |
| V2 | `demo_v2/` sert le rejeu et l’exécution CPU autorisée. `rag_engine/et25.py`, `information_gap.py`, `network_exploration.py`, `protected_integration.py` et `integration_execution.py` implémentent la récupération et l’intégration étudiées. Les modules V2 effectivement chargés depuis l’archive scellée sont consultables dans `research_sources/v2/`. |
| D3 | `demo_d3/policy.py`, `graph.py` et `protocol.py` combinent les signaux D2, le graphe PPR et la protection du contexte. `demo_d3/routes.py` sert `/d3` et `/api/d3/*`. `evaluate.py` décrit l’évaluation appariée. |
| Réseaux et rapport | `graph_lab_app/`, `graph_explorer_app/`, `network_analysis_app/` et `scientific_report_app/` servent la comparaison G0–G5, les sous-graphes, la topologie et le rapport. `playground_app/` sert le rejeu historique « Tester une question ». |
| Ressources et évaluation | `rag_engine/resources.py` vérifie les ressources. `backend/app/main.py` sert le rejeu. `eval_app/`, `human_analysis_app/` et `evaluation_admin.py` contiennent les outils de collecte et d’analyse isolés. |
| Validation | `tests/` contient les tests unitaires, d’API et de navigateur. `docs/` contient les guides, la provenance et les rapports scientifiques. |

Les sections principales sont accessibles à `http://127.0.0.1:8000/overview` en mode 1. Le mode 2 lance D2 en direct sur le port 8003. Le **mode présentation** suit les sept sections du parcours. Le **rejeu D3** s’appuie sur des observations archivées. L’exécution réelle charge les ressources locales et propose une génération facultative.

## Lire les résultats

D2, V2 et D3 ont des périmètres expérimentaux distincts. La campagne de récupération D3 comporte 46 questions et 368 observations sur huit bras. Les routes D2 et D3 coïncident sur cette cohorte. Le recouvrement lexical mesure la couverture textuelle. La génération comparative D3 porte sur un seul cas apparié.

- [Rapport D3](docs/qualification/AGR-D3-FINAL/RAPPORT.md)
- [Rapport V2](docs/DEMO_V2_RAPPORT_SCIENTIFIQUE.md)
- [Comparaison G0–G5](docs/GRAPH_LAB_V1.md)
- [Guide de présentation](docs/qualification/AGR-STUDIO-OVERVIEW-001/GUIDE.md)

## Installer et vérifier

L’analyse statique du code est possible depuis le dépôt. La procédure Studio demande Python 3.11 ou ultérieur. Depuis PowerShell, installer les dépendances de développement puis lancer les tests synthétiques.

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
& .\.venv\Scripts\python.exe -m pytest -q tests/test_information_gap.py tests/test_integration_execution.py tests/test_network_exploration.py tests/test_protected_integration.py tests/test_demo_d3.py tests/test_demo_v2.py tests/test_live.py tests/test_et25.py -k 'not test_verified_archive' -p no:cacheprovider
```

Pour lancer le Studio ou les tests scientifiques complets, un utilisateur autorisé fournit séparément les ressources authentifiées.

| Ressource locale | Fonctions concernées |
| --- | --- |
| `data/AdaptiveGraphRAG_Studio_Resources.zip` | Démarrage du dashboard, vérification des corpus et index, rejeu D2, tests avec cas historiques. Placer l’archive originale à cet emplacement sans l’extraire. |
| `data/graph_lab_v1/` et `data/graph_lab_spacy_v1/` | Bases et manifestes Graph Lab, provenance des passages, comparaison G0–G5 et G5 réel. |
| `docs/qualification/AGR-D3-FINAL/results/question_results.json` | Rejeu à l’échelle d’une question et filtres D3. Fournir la version qualifiée dont l’empreinte est vérifiée par `demo_d3/archive.py`. |
| `qualification_local/` | Archive scellée V2 et ressources SCI-002 servant aux exécutions V2 et G5. [Préparation V2](docs/DEMO_V2_LANCEMENT.md) |
| Environnement `.venv_live`, BGE, spaCy et tokenizer Qwen | Récupération en direct. Préparation selon `requirements-live.txt` et [guide du mode CPU](docs/history/README_PHASE7.md). |
| Qwen GGUF et llama.cpp | Génération locale optionnelle. Les dépendances et binaires se préparent séparément. |

Placer les ressources aux emplacements indiqués, lancer `verify_data.py`, puis `Lancer_Studio.cmd` sous Windows ou `studio_launcher.py` sous Linux ou macOS. Les services servent les interfaces sur l’adresse locale `127.0.0.1`. La collecte réelle utilise ses bases d’évaluation réservées et son propre protocole.

Le périmètre de ce dépôt couvre le code, les tests, les rapports et les agrégats retenus pour la revue. Les corpus, archives privées, bases, modèles et sorties confidentielles restent sur les postes autorisés. Les extraits V2 destinés à la revue conservent leur contenu exact. Le worker conserve la vérification de l’archive scellée d’origine.
