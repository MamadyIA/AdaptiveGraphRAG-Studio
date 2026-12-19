# Audit initial

Le HEAD observé est `fbbff6568cd2ce0930431f139d0f5e8ddec32261` sur `experiment/graph-lab-v1`, avec un arbre de travail propre et la même référence sur GitHub. La branche stable et le tag v1.0.0 pointent sur `1743d4373ac56d816df27791a93b48162af9cac9`. GitHub signalait le dépôt public lors de la consultation de son API.

Le poste dispose des bases G0–G4 et G5, de l’archive D2 originale, des résultats topologiques et des ressources du mode direct. Les empreintes des manifestes et de l’archive ont été vérifiées avant intervention. Les deux environnements ont passé `pip check`. L’environnement scientifique utilise Python 3.12.6, FastAPI 0.128.2, NumPy 2.5.5, SciPy 1.18.1 et pytest 9.2.0.

La suite héritée a donné **90 réussites et un avertissement** en 221,33 s. Trois démarrages via le lanceur ont fourni trois premiers chargements et douze répétitions en service chaud par écran. À 1366 × 768, les médianes du premier chargement étaient de 4 428 ms pour l’accueil et 2 394 ms pour Graph Lab sur ce poste chargé. Les 22 réponses d’API historiques ont été empreintées. Ces résultats ont été reproduits pour R1, indépendamment des mesures du dossier historique.

Les sources destinées à être modifiées ont été copiées dans `.cache/agr-ux-r1/backup/`. Le code de référence reste disponible dans Git et les preuves initiales dans `.cache/agr-ux-r1/evidence/`.

## Plan de résolution établi après l’audit initial

| Anomalie | Cause observée | Impact | Correction et critère |
|---|---|---|---|
| D01 | Dépôt GitHub public et captures versionnées de parcours fondés sur le corpus | Distribution possible de textes et de relations sous des conditions à établir | Inventorier historique, textes et médias. Réserver les nouvelles preuves à un emplacement ignoré. Soumettre au propriétaire la décision de diffusion |
| D02 | Contrôle des agrégats G1 en JavaScript, sans liaison avec le SHA-256 de la base G0–G4 vérifiée | Une autre base peut présenter les mêmes agrégats | Contrôle serveur sur empreintes calculées, corpus, protocoles et contrôle G1. Refus de G5 en cas d’écart |
| D03 | Le catalogue G5 reprend le total par règle du manifeste quel que soit le filtre. Les filtres secondaires du laboratoire étaient transitoires | Périmètres ambigus et parcours difficiles à reproduire | Comptage exact par domaine et périmètres explicites. URL réutilisables et réinitialisation des filtres |
| D04 | Le CSV historique s’arrête à G4 | Comparaison G5 difficile à vérifier hors interface | Deux exports typés portant les filtres, la provenance et les valeurs manquantes. Compatibilité du CSV historique |
| D05 | L’accueil attend trois réponses et calcule les intervalles bootstrap des vues avancées. Graph Lab précharge catalogue et audit | Délais et charge inutiles au premier affichage | Réponse d’accueil légère, et chargement à l’entrée des sections métier. Conserver les contrôles des fichiers et mesurer les gains |
