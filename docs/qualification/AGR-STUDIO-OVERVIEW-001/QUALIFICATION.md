# Qualification AGR-STUDIO-OVERVIEW-001

**Verdict MISSION_QUALIFIED** · 15 décembre 2026

Le mode scientifique ouvre le parcours `/overview`. Les huit sections partagent la navigation du Studio et un mode plein écran avec progression. Les routes historiques `/`, `/v2`, `/d3`, Graph Lab, l’explorateur, l’analyse topologique et le rapport scientifique restent accessibles. Le parcours réutilise les ressources vérifiées de ces espaces.

## Réalisations contrôlées

| Périmètre | Preuve observée |
| --- | --- |
| Données de synthèse | 4 319 passages et 104 080 entités dans le corpus vérifié. G5 totalise 108 399 sommets, 260 023 arêtes simples et 21 composantes. La campagne D3 comporte 46 questions, 8 configurations et 368 observations appariées. |
| Présentation | Les huit sections ont été parcourues en Chromium à 1366 × 768 et 1920 × 1080. Les contrôles vérifient que le document tient dans la largeur utile. Le plein écran natif, l’indicateur de progression, le bouton Suivant et la navigation au clavier sont vérifiés. |
| D3 archivé | Les quatre alias sont rejoués avec la bonne route. Le cas d’admission restitue CNB → passage 375 dans G1 et une provenance distincte depuis « core needle biopsy » dans G5. Le navigateur ne lance aucun appel d’exécution pendant le parcours archivé. |
| D3 réel | Une nouvelle question anglaise a obtenu une réponse HTTP 200 de la récupération locale, génération désactivée. Le formulaire distingue explicitement le mode réel du rejeu. |
| Réseaux | Les tests ouvrent des voisinages bornés de G0 à G5. Le navigateur vérifie la recherche de CNB, la sélection G0/G5, le zoom et la manipulation de PageRank sur un réseau fictif. Les preuves textuelles sont consultables à partir des passages associés. |
| Résultats | Les filtres de domaine et de catégorie, les huit bras et le nuage du compromis couverture–budget fonctionnent. L’analyse d’un cas ouvre son rejeu D3. Le tableau expose explicitement les latences indisponibles du reranking rejoué. |
| Régression | 337 tests passent dans la suite Studio. Le parcours Chromium final compte 16 contrôles de mise en page, un plein écran réussi, quatre rejeux et zéro exception JavaScript. |

Les valeurs comparatives affichées proviennent des deux exports D3 identifiés par SHA-256 dans le lecteur d’archives. La présentation agrège les observations à la demande, à l’intérieur du périmètre sélectionné. Le contrôle D2–D3 reste apparié. Les vues D2, G0–G5 et ET25/V2 conservent leurs protocoles et leurs cohortes respectifs. [Vérifications Chromium](BROWSER_CHECKS.json) · [Tests](TESTS.md)

## Limites de disponibilité

- La matrice de confusion de la validation historique et les traductions françaises des quatre cas sont indiquées comme indisponibles. Les scores PPR individuels sont également indisponibles dans ces traces. L’interface restitue le classement, le nombre d’itérations, les graines et les preuves lorsqu’ils figurent dans les exports.
- Les données Louvain disponibles décrivent les communautés par document dans G1. La vue reprend ces agrégats et les centralités publiées. L’appartenance de chaque nœud à une communauté G5 reste indisponible.
- Le recouvrement lexical sur texte rendu mesure la couverture des unités de référence. La campagne comparative de génération se limite à un cas apparié de l’étude D3. La vérification de l’interface réelle porte sur la récupération locale.
- L’exemple PPR manipulable est fictif. Les chemins présentés dans le rejeu sont des preuves archivées.

## Dossier de revue

Le [guide de présentation](GUIDE.md) propose 12 minutes. Le répertoire `captures/` inclut les huit sections, une vue additionnelle à 1366 × 768 et un détail de la preuve CNB. L’archive de revue regroupe les fichiers de présentation, les tests, les résultats et les captures. Elle s’utilise avec le Studio et les ressources locales qualifiées des dossiers AGR-D3-FINAL et Graph Lab. Le manifeste embarqué donne l’empreinte SHA-256 de chaque fichier.
