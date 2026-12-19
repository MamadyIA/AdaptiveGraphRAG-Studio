# AGR-STUDIO-OVERVIEW-001-R1

Le menu latéral scientifique contient sept entrées. Le volet **Outils avancés** est replié par défaut et donne accès aux anciens parcours, diagnostics, audits et ressources. Les sections existantes de `/overview` servent de points d’entrée vers les pages détaillées.

- **Notre architecture D3** réunit le diagramme, la méthodologie et la classification. Le lien historique `/overview#methodologie` ouvre cette partie dans la section D3.
- **Réseaux complexes** donne accès à la comparaison G0–G5, à l’exploration et à l’analyse topologique.
- **Résultats expérimentaux** regroupe les comparaisons, les études d’ablation et l’analyse statistique.
- **Démonstration interactive** ouvre le rejeu D3 dans le parcours principal.

Chromium a parcouru les sept sections à 1366 × 768 et 1920 × 1080, vérifié le volet repliable, le plein écran et la navigation au clavier à sept étapes, puis rejoué les quatre cas archivés D3. Le contrôle a relevé zéro exception JavaScript. Les empreintes des exports D3 correspondent aux valeurs qualifiées. [Résultats Chromium](BROWSER_CHECKS.json)

La suite complète `tests/` compte **337 tests réussis** et un avertissement de dépréciation Starlette. Elle vérifie notamment l’accès aux pages détaillées et la résolution des liens et ancres du menu.

| Résolution | Avant | Après |
| --- | --- | --- |
| 1366 × 768 | [Menu initial](captures/avant-1366x768.png) | [Menu simplifié](captures/apres-1366x768.png) |
| 1920 × 1080 | [Menu initial](captures/avant-1920x1080.png) | [Menu simplifié](captures/apres-1920x1080.png) |

Les captures « avant » viennent de la qualification précédente. Une capture additionnelle montre les [outils avancés ouverts](captures/apres-outils-avances-1920x1080.png).
