# Tests réellement exécutés

| Vérification | Référence | R1 |
|---|---|---|
| pytest avec archive locale | 90 passed, 1 warning in 221.33s (0:03:41) | 111 passed, 1 warning in 182.19s (0:03:02) |
| Parcours Playwright | Captures et tests du dossier UX précédent | 21 combinaisons écran-résolution et parcours fonctionnels vérifiés |
| Rapport imprimé | Six pages dans le PDF versionné | Six pages A4 avec texte extrait identique page par page |
| Rejeu et graphes | 22 réponses de référence empreintées | 22 réponses identiques |

L’avertissement est l’API dépréciée `anyio.abc.BlockingPortal` utilisée par Starlette TestClient. La commande finale n’utilise aucun marqueur d’exclusion ni filtrage de la suite. Les échecs intermédiaires identifiés concernaient le paramétrage d’une assertion de fixture et la gestion d’un retour sans requête HTTP lors d’un saut d’ancre dans le test Playwright. Leurs corrections ont été couvertes par les exécutions finales.

- Provenance, manifeste absent ou malformé, base modifiée, corpus et protocole incompatibles, autre empreinte source avec agrégats G1 identiques, contrôles G1 divergents, remise en état et cache invalidé après écriture.
- CSV filtrés, valeurs manquantes et provenance, continuité G0–G4 en cas de refus G5, schéma public limité aux agrégats, absence d’identifiants réservés.
- Parcours utilisateur via HTTP réel local, filtres d’accueil, de comparaison, de catalogue et d’audit, exports, thème, présentation, clavier, zoom, topologie et impression. Les scénarios navigateur d’indisponibilité simulent la réponse de diagnostic du serveur. Les anomalies de fichiers sont vérifiées séparément en Python avec des fixtures locales.
- Les tests historiques couvrent les services d’évaluation et d’analyse privée avec des bases de test et vérifient leurs protections. Les nouveaux endpoints et exports sont absents des services d’évaluation et de RAG Live. Aucun changement n’a touché ces modules privés.
- Le PDF est aux dimensions A4 à chaque page. Les six pages ont le même texte extrait que la référence. La navigation est masquée pendant l’impression. Les contrôles de largeur de page et l’inspection des écrans accompagnent la comparaison de contenu. La preuve ne constitue pas une analyse pixel par pixel du PDF.

Les journaux bruts `pytest-before.txt`, `pytest-after.txt`, `browser-after.txt`, `browser-functional.txt` et `pdf-check.json` restent locaux.
