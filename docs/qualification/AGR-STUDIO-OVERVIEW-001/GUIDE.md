# Présenter AdaptiveGraphRAG Studio en 12 minutes

Lancer le mode 1 dans `Lancer_Studio.cmd`. Le navigateur ouvre [Vue d’ensemble](http://127.0.0.1:8000/overview). Utiliser **Mode présentation** pour passer en plein écran. Les boutons **Précédent** et **Suivant**, les flèches gauche et droite et les touches Page précédente et Page suivante parcourent les sept sections. Échap permet de revenir à la navigation du Studio.

| Temps | Section | À montrer |
| --- | --- | --- |
| 0:00–1:00 | Vue d’ensemble | Poser la question de recherche. Montrer les trois stratégies D3, les 4 319 passages et la cohorte de 46 questions. |
| 1:00–2:15 | Article de référence | Expliquer pourquoi la recherche vectorielle suffit souvent et pourquoi des indices distribués peuvent justifier un graphe. Séparer l’article ICLR de notre expérience. |
| 2:15–5:00 | Notre architecture D3 | Suivre C, D1, D2, V2 puis D3. Cliquer sur les risques D2, les cibles D3 et la protection. Ouvrir la méthodologie pour présenter les corpus, la segmentation et les 347 questions de validation du classificateur. |
| 5:00–6:30 | Réseaux complexes | Sélectionner G1 puis G5. Chercher CNB, zoomer et ouvrir un passage ou une relation. Si le temps le permet, faire un pas de PPR dans l’exemple fictif. |
| 6:30–8:30 | Résultats expérimentaux | Comparer les cinq bras principaux, puis afficher les huit bras et les ablations. Filtrer le corpus médical ou ouvrir le nuage de compromis couverture–tokens. Les routes D2 et D3 coïncident, l’écart lexical moyen vaut environ 0,036 point. |
| 8:30–11:00 | Démonstration interactive | Garder **Résultats archivés** et **G1**. Rejouer le cas avec complément, ouvrir le chemin CNB → passage 375 et montrer la pertinence, la nouveauté et le budget de 4 012 sur 4 096 tokens. Passer à un cas Vector RAG ou au cas GraphRAG sans admission. |
| 11:00–12:00 | Conclusion | Résumer la protection du contexte, les limites lexicales et la portée d’une seule comparaison de génération. |

## Cas à portée de main

| Cas | Ce qu’il permet d’expliquer |
| --- | --- |
| `c74dc2cb1d320ca1` | Le routeur conserve la récupération vectorielle. |
| `57493cae08c89c00` | Le cross-encoder reclasse des candidats. Le contexte présenté provient du rejeu historique. |
| `6ec3c54e37e5f2a7` | G1 archive l’arête de mention **CNB → passage 375**. G5 archive une provenance depuis **core needle biopsy** pour le même complément accepté. |
| `4f7c7661137e208f` | PPR propose des passages, puis les règles de protection rejettent les compléments évalués. |

Le rejeu est le parcours prévu pour respecter le temps de présentation. Le mode **Exécution réelle** accepte une question en anglais et garde la génération facultative décochée. L’inférence CPU peut prendre plusieurs minutes avec la génération activée.
