# Qualification · AGR-STUDIO-UX-001

## Résultats

- **pytest** a réussi les 90 tests de la suite historique et des régressions UX avec `STUDIO_RESOURCES` pointant vers l’archive réelle. Les tests vérifient les routes, les assets, l’isolation des services, les états G5 disponible et indisponible, les agrégats figés et la navigation. Le pilote local partiel a été conservé. Un cas temporaire couvre explicitement le pilote absent.
- **Playwright** parcourt l’application sur Chromium en passant par le lanceur. Contrôles du lien d’évitement, du clavier, de la navigation tablette, du thème, du mode présentation, du filtre et de l’export de la campagne, de G5, de la provenance d’une relation, du zoom, du recentrage et de la distribution des degrés.
- **axe-core** couvre les critères WCAG 2.2 A/AA applicables et ses bonnes pratiques. Aucune violation automatique sur les 11 scénarios audités. Les faux fonds clairs du Playground sombre, deux contrastes insuffisants en clair et la hiérarchie des titres de l’audit ont été corrigés. Les résultats et les points demandant une vérification humaine figurent dans [le rapport axe-core](after/accessibilite.json). Les tests automatisés et clavier ne constituent pas une certification WCAG et aucune campagne complète avec lecteur d’écran n’a été réalisée.
- **Rapport** vérifié à six pages avant et après. La barre latérale, l’en-tête et le sommaire interactif sont absents à l’impression. [PDF A4 de contrôle](after/rapport-a4.pdf)
- **Ressources scientifiques** les manifestes d’origine correspondent aux empreintes de l’archive, des bases Graph Lab et des sorties topologiques. Les tests reproduisent les agrégats publics G5 et son contrôle G1, et vérifient l’absence des identifiants réservés dans les agrégats.
- **Mode direct** le navigateur a ouvert le formulaire depuis le mode 2 et le contrôle local a confirmé la présence des modèles, de l’archive et de llama.cpp. La génération complète a été couverte avec un pipeline de test et n’a pas été mesurée avec le modèle CPU.
- **Hors connexion** toutes les ressources des parcours testés sont servies sur l’origine locale. Le test bloque les chargements externes. npm et Chromium servent uniquement à la préparation et à l’exécution des tests.

## Performances

Chromium 151 headless sous Windows, 7,3 Gio de RAM et 8 processeurs logiques. Les trois résolutions mesurées sont 1366 × 768, 1920 × 1080 et 768 × 1024.

| Écran | Rendu médian avant | Rendu médian après | Tas JS max. après | Serveur résident | Chromium privé |
|---|---:|---:|---:|---:|---:|
| Accueil | 261 ms | 594 ms | 2,57 Mio | 267,4 Mio | 213,0 Mio |
| Playground | 104 ms | 171 ms | 3,54 Mio | 267,6 Mio | 241,0 Mio |
| Graph Lab | 200 ms | 422 ms | 5,21 Mio | 268,3 Mio | 256,8 Mio |
| G5 | 175 ms | 161 ms | 6,30 Mio | 269,4 Mio | 265,2 Mio |
| Explorateur | 198 ms | 148 ms | 6,98 Mio | 269,5 Mio | 281,4 Mio |
| Topologie | 151 ms | 220 ms | 7,37 Mio | 269,5 Mio | 295,4 Mio |
| Rapport | 250 ms | 270 ms | 8,87 Mio | 269,5 Mio | 303,3 Mio |

Le zoom suivi du recentrage prend 170 ms en médiane après refonte (133 ms avant). Le premier chargement de l’accueil a pris 1,70 s, puis 293 à 594 ms sur les deux autres résolutions.

Le temps affiché va de la navigation au premier rendu exploitable du module. Les octets et le nombre de requêtes dans les mesures brutes proviennent de Resource Timing. Le tas JavaScript est relevé dans Chromium, avec un contexte réutilisé entre les modules d’une même résolution. Les deux dernières colonnes proviennent d’un échantillon Windows à 1366 × 768. Elles mesurent le working set du serveur Python local et la somme de la mémoire privée engagée par les processus de la session Chromium. Le serveur a engagé jusqu’à 473,4 Mio de mémoire privée. La mesure porte sur le rejeu scientifique. Zoom et recentrage incluent le temps des deux actions Playwright. Les caches serveur et la charge du poste rendent ces séries indicatives. Pour Graph Lab et la topologie, le point de mesure après refonte inclut le rendu de G5 et de la figure de degré. [Mesures avant](before/mesures.json) · [Mesures après](after/mesures.json) · [Compteurs Windows](after/memoire.json)

## Reproduire les vérifications

Depuis la racine, avec les environnements Studio installés.

```powershell
$env:STUDIO_RESOURCES = (Resolve-Path 'data/AdaptiveGraphRAG_Studio_Resources.zip').Path
$qaTemp = Join-Path '.cache' ('pytest-ux-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
.venv/Scripts/python.exe -m pytest -q --basetemp $qaTemp -p no:cacheprovider
```

Préparer les outils QA une fois, puis arrêter tout mode Studio déjà ouvert. Si aucun Chromium Playwright n’est installé localement, exécuter le CLI Playwright `install chromium` ou définir `CHROMIUM_PATH` avec le chemin absolu d’un binaire local.

```powershell
npm.cmd ci --prefix tests/studio-ux-qa
$env:NODE_PATH = (Resolve-Path 'tests/studio-ux-qa/node_modules').Path
.venv/Scripts/python.exe tests/run_studio_ux_browser.py dashboard node tests/studio_ux_browser.cjs after --memory
.venv/Scripts/python.exe tests/run_studio_ux_browser.py live node tests/studio_ux_browser.cjs live
```

Les tests passent successivement dans les deux modes. Le lanceur conserve le verrou, vérifie les ports et ferme chaque processus après le parcours. Le profil d’audit autorise uniquement l’injection du script axe-core dans Chromium. La capture de contrôle utilise la politique CSP normale. Le drapeau `--memory` active les compteurs Windows.
