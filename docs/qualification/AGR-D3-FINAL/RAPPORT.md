# AGR-D3-FINAL — Routage D2 et intégration protégée

## Question expérimentale

Pour quelles questions le graphe apporte-t-il des passages utiles lorsque le système dispose déjà d’une récupération vectorielle et d’un budget adaptatif ? Xiang et al. étudient cette question sur GraphRAG-Bench en faisant varier la difficulté des tâches et les méthodes de récupération. D3 teste une hypothèse locale plus étroite. Une exploration PPR conditionnelle peut-elle enrichir le contexte en protégeant les passages prioritaires et les cibles déjà couvertes ? L’expérience porte sur deux corpus anglophones du Studio. [Xiang et al., ICLR 2026](https://proceedings.iclr.cc/paper_files/paper/2026/hash/6c9e01d6cefbbf4cdd265032550e767f-Abstract-Conference.html)

## Méthode

D3 réemploie le classificateur, le top 10 FAISS, les six signaux D2 et la matrice de décision D2. La similarité maximale, l’écart entre les rangs 1 et 5, la couverture des termes et des entités, la confiance de classification et la redondance sont calculés à partir de la récupération initiale et du contexte rendu. Les cibles de V2 sont extraites de la question seule. Une mention cible absente ajoute un signal d’ancrage insuffisant. Des cibles fiables couvertes dans des passages disjoints peuvent déclencher le graphe pour le raisonnement et la synthèse. La couverture relationnelle demeure indéterminée dans le contexte vectoriel et laisse le routeur D2 s’exprimer.

Le PageRank personnalisé utilise les graines vectorielles et les entités de D2. G1 vient de l’archive originale de recherche. G5 utilise la base enrichie vérifiée et les mêmes identifiants de passages, avec la même diffusion PPR. Pour chacun des dix candidats PPR, D3 vérifie la présence d’un chemin attesté, l’ancrage dans le passage candidat, la nouveauté par rapport au contexte rendu et la pertinence par produit scalaire avec la requête BGE. Les seuils de pertinence, nouveauté et marge de remplacement reprennent les valeurs préspécifiées de V2, soit 0,55, 0,90 et 0,025.

L’intégration tente d’abord un ajout, dans la limite de deux compléments. Si le prompt dépasse la capacité, elle peut remplacer un passage après les cinq premiers blocs rendus, sous réserve de la marge de pertinence et de la conservation des cibles couvertes. Une cible relationnelle fiable de couverture indéterminée interdit le remplacement, tout en laissant possible un ajout. Après chaque modification, le tokenizer recompte le prompt entier et le plan vérifie que tous les passages proposés sont effectivement rendus. Les budgets D2 restent de 2 048, 3 072 ou 4 096 tokens, avec l’extension factuelle à 3 072 pour le reranking. La génération optionnelle passe par un seul appel local.

## Protocole comparatif

La cohorte comprend les 46 alias d’évaluation V2 parmi les 80 questions historiques D2, hors réservations de relecture. Elle comporte 23 questions par domaine et 5 à 6 par combinaison domaine–catégorie. Le [protocole figé](FROZEN_PARAMETERS.json) précède les mesures. Les trois baselines utilisent un plafond de 4 096 tokens. D3 et D2 partagent les budgets adaptatifs. Les bras croisés reprennent la route D3 et font varier l’intégration et le graphe de manière factorielle. La fusion D2 à route D3 permet aussi de distinguer un changement de route de l’effet de l’intégration.

Le recouvrement lexical des contextes rendus est la moyenne par question de la meilleure couverture en mots de chaque unité de référence par un passage, après retrait des mots vides. La présence du document attendu et son rang réciproque utilisent également les passages rendus. Le nombre de passages changés porte sur l’ordre ou l’ensemble des identifiants. Le calcul des métriques utilise la référence après la récupération. Les traces documentent les modèles demandés par bras, les couples rerankés, les appels PPR, les tokens et les motifs de décision.

Les métriques lexicales sont des proxys. La présence d’une chaîne d’entité indique une couverture textuelle et les relations des graphes sont des candidats syntaxiques. La portée du protocole se limite aux mesures lexicales et opérationnelles.

## Résultats de récupération

Les 368 observations appariées couvrent huit bras et 46 questions. Les ordres rendus des quatre bras historiques concordent avec le lot scellé sur 46 cas sur 46 pour chacun d’eux. Le cross-encoder a pris **147,44 s** sur le pilote de recalcul à froid d’une question. Sur la cohorte, les contextes de ce même modèle et de la même révision ont été rejoués depuis l’archive scellée, puis leur rendu et leurs métriques ont été vérifiés. Les latences couvrent les bras et les questions effectivement recalculés. En cas de partage d’un embedding, son coût mesuré est réattribué au bras. Le chargement des graphes et index est mesuré à part. [Résumé de récupération](results/retrieval_summary.json) · [Contrôles d’intégrité et pilote](results/checks.json)

| Bras | Recouvrement rendu | Document attendu | Rang réciproque moyen | Tokens de prompt moyens | Latence médiane recalculée |
| --- | ---: | ---: | ---: | ---: | ---: |
| Vector RAG | 70,32 % | 44/46 | 0,946 | 3 905,0 | 1,08 s (46) |
| Reranking | 70,68 % | 45/46 | 0,951 | 3 925,0 | Indisponible sur la cohorte |
| GraphRAG G1 | 70,56 % | 44/46 | 0,946 | 3 911,8 | 1,61 s (46) |
| D2 G1 | 69,80 % | 45/46 | 0,951 | 3 353,5 | 1,95 s (26) |
| D3 G1 | 69,83 % | 45/46 | 0,951 | 3 347,7 | 2,96 s (26) |

D2 et D3 ont sélectionné les mêmes routes sur les 46 questions, avec 6 Vector RAG, 20 Reranking et 20 GraphRAG. D3 a relevé un signal complémentaire sur 12 questions. Par rapport à D2, D3 a modifié l’ordre du contexte sur 20 questions et son ensemble de passages sur 16. Le recouvrement moyen varie de **+0,036 point** avec une amélioration, une baisse et 44 égalités. Le prompt moyen varie de **−5,72 tokens**. Le document attendu figure dans 45 contextes pour les deux systèmes.

À routage fixé, l’intégration protégée modifie les mêmes 16 ensembles de passages sur les 20 routes GraphRAG avec G1 et G5. Pour chaque graphe, l’écart lexical de la protection est de +0,083 point sur ces 20 cas. Avec la fusion D2, le passage de G1 à G5 modifie 7 ordres et 1 ensemble, pour un recouvrement rendu identique. Avec la protection D3, les 20 contextes rendus sont identiques entre G1 et G5. Ces observations attribuent l’écart D2–D3 à l’intégration dans cette cohorte.

Sur 200 candidats examinés par graphe, 169 étaient déjà dans le classement vectoriel, 15 avaient une pertinence sous le seuil, 3 manquaient d’ancrage attesté et 3 étaient des quasi-doublons. G1 a également rejeté 2 candidats sans cible ni ancre nouvelle et 7 sur la marge de remplacement. G5 en a rejeté respectivement 1 et 8. Chaque graphe a accepté le même ajout sur le cas `6ec3c54e37e5f2a7`. Les 40 contextes protégés ont conservé leur préfixe, leurs cibles textuellement couvertes et leur budget.

Les appels logiques par bras sont de 46 embeddings. D2 et D3 emploient chacun 46 classifications, 20 passages par la branche reranking et 20 calculs PPR. Les appels physiques de la campagne principale totalisent 230 classifications, 46 embeddings mutualisés, 146 calculs PPR et 0 appels au cross-encoder ou au LLM. Le pilote de recalcul et la génération sont comptabilisés séparément. Le recouvrement sur le top 10 est disponible lorsque le classement brut a été recalculé. Pour les contextes rejoués, seul l’ordre rendu est disponible.

## Pilote de génération locale

Les cinq configurations ont généré une réponse pour le même cas `4f7c7661137e208f`, avec Qwen2.5-1.5B-Instruct GGUF Q4_K_M, un appel par bras et un plafond de 128 tokens. Les cinq réponses ont pris environ 17 minutes de calcul cumulé. Le coût CPU a limité l’export comparatif à ce premier cas complet sur les huit prévus. Une requête suivante a été interrompue pendant la lecture du prompt. Les scores et durées ci-dessous décrivent ce seul cas. [Résultats de génération](results/generation_results.json) · [Résumé et cohorte prévue](results/generation_summary.json)

| Bras | Tokens entrée | Tokens sortie | Tokens totaux | Durée mesurée | ROUGE-L |
| --- | ---: | ---: | ---: | ---: | ---: |
| Vector RAG | 3 863 | 128 | 3 991 | 225,3 s | 21,62 % |
| Reranking | 3 872 | 86 | 3 958 | 227,6 s | 26,97 % |
| GraphRAG G1 | 3 867 | 128 | 3 995 | 210,8 s | 19,47 % |
| D2 G1 | 3 867 | 128 | 3 995 | 200,1 s | 19,47 % |
| D3 G1 | 3 863 | 128 | 3 991 | 159,0 s | 21,62 % |

Le tokenizer GGUF a confirmé les comptes d’entrée des cinq prompts. Vector RAG et D3 ont fourni des prompts identiques et produit la même réponse sur ce cas. GraphRAG G1 et D2 ont également formé une paire aux prompts et réponses identiques. Les écarts de durée pour des entrées identiques illustrent la variabilité de la mesure sur le poste.

## Conclusion

Dans cette cohorte, D3 conserve la stratégie D2 et change surtout la composition des contextes GraphRAG. Le contrôle factoriel situe cet effet dans l’intégration protégée. L’écart lexical moyen est faible et les observations du pilote de génération restent propres à une seule synthèse. La campagne établit la faisabilité de la protection et son coût opérationnel sur les ressources du Studio.
