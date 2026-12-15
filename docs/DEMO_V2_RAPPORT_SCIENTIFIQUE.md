# Rapport scientifique final

## Question étudiée

L’étude cherche à savoir si une exploration locale du réseau apporte des passages complémentaires à un contexte ET25, par comparaison à une recherche directe élargie soumise aux mêmes règles d’admission. V, E et P dissocient la récupération vectorielle, la fusion ET25 et la propagation globale à projection appariée. W et G partagent une décision adaptative. G-noHub retire le terme de pénalisation du degré de G.

## Résultats archivés

Le corpus anglais et G5 restent ceux des études qualifiées. La calibration a utilisé 16 questions déjà exploitées. La comparaison exploratoire a porté sur 46 autres questions historiques, distinctes du développement, du pilote et de la réserve Studio. Les 276 observations et les agrégats affichés dans Studio sont vérifiés à partir des exports scellés de l’étude finale.

| Comparaison | Gains / égalités / pertes sur le proxy lexical rendu | Écart moyen |
| --- | ---: | ---: |
| G contre W, 46 cas | 0 / 46 / 0 | 0,0000 |
| G contre W, 3 explorations autorisées | 0 / 3 / 0 | 0,0000 |
| G-noHub contre G, 46 cas | 0 / 46 / 0 | 0,0000 |
| E contre V, 46 cas | 3 / 37 / 6 | +0,0072 |
| P contre E, 46 cas | 3 / 43 / 0 | +0,0053 |

La décision partagée a autorisé trois explorations, classé 28 cas comme indéterminés, repéré cinq lacunes potentielles sans graine exploitable et signalé dix cas sans lacune détectée. Aucun passage supplémentaire n’a franchi les règles d’admission. Les résultats de G et W sont donc égaux à ceux d’ET25 sur ces 46 cas. Cette observation ne montre pas que leurs candidats ont la même pertinence. P modifie l’ordre sur les 46 cas et la composition du top 10 sur 32. L’effet observé sur le recouvrement lexical du contexte rendu se concentre sur trois cas.

## Lecture réseau et coûts

G5 présente une composante médicale et 20 composantes romanesques, séparées par document. Les degrés médians valent deux et les maxima 684 et 461. Des graines de degré 1, 8 et 11 ont suffi à produire des voisinages de tailles différentes. Sur la graine médicale de degré 11, le parcours a atteint le plafond de 600 incidences. Une mention connecte un passage et une entité. Une relation candidate connecte deux entités. La faible part de relations dans les chemins tracés et l’absence de relation cible détectée limitent toute interprétation sur le raisonnement complexe.

Sur les trois cas autorisés, G a visité 195 états et examiné 903 incidences, pour 49 appels au scoreur. W a présenté 198 lignes au moteur et effectué 148 appels. La différence appariée médiane de latence G moins W est de +78,3 ms dans ce sous-ensemble et environ +0,05 ms sur le lot complet. Les incidences et lignes de fournisseur décrivent des opérations différentes. La suppression de la pénalité de degré modifie certains coûts et candidats, avec le même contexte final sur les cas observés.

## Portée de la démonstration

Le lot historique n’est pas un test indépendant. Les annotations disponibles ne couvrent pas les 46 cas de sorte que Recall@10, MRR et DCG@5 restent indisponibles. Les graphes et traces interactifs illustrent des mécanismes sur un seul cas à la fois. Ils ne sont pas agrégés avec l’étude, et leurs latences dépendent du poste. L’exécution de démonstration conserve l’empreinte du protocole final, les versions des ressources et les contrôles de provenance. Elle ne donne accès ni aux références attendues ni aux questions de la réserve Studio.
