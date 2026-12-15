# Phase 9 — Analyse des réseaux complexes

Projet du module Réseaux complexes, Master 2 IA. Cette extension ne modifie pas le moteur RAG ni les données des expériences antérieures. Elle ajoute un écran au dashboard existant et des résultats topologiques calculés sur les 17 fragments de graphe du bundle original.

## Installation Windows

Arrêter le service 8000 (ou quitter le lanceur), puis depuis la racine du projet :

```powershell
$zip = "$HOME\Downloads\AdaptiveGraphRAG_Studio_Phase9.zip"
Expand-Archive -LiteralPath $zip -DestinationPath $PWD.Path -Force
.\.venv\Scripts\python.exe run_dashboard.py
```

Ou démarrer le dashboard avec `Lancer_Studio.cmd`. Ouvrir http://127.0.0.1:8000/network-analysis. Les fichiers remplacés sont `dashboard_app/server.py` et les trois pages HTML de navigation (dashboard, Playground et Graph Explorer). Sauvegarder les modifications locales éventuelles avant de décompresser. Les bases d'annotations, le lanceur, les modèles et le corpus ne sont pas inclus. Aucun nouveau paquet pour consulter les résultats.

## Reproduire les calculs

```powershell
.\.venv\Scripts\python.exe -m network_analysis_app.analyse_reseaux --resources .\data\AdaptiveGraphRAG_Studio_Resources.zip --out .\topology_results
```

Ce script vérifie les SHA-256, lit uniquement les fragments du graphe, et produit de nouveaux tableaux dans un dossier distinct. `--plots` produit aussi les cinq figures PNG si Matplotlib est installé. Les figures originales sont fournies, donc il n'est pas nécessaire de l'installer. Ne pas écraser `network_analysis_app/resultats/` : le serveur contrôle leurs empreintes avec le manifeste de livraison. Le ZIP de récupération original `AdaptiveGraphRAG_Resultats_Complets.zip` est aussi accepté. Le calcul a pris 16,87 s dans l'environnement Linux de construction ; ce n'est pas une estimation de la durée Windows. Aucun GPU, entraînement ou génération. Les versions utilisées sont inscrites dans `summary.json`. Louvain et le classement d'intermédiarité peuvent varier selon les versions des bibliothèques.

Parité avec le code original (facultative, requiert l'archive Phase 1 d'origine ; construit temporairement le multigraphe NetworkX en mémoire) :

```powershell
.\.venv\Scripts\python.exe -m network_analysis_app.verify_topology --resources .\data\AdaptiveGraphRAG_Studio_Resources.zip --phase1 "$HOME\Downloads\AdaptiveGraphRAG_Studio_Phase1.zip"
```

## Méthodes et résultats à retenir

- Multigraphe orienté : 108 399 nœuds, 282 293 arêtes (274 354 mentions et 7 939 candidats syntaxiques), 241 191 couples orientés distincts, 41 102 arêtes excédentaires dues à la multiplicité, aucune boucle. 21 composantes faiblement connexes et 108 394 composantes fortement connexes, dont les plus grandes ont 2 nœuds.
- Projection simple non orientée : 241 186 arêtes, degré moyen 4,44997, médiane 1, maximum 572, 56,218 % des nœuds de degré 1 ; densité 4,10521e-5 ; 15 480 triangles, clustering moyen 0,047282 (nœuds de degré inférieur à 2 comptés à zéro), transitivité 0,005530 ; assortativité de degré -0,247708. La densité simple est 2m/[n(n-1)], les degrés comptent les voisins distincts, la transitivité est la proportion de triplets connectés fermés. La courbe CCDF P(K>=k) est empirique et ne prouve pas une loi de puissance.
- Couche de mentions : 234 933 liens simples, densité bipartie 234933/(104080*4319) = 0,000522629. Elle conserve les 21 composantes, sans triangles par construction. La couche syntaxique seule contient 9 516 entités incidentes, 6 253 liens simples, 3 330 composantes et 15 triangles. La faible connectivité de cette couche explique l'utilité des liens de mentions pour la propagation. Les relations sont des candidats, non des faits validés. Aucune projection de cooccurrence entité-entité n'est créée artificiellement.
- Domaine littéraire : 97 920 nœuds, 198 223 arêtes simples, degré moyen 4,049 et 20 composantes. Domaine médical : 10 479 nœuds, 42 963 arêtes simples, degré moyen 8,200 et une seule composante. La différence de densité reflète entre autres les tailles et le nombre de documents ; elle ne suffit pas à conclure que le domaine médical est intrinsèquement plus structuré.
- Louvain appliqué séparément à chaque document, résolution 1, graine 42 : 459 communautés locales au total. Modularité locale moyenne pondérée par le nombre d'arêtes de chaque document : 0,581694. Modularité globale de la partition par document : 0,928531 ; elle est élevée en grande partie par construction. Modularité globale de l'union des partitions locales : 0,636428. Ces trois valeurs n'utilisent pas la même partition ni la même échelle, et Louvain n'a pas été optimisé globalement. Aucune interprétation thématique des communautés n'a été validée.
- PageRank et PPR utilisent la matrice originale : mentions dédupliquées bidirectionnelles pondérées 1 et IDF, relations candidates bidirectionnelles pondérées 0,25, alpha 0,85, tolérance 1e-7. La téléportation est uniforme pour PageRank et concentrée sur un unique passage médian du plus grand document de chaque domaine pour le PPR contrôlé. Les deux domaines convergent ; le PPR ne transfère aucune masse à un autre document sans graine. La graine de démonstration n'est pas une requête réelle ; le moteur RAG utilise ses propres graines vectorielles et entités. L'intermédiarité est estimée avec 32 sources dans le plus grand document de chaque domaine, et n'est pas comparable comme classement global.
- Robustesse de la projection simple : suppressions sans recalcul du classement de degré initial, aux fractions 0, 1, 5, 10, 20, 30 %. À égalité, tri par identifiant stable. Dix permutations aléatoires (graines 42 à 51) emboîtées entre fractions. La mesure principale est R = somme_i s_i(s_i-1) / somme_j s_j0(s_j0-1) avec s_i tailles des composantes restantes et s_j0 tailles initiales. La mesure pénalise à la fois la perte des nœuds et la fragmentation. La bande représente un écart-type entre permutations, pas un intervalle de confiance.
- À 5 % de tous les nœuds retirés, attaque ciblée : 0,001783 % des paires initialement connectées restent connectées, contre 85,080 % en aléatoire. Elle retire 4 311 des 4 319 passages. À 30 % des seules entités retirées, 25,383 % contre 50,782 % en aléatoire. La dépendance aux passages est une propriété de cette représentation ; ces résultats ne mesurent pas la qualité du RAG après suppression.

## Fichiers

`network_analysis_app/resultats/` contient le JSON récapitulatif, cinq CSV (topologie, distribution des degrés, communautés, centralités, robustesse) et cinq PNG. Les centralités contiennent des identifiants abrégés par hachage et des codes de documents, pas les textes du corpus ni les correspondances d'évaluation. `manifest.json` vérifie l'intégrité des sorties. Les scripts `analyse_reseaux.py` et `verify_topology.py` sont inclus. `execution.log` et `verification.log` documentent les calculs.

## Limites et perspectives

Les 21 composantes résultent du choix de délimiter les entités par document ; elles ne constituent pas une découverte thématique. Il n'y a pas de preuve de réseau small-world, de loi de puissance ni de robustesse sémantique ; il faudrait définir des modèles nuls adaptés, tester les distances et les distributions, ou réévaluer les réponses après perturbation. Les tests de cette phase ont été effectués sous Linux avec les véritables ressources ; le navigateur utilise un transport simulé avec les véritables réponses API et images. Windows reste à valider. La collecte humaine reste distincte et n'est pas réalisée par cette phase.
