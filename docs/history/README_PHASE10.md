# Phase 10 — Rapport scientifique interactif

Projet du module Réseaux complexes (Master 2 IA). Le rapport est intégré au dashboard existant, et non un mémoire. Il comporte six sections conçues pour une impression sur six pages A4. Le rapport cite l'article fourni (Xiang et al., ICLR 2026) et quatre références complémentaires.

## Installation Windows

Prérequis : phases 1 à 9 déjà installées, notamment le dossier `network_analysis_app/resultats/` et le bundle `data/AdaptiveGraphRAG_Studio_Resources.zip`. Arrêter Studio avant l'installation. Depuis la racine du projet :

```powershell
$zip = "$HOME\Downloads\AdaptiveGraphRAG_Studio_Phase10.zip"
Expand-Archive -LiteralPath $zip -DestinationPath $PWD.Path -Force
Test-Path .\scientific_report_app\web\index.html
```

Démarrer avec `Lancer_Studio.cmd` (choix dashboard), ou `.\.venv\Scripts\python.exe run_dashboard.py`. Ouvrir http://127.0.0.1:8000/scientific-report ou l'onglet « Rapport scientifique ».

Aucun paquet supplémentaire, aucun modèle, aucun GPU. Le rapport fonctionne à partir des résultats archivés. Les liens bibliographiques nécessitent Internet seulement si on veut consulter les publications.

## Utilisation

- Sommaire à gauche : six sections, navigation directe.
- Section 2 : comparer PageRank et PPR sur le domaine littéraire/médical.
- Section 3 : basculer Accuracy / Macro-F1, visualiser les routes D2.
- Section 4 : sélectionner le domaine du graphe et la cible des suppressions (tous les nœuds/entités seules).
- Section 5 : sélectionner le domaine, la catégorie de question et la métrique ; les tableaux et intervalles de confiance se recalculent sur le même sous-échantillon. Les données des graphiques sont les véritables agrégats locaux ; un survol, un clic ou le focus clavier donne les valeurs détaillées.
- Bouton « Imprimer / PDF » : l'impression rétablit le périmètre global et les graphiques de référence ; les sélections de lecture sont restaurées ensuite. Format A4, échelle 100 %, sans en-têtes ni pieds de page ajoutés par le navigateur. Six pages vérifiées avec Chromium ; les réglages et polices d'autres navigateurs peuvent changer la pagination.

## Données et confidentialité

`GET /api/scientific-report` renvoie les agrégats des API scientifiques, les distributions de degrés et les mesures topologiques vérifiées par le manifeste de la phase 9. Le rapport réutilise `GET /api/dashboard/scope` pour les filtres. Il n'expose aucune question individuelle, aucun identifiant des dossiers anonymisés, aucune correspondance ni réponse privée. L'espace évaluateur reste inchangé. Le dashboard est toujours destiné à un usage local par le responsable de l'étude.

L'économie de tokens concerne les observations originales Qwen 7B ; la démonstration locale Qwen 1.5B est distincte. Le recouvrement lexical n'est pas le rappel sémantique officiel du benchmark. L'accord humain indépendant n'a pas été collecté dans cette campagne ; il n'est pas présenté comme acquis. Les graphiques de robustesse décrivent la connectivité, pas la qualité des réponses après perturbation. La section imprimée ne prétend ni à une équivalence statistique ni à une structure scale-free.

## Fichiers remplacés et tests

Cinq fichiers d'intégration sont remplacés : `dashboard_app/server.py`, les `web/index.html` de dashboard, Playground, Graph Explorer et Analyse du réseau. Les quatre pages de navigation reçoivent le lien vers le rapport. Les fichiers des ressources, du moteur et des évaluations ne sont pas modifiés. Sauvegarder les changements locaux éventuels avant d'extraire le ZIP.

Tests de lecture des agrégats, confidentialité, en-têtes HTTP, routes et non-régression ciblée : 48 tests réussis sous Linux. Le test Chromium utilise les réponses réelles du TestClient de FastAPI, fournies via un transport fetch simulé, car la navigation réseau est bloquée dans l'environnement de construction. Interactions, mobile, impression et restauration de sélection vérifiées. La connexion du navigateur au serveur Windows doit être confirmée localement. Aucune qualification cumulative complète des modules non concernés n'est revendiquée.

Tests reproductibles (facultatifs, si pytest est déjà installé) :

```powershell
$env:STUDIO_RESOURCES = "$PWD\data\AdaptiveGraphRAG_Studio_Resources.zip"
.\.venv\Scripts\python.exe -m pytest tests/test_scientific_report.py -q
```
