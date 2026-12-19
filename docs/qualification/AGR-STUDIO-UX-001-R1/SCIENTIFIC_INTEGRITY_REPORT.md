# Intégrité scientifique R1

Les **26 empreintes** du bundle D2, des ressources Graph Lab, de la topologie et des sources historiques contrôlées restent identiques. Les manifestes du bundle, de G0–G4, de G5 et de la topologie ont été vérifiés avant et après. Le seul changement du relevé de 27 fichiers concerne `dashboard_app/analytics.py`, où les agrégats communs ont été isolés du bootstrap pour la présentation. Le code du moteur `rag_engine/` et sa configuration sont identiques à la référence. L’interface du rapport demande uniquement les intervalles utilisés, avec le même calcul et la même précision. Les tests comparent ces deux lignes à la réponse complète. La préparation du corpus G5 réutilise le calcul d’empreinte existant, sans changement d’extraction, de PPR ni de métriques.

| Ressource | SHA-256 vérifié |
|---|---|
| Bundle historique | `fbb022ba2ad8e5287e5f2da879415bb929ea0051c06ae48502d7328b1a40793a` |
| Base G0–G4 | `65851378c79c53a509c83269cf917595d8f9e2a7849a850718e6a89dbb265753` |
| Base G5 | `22d4d4b4b17a6029bc85d4953ff2ece714db6d0581ec5d6bb768854f8906dd1c` |

Les **22 réponses historiques** ont les mêmes empreintes avant/après. Les contrôles incluent les quinze périmètres statistiques de la campagne, les résumés Graph Lab et G5, le CSV G0–G4, les expériences, la topologie et le rapport scientifique. La campagne de test contient 80 questions, 480 observations et 343 générations distinctes. Les chiffres affichés à l’accueil proviennent de ces observations et de la validation classifieur distincte de 347 questions. Aucune campagne n’a été rejouée à des fins de recalcul scientifique.

La provenance **G1–G5 est qualifiée pour les ressources locales vérifiées**. Le contrôle valide l’identité SHA-256 de la base source, le corpus canonique, les protocoles et les agrégats G1, avec refus des exports G5 en cas de discordance. Ce statut porte sur la provenance et la reproductibilité des agrégats. Il ne valide pas le sens des relations candidates ni une supériorité scientifique de G5.

Les couples `integrity-*.json`, `api-hashes-*.json` et `reference-metrics-*.json` sont conservés dans les preuves locales.
