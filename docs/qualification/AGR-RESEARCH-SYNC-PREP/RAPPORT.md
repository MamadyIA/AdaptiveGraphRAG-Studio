# Préparation de la synchronisation GitHub

**Instantané local prêt pour revue.** Destination proposée : `MamadyIA/AdaptiveGraphRAG-Studio-Research`, dépôt **privé** et branche initiale `main`. GitHub a renvoyé 404 pour cette destination le 15 décembre 2026. Ce statut indique que la destination est introuvable ou inaccessible pour la connexion utilisée.

## État Git et différences

| Élément | État vérifié |
| --- | --- |
| Branche de travail | `experiment/graph-lab-v1`, SHA `fbbff6568cd2ce0930431f139d0f5e8ddec32261`, identique à la branche publiée correspondante |
| Distant public | `MamadyIA/AdaptiveGraphRAG-Studio`, branche par défaut `main` au SHA `38e11cecec017521d2b65103cba36b3795e714ce` |
| Divergence | Trois commits propres à chaque branche depuis `1743d4373ac56d816df27791a93b48162af9cac9` |
| Dossier de travail au début de l’audit | 25 fichiers suivis modifiés et 106 fichiers non suivis visibles par Git |
| Instantané de revue comparé au `main` public | 92 fichiers ajoutés, 32 différents octet par octet, 84 identiques. Vingt chemins du dépôt public sont absents de l’instantané. |

Le `main` public comporte les changements de démarrage et de démo publique. L’instantané reprend le dossier de travail de la version scientifique locale, dont D3 et la navigation R1. La comparaison porte sur les blobs exacts et inclut les différences éventuelles de fins de ligne. [Comparaison GitHub](https://github.com/MamadyIA/AdaptiveGraphRAG-Studio/compare/main...experiment/graph-lab-v1) · [Écarts de l’instantané fichier par fichier](ecarts-main.tsv)

## Périmètre préparé

Le dossier de transfert est `.runtime/research-sync/prepared/`. Son manifeste recense **208 fichiers, 2 178 125 octets**, avec un SHA-256 par fichier. Il contient 203 copies exactes du dossier de travail, deux modules V2 copiés octet pour octet depuis les membres authentifiés du ZIP d’origine, et trois fichiers adaptés au dépôt de revue (`README.md`, `.gitignore` et `.gitattributes`). La provenance et les empreintes sont vérifiées. [Liste des fichiers inclus](fichiers-inclus.tsv) · [README proposé](README-RESEARCH.md) · [Concordance locale](concordance-locale.json)

| Inclus | Conservé sur le poste local |
| --- | --- |
| Noyaux D2/V2/D3, API, interfaces, navigation R1, lanceurs, tests, dépendances déclarées et guides | Modèles et poids, llama.cpp, environnements virtuels, caches et sauvegardes |
| Deux sources V2 de l’exécution active, exposées sous `research_sources/v2/` pour la lecture du code | ZIP V2 scellé, archives originales du Studio, corpus, index et transports de données |
| Exports V2 expurgés, agrégats D3, mesures du pilote de génération et résultats topologiques vérifiés | Bases Graph Lab et évaluation, correspondances, traces D3 détaillées par question, prompts et réponses |
| Rapports et méthodes scientifiques retenus | Captures d’interface, PDF de qualification, journaux de poste et archives de revue qui peuvent reprendre des extraits de corpus |

La [liste des fichiers exclus parmi les candidats Git](fichiers-exclus.txt) complète cette liste de familles. Les répertoires ignorés tels que `data/`, `models/` et `qualification_local/` sont écartés par la sélection positive. Seuls les deux fichiers de code V2 épinglés sont lus dans le ZIP V2 pour la copie de revue. Le worker continue d’exiger ses ressources locales vérifiées.

## Confidentialité et historique

- L’audit a examiné **8 commits et 271 blobs** des références locales, comprenant les deux têtes distantes confirmées. Il a recensé 53 chemins binaires. L’ancien ZIP de la démo publique ressort via le filtre des chemins d’archives. Un audit précédent a confirmé la présence d’un extrait médical dans une capture du projet. La proposition est de créer un **premier commit sans parent**, issu de l’instantané filtré, pour écarter tous les anciens commits, les tags, les archives et les captures de ce transfert. [Audit de l’historique](audit-historique.json)
- L’audit de l’instantané a recherché les signatures courantes de secrets, les identifiants et questions réservés, les réponses de référence, les chemins de profil local et les correspondances de 14 mots consécutifs avec le corpus vérifié. Aucun signal de ces filtres n’a été observé. Ces contrôles textuels n’établissent pas les droits de redistribution et peuvent manquer des correspondances courtes ou transformées. Les cinq seuls PNG retenus sont les figures topologiques exigées par le manifeste du Studio. [Audit de l’instantané](audit-instantane.json)
- Les fonctions qui lisent les ressources privées nécessitent leur installation locale, notamment le rejeu D3 par question et l’exécution V2/G5. La validation fonctionnelle utilise une copie séparée. Le manifeste d’envoi couvre uniquement l’instantané de revue.

## Vérifications exécutées

- Les 111 sources Python compilent et les 17 fichiers JavaScript passent le contrôle de syntaxe. Les liens relatifs du README de revue sont résolus.
- Dans une copie de l’instantané sans ressources privées, 230 tests ont réussi. Le test qui vérifie l’archive originale a été réservé au contrôle avec ressources.
- Dans la copie de validation munie des ressources locales, sept tests d’intégration ont réussi. Ils couvrent les quatre rejeux D3, la comparaison G5, la navigation et l’archive originale. Chaque série de tests a produit un avertissement de dépréciation Starlette.

## Autorisation et preuves attendues

La connexion GitHub a permis la vérification en lecture du dépôt public. L’authentification de `gh` sur ce poste est signalée invalide. La création et le push nécessiteront une session disposant des droits sur le compte de destination.

Après autorisation explicite, vérifier à nouveau les fichiers contre le manifeste, créer le dépôt en privé et produire un commit racine sur sa branche `main`. La preuve attendue comprend la visibilité lue via GitHub, le SHA de branche distant, la concordance de tous les blobs avec le manifeste, et la lecture du dépôt depuis le connecteur si son installation GitHub a accès au nouveau dépôt. À ce stade, seules les lectures GitHub et la préparation locale ont été réalisées.
