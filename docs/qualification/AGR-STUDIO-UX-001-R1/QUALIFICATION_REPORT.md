# MISSION_PARTIALLY_QUALIFIED

| Périmètre | État |
|---|---|
| Consolidation de l’interface | Qualifiée sur les parcours testés, sous réserve de la décision D01 pour toute exposition publique |
| Provenance scientifique G1–G5 | Vérifiée pour les ressources locales et agrégats étudiés |
| Inférence réelle CPU | `NOT_QUALIFIED` |

La branche examinée est `experiment/graph-lab-v1` à partir de `fbbff6568cd2ce0930431f139d0f5e8ddec32261`. L’arbre de travail était propre au départ. Il contient désormais les modifications locales R1. Les références Git n’ont pas changé pendant la mission.

Les tableaux historiques, la topologie et le rapport A4 restent cohérents avec les 22 réponses de référence. L’accueil présente la campagne Qwen 7B, les résultats comparés et le pipeline D2, avec une validation du classifieur séparée. Graph Lab vérifie la base source de G5 et permet l’export filtré des mesures authentifiées. Les résultats de campagne restent à lire comme un compromis entre coûts et métriques observées.

Les 111 tests Python sont passés. Playwright a contrôlé les trois tailles demandées. Les 15 scénarios axe-core ont donné zéro violation automatisée. Les six pages A4 conservent le texte extrait de la référence. Accueil à froid 4428 → 936 ms. Graph Lab à froid 2394 → 1784 ms, à chaud 366 → 262 ms.

Mode direct. Le contrôle de disponibilité des modèles et du service a réussi après l’essai. Mémoire physique alors disponible de 1021,0 Mio, pour un fichier de poids maximal de 1065,6 Mio. Lors de l’essai réel, le client a dépassé son délai HTTP alors que le processus de recherche restait en cours de démarrage. Le processus de cet essai a été arrêté avant de reprendre la qualification. Dernier stade du processus `integrity`, relevé après 428,5 s. L’application a ensuite arrêté le service du test. La requête n’a livré ni routage, ni passages, ni temps de génération. L’inférence Qwen 1.5B relève d’une démonstration distincte de la campagne Qwen 7B.

La décision sur la visibilité et la redistribution des médias D01 reste au propriétaire. L’archive locale ne doit être partagée qu’avec les personnes autorisées à consulter ses preuves. Les checksums, résultats bruts, scripts, fichiers modifiés et diff consolidé sont fournis avec le dossier. [Matrice](MATRICE_RESOLUTION.md) · [Confidentialité](CONFIDENTIALITY_REPORT.md) · [Intégrité](SCIENTIFIC_INTEGRITY_REPORT.md) · [Reproduction et retour arrière](REPRODUCTION.md)
