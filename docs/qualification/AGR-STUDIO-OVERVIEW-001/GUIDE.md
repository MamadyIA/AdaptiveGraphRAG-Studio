# Présenter AdaptiveGraphRAG Studio en 12 minutes

Lancer le mode 1 dans `Lancer_Studio.cmd`. Le navigateur ouvre [Vue d’ensemble](http://127.0.0.1:8000/overview). Utiliser **Mode présentation** pour passer en plein écran. Les boutons **Précédent** et **Suivant**, les flèches gauche et droite et les touches Page précédente et Page suivante parcourent les sept sections. Échap permet de revenir à la navigation du Studio.

| Temps | Section | À montrer |
| --- | --- | --- |
| 0:00–1:00 | Accueil | Poser la question de recherche. Montrer les trois stratégies D3, les 4 319 passages et la cohorte de 46 questions. |
| 1:00–2:15 | Article | Expliquer pourquoi la recherche vectorielle suffit souvent et pourquoi des indices distribués peuvent justifier un graphe. Séparer l’article ICLR de notre expérience. |
| 2:15–5:00 | Architectures | Choisir C, D1, D2, V2 puis D3. Ouvrir les blocs d’évaluation et de protection, puis la méthodologie, pour présenter les corpus, la segmentation et les 347 questions de validation du classificateur. |
| 5:00–6:30 | Réseaux | Suivre la construction de G0 à G4 et la branche G5 issue de G1. Faire un pas de PPR, changer le point de départ et ouvrir le voisinage documentaire. |
| 6:30–8:30 | Résultats | Comparer les cinq bras principaux, puis afficher les huit bras et les ablations. Filtrer le corpus médical ou ouvrir le nuage couverture–tokens. Les routes D2 et D3 coïncident et l’écart lexical moyen vaut environ 0,036 point. |
| 8:30–11:00 | Démonstration | Garder **Résultats archivés** et **G1**. Rejouer le cas avec complément. Suivre la branche surlignée, ouvrir le chemin CNB → passage 375 et montrer le budget de 4 012 sur 4 096 tokens. Passer à un cas Vector RAG ou au cas GraphRAG sans admission. |
| 11:00–12:00 | Conclusion | Résumer la protection du contexte, les limites lexicales et la portée d’une seule comparaison de génération. |

## Cas à portée de main

| Cas | Ce qu’il permet d’expliquer |
| --- | --- |
| `c74dc2cb1d320ca1` | Le routeur conserve la récupération vectorielle. |
| `57493cae08c89c00` | Le cross-encoder reclasse des candidats. Le contexte présenté provient du rejeu historique. |
| `6ec3c54e37e5f2a7` | G1 archive l’arête de mention **CNB → passage 375**. G5 archive une provenance depuis **core needle biopsy** pour le même complément accepté. |
| `4f7c7661137e208f` | PPR propose des passages, puis les règles de protection rejettent les compléments évalués. |

Le rejeu est le parcours prévu pour respecter le temps de présentation. Le mode **Exécution réelle** accepte une question en anglais et garde la génération facultative décochée. L’inférence CPU peut prendre plusieurs minutes avec la génération activée.
