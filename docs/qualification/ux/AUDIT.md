# Audit initial · AGR-STUDIO-UX-001

Branche `experiment/graph-lab-v1`. État observé avant la refonte le 12 décembre 2026. Le tableau de bord avait deux fichiers suivis modifiés. Graph Lab, G5, leur documentation et leurs tests étaient déjà présents dans le répertoire, avec des fichiers non suivis. Le mode de lancement scientifique était opérationnel. Le bundle local et les deux manifestes de graphes étaient présents, ainsi qu'un pilote G0–G4 partiel.

## Cartographie avant refonte

| Service local | Interface | Routes de données et fonctions |
|---|---|---|
| Espace scientifique · 8000 | `/`, boutons sans URL stable | `/api/dashboard/overview`, `/api/dashboard/scope` · bilan, comparatif, ablations, statistiques, classification, analyse sémantique, méthode, CSV |
| Rejeu · 8000 | `/playground` | `/api/playground/{uid}`, `/api/questions`, `/api/replay/{uid}` · 64 questions de démonstration, réponses, routage et passages |
| Graphes historiques · 8000 | `/graph-explorer` | `/api/graph-explorer/{uid}`, `/api/graph/{uid}` · sous-graphe de contexte borné, sélection d'architecture, mentions, relations, preuves, zoom |
| Topologie · 8000 | `/network-analysis` | `/api/network-analysis`, `/network-analysis/files/{name}` · domaines, degrés, densité, clustering, communautés, centralités, robustesse, CSV/PNG/JSON |
| Graph Lab · 8000 | `/graph-lab`, `/graph-lab-spacy` | `/api/graph-lab/{summary,chunks,chunk/{cid},audit,pilot,results.csv}` · G0–G4, preuves et audit. G5 rendu côté serveur, limité aux 60 premières relations d'une recherche |
| Rapport · 8000 | `/scientific-report` | `/api/scientific-report` · six sections, simulateur D2, figures, filtres et impression |
| Diagnostic · 8000 | `/docs`, `/redoc` | `/api/health`, `/api/experiments`, `/openapi.json` · provenance et schéma. Swagger/ReDoc livrés via CDN |
| RAG en direct · 8003 | `/` (choix 2 du lanceur) | `/api/live/status`, `/api/live/ready`, POST `/api/live/query`. llama.cpp écoute sur 8080 pendant l'inférence |
| Évaluation · 8001 | `/` (choix 3 ou 4) | `/api/{login,logout,session,consent,rubrics,cases/next,annotations}` · consentement, session, annotation à l'aveugle |
| Analyse privée · 8002 | `/` (choix 5 ou 7) | `/api/report`, `/api/export/{kind}` · accès propriétaire, analyse après clôture |

Les modules possédaient leurs styles et scripts locaux, mais chaque page scientifique recopiait sa barre latérale. La feuille du tableau de bord était également utilisée par Playground, Explorateur, Rapport, Topologie et Live. Graph Lab maintenait une deuxième implémentation complète du layout. L'évaluation et l'administration avaient des serveurs, feuilles et protections distinctes. Le lanceur réserve 8000–8003 et 8080 et impose un seul mode actif.

## Parcours et priorités

| Priorité | Parcours existant | Constats |
|---|---|---|
| P0 | Arrêter le tableau de bord › terminal › mode 2 | Les liens entre services pouvaient conduire vers un port inactif. Le passage par le lanceur est requis et doit être indiqué dans l'interface. |
| P0 | Tableau de bord › Graph Lab › G5 | Deux menus et deux présentations. G5 est absent de la comparaison G0–G4. Les relations G5 sont toutes candidates. L'audit antérieur emploie des verdicts de juge IA. Les protocoles doivent rester explicites. |
| P1 | Tableau de bord › Comparatif › Ablation › Méthodologie | Les boutons changent l'état JavaScript sans URL. Peu de liens sont utilisables depuis les autres modules. |
| P1 | Playground › même question dans l'explorateur › sélectionner un nœud › preuve | Le lien contextuel existe. Le réseau est déjà borné et utilisable au clavier, avec filtres séparés pour mentions et relations. La navigation de voisin en voisin est peu visible. |
| P1 | Graph Lab/G5 › recherche › preuve | La recherche G5 ne dispose ni de pagination ni de tri. Toute visite G5 relit et vérifie la base. |
| P1 | Rapport › filtre › impression | Conserver les six pages A4 et les filtres d'impression globaux. La navigation doit rester hors impression. |
| P1 | Parcours essentiels au clavier et sur tablette | Hiérarchies visuelles, styles de focus et contrastes divergents. Plusieurs tableaux dépendent d'un défilement horizontal sans région identifiée. |
| P2 | Consulter les ressources et les conditions de reproductibilité | État et provenance sont dispersés. Swagger/ReDoc appellent des ressources distantes. |

## Décisions

- Un seul registre côté serveur, avec les groupes organisés par objectif et des liens ordinaires. Le shell commun reste utilisable avant le chargement des données et fournit un état actif et un fil d'Ariane.
- Conserver FastAPI, HTML, CSS, JavaScript, tableaux natifs et SVG scientifiques existants. Le réseau de contexte ne charge jamais le graphe complet. Les figures et données restent issues des sorties vérifiées.
- Conserver les routes existantes. Donner à G5 le même shell et des onglets Graph Lab. Exposer uniquement ses agrégats publics pour la comparaison et ouvrir le catalogue paginé en lecture seule.
- Traiter le mode direct comme un changement de service et laisser les parcours privés dans le lanceur.
- Couvrir clair, sombre et présentation avec des tokens CSS. Garder une feuille d'impression dédiée au rapport.

## Références étudiées

- Linear présente les vues de travail dans une barre latérale. Application à Studio avec des vues scientifiques adressables. [Linear · Workspaces](https://linear.app/docs/workspaces) · [Linear · Custom Views](https://linear.app/docs/custom-views)
- Grafana coordonne les panneaux par variables. Application à Studio avec un même périmètre pour les métriques d'un module et des tokens de thème cohérents inspirés de Saga. [Grafana · Variables](https://grafana.com/docs/grafana/latest/visualizations/dashboards/variables/) · [Saga Design System](https://grafana.com/developers/saga/)
- Bloom permet l'inspection et l'expansion locale autour d'un nœud. Application à Studio dans le sous-graphe archivé et borné. [Neo4j Bloom · Scene interactions](https://neo4j.com/docs/bloom-user-guide/current/bloom-visual-tour/bloom-scene-interactions/)
- Discover d'Elastic associe filtres, table et détail. Application à Studio pour les relations candidates et leurs preuves textuelles. [Elastic · Discover](https://www.elastic.co/docs/explore-analyze/discover/discover-get-started)

Captures de référence et mesures brutes dans [avant](avant.md).
