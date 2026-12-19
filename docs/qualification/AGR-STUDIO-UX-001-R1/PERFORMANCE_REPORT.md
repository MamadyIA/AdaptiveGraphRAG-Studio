# Performances

Trois démarrages distincts du service par version, au moyen du lanceur officiel, sur le même poste Windows de 7,3 Gio. Chromium 151.0.7922.34, 1366 × 768, corpus et modèles locaux identiques, même ordre des sept parcours. Chaque démarrage présente un premier chargement et quatre rechargements par écran. Les médianes sont calculées sur trois premiers rendus et douze rechargements par version. Le catalogue G5 bénéficie du chargement préalable du comparateur lors de chaque démarrage. Les autres applications du poste et le cache disque Windows n’ont pas été contrôlés.

| Écran | Premier rendu avant | Premier rendu après | Rendu chaud avant | Rendu chaud après |
|---|---:|---:|---:|---:|
| Accueil | 4428 ms | 936 ms | 490 ms | 272 ms |
| Playground | 326 ms | 171 ms | 224 ms | 178 ms |
| Graph Lab | 2394 ms | 1784 ms | 366 ms | 262 ms |
| Catalogue G5 | 593 ms | 354 ms | 396 ms | 282 ms |
| Explorateur | 779 ms | 470 ms | 404 ms | 349 ms |
| Topologie | 454 ms | 261 ms | 315 ms | 254 ms |
| Rapport | 752 ms | 933 ms | 279 ms | 258 ms |

Le temps de rendu va de la navigation à l’apparition du contenu exploitable. Le critère Graph Lab inclut les résultats G5 dans les deux versions. Plages des premiers rendus de l’accueil de 2546 à 6014 ms avant et de 874 à 1064 ms après. La charge du poste rend les écarts proches ou instables peu concluants.

## Calcul, transport local et chargement

- Le contrôle Python rejoue cinq fois le calcul historique complet et le calcul destiné à l’accueil sur les mêmes observations. Les résultats communs sont identiques. Temps médian de **806,3 ms à 6,0 ms**. Le calcul des intervalles bootstrap est disponible dans l’API historique et évité à l’accueil.
- Le premier essai R1 déplaçait au rapport le coût du cache auparavant rempli par l’accueil. Son premier rendu médian s’élevait alors à 1759 ms. Le rapport calcule maintenant uniquement les deux intervalles qu’il affiche. Le profil Python donne 126,5 ms pour cette projection. Les valeurs d’intervalles contrôlées sont identiques aux lignes de l’API complète. Le premier rendu médian du rapport passe de 752 à 933 ms entre la référence et R1 sur cet ordre de navigation. Le rendu médian à chaud passe de 279 à 258 ms.
- La médiane du temps jusqu’au premier octet, côté navigateur, passe de 1802 ms pour la portée historique à 30 ms pour la réponse d’accueil. Cette mesure locale inclut l’attente serveur. Elle ne sépare pas le transit loopback et la file d’exécution.
- Au rendu exploitable, les tailles médianes des ressources listées par le navigateur sont de 102,3 → 65,8 Kio à l’accueil et de 102,0 → 76,8 Kio dans Graph Lab. Le chargement sélectif réduit les requêtes d’audit et de preuves avant leur consultation. Le contrôle de corpus et les empreintes restent inclus pour G5.

## Mémoire

Mesure Windows après les rechargements de chaque écran, médiane des trois cycles. Serveur en mémoire résidente et Chromium en mémoire privée engagée. Les deux compteurs ne sont pas additionnés.

| Écran | Serveur avant/après | Chromium avant/après |
|---|---:|---:|
| Accueil | 246,1 / 266,4 Mio | 228,5 / 230,8 Mio |
| Playground | 246,4 / 266,6 Mio | 267,5 / 267,0 Mio |
| Graph Lab | 167,2 / 268,7 Mio | 322,0 / 304,0 Mio |
| Catalogue G5 | 124,2 / 269,3 Mio | 339,7 / 328,1 Mio |
| Explorateur | 126,5 / 269,4 Mio | 375,5 / 361,7 Mio |
| Topologie | 126,7 / 269,4 Mio | 393,4 / 384,8 Mio |
| Rapport | 126,9 / 269,8 Mio | 429,3 / 413,1 Mio |

Les résultats bruts se trouvent dans les six fichiers `perf-before-*.json` et `perf-after-*.json`. Le chronométrage Python se trouve dans `cpu-home.json`. Les séries historiques avant R1 restent dans le dossier UX original. Les différences de temps des parcours secondaires sont des observations de série sur ce poste, sans garantie d’amélioration uniforme.
