# Contrôles de livraison

La campagne locale utilise la base Git `fbbff6568cd2ce0930431f139d0f5e8ddec32261`. Le dossier de travail contenait déjà les modules et les travaux de qualification V2. Les sources D3 et les points de raccordement sont regroupés dans l’archive de revue.

## Vérifications exécutées

| Vérification | Résultat |
| --- | --- |
| Suite `tests/` avec l’archive originale et le répertoire temporaire de test dédié | 332 tests réussis avant l’ajout du test ciblant l’appel unique |
| Suite ciblée D3, D2 et V2 incluant le test d’appel unique | 100 tests réussis |
| `node --check demo_d3/web/d3.js` | Succès |
| Studio sur navigateur et requête D3 réelle en G1 | 46 cas historiques listés, route synthèse GraphRAG, 9 passages rendus, 3 863 / 4 096 tokens |
| Requête réelle G5 pour `6ec3c54e37e5f2a7` | Deux chemins affichés, un complément accepté, 4 012 / 4 096 tokens |
| Page D3 à 390 pixels de large après chargement | Les huit bras et les 46 cas sont accessibles, largeur du document égale à celle du viewport |
| Validation de l’export de récupération | 368 lignes appariées, 46 questions, budgets, préfixes et contrôles G1/G5 vérifiés |
| Export de la génération comparative | Cinq réponses rattachées au même alias, cinq empreintes de réponse et de prompt vérifiées, un appel par bras |

La suite intégrale a été exécutée hors bac à sable après un refus d’accès de Windows aux dossiers temporaires privés générés par pytest. Les réponses de génération et les prompts restent dans `.runtime/agr-d3-final`. Les fichiers de résultats contiennent les empreintes correspondant aux observations exportées.

## Empreintes et ressources

- `8d63915a69978f6045a9976c6738d4c7e0ecb29359dcbc708dc9f2b3e8c86830` pour le protocole D3 figé.
- `fbb022ba2ad8e5287e5f2da879415bb929ea0051c06ae48502d7328b1a40793a` pour l’archive originale Studio.
- `2def97ea59de266d75a38134a2b85dd8136826b5b10151915fc6640c1e025482` pour l’archive de récupération G1.
- `65851378c79c53a509c83269cf917595d8f9e2a7849a850718e6a89dbb265753` pour la base des nœuds et mentions.
- `22d4d4b4b17a6029bc85d4953ff2ece714db6d0581ec5d6bb768854f8906dd1c` pour la base G5.
- `36422cac2eafe4f7c18f6501c91f9f19a8e11274670bd728d6bee8611ec0d50d` pour les coordonnées SCI-002.

Les révisions d’embedding, de reranking et du tokenizer sont listées dans le protocole figé. Les versions installées et l’empreinte du manifeste des modèles figurent dans le [résumé de récupération](results/retrieval_summary.json). Le manifeste SHA-256 interne au ZIP permet de contrôler l’intégrité de chaque fichier fourni.
