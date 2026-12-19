# Démonstration AGR-D3-FINAL

Depuis la racine du Studio équipé des [ressources scientifiques](../../../README.md#accéder-au-studio-scientifique), lancer le mode 1 avec `Lancer_Studio.cmd`. Ouvrir **Démonstration** dans [le parcours du Studio](http://127.0.0.1:8000/overview#demonstration) ou [la page D3 autonome](http://127.0.0.1:8000/d3). La page affiche la campagne de récupération et permet une exécution CPU par question.

1. Choisir le cas historique `6ec3c54e37e5f2a7` pour observer GraphRAG avec un complément accepté, ou `4f7c7661137e208f` pour examiner une synthèse sans admission. On peut aussi saisir une question en anglais et choisir son corpus. Laisser G1 et la génération décochée pour la première exécution.
2. Suivre la branche surlignée dans le schéma. Lire la catégorie, les signaux D2 et les observations D3, puis comparer la route D2 à la stratégie retenue. Les cibles indiquent leur état dans les passages rendus, avant et après intervention.
3. Sur un cas GraphRAG, ouvrir un chemin du sous-graphe et repérer le passage et ses offsets. Lire les motifs d’admission et de rejet. Rejouer la même question avec G5 pour observer l’autre variante dans les mêmes conditions de routage.
4. Déplier les passages vectoriels et le contexte assemblé. Les passages prioritaires conservent leur texte et leur identifiant de citation. La jauge indique les tokens du prompt complet et le plafond par catégorie.
5. Cocher **Générer une réponse locale** pour déclencher un seul appel Qwen2.5-1.5B GGUF, limité à 128 tokens. Le port 8080 doit être libre. Compter plusieurs minutes par réponse sur le poste CPU utilisé pour la campagne.

Les questions historiques peuvent être choisies à l’aide de leur alias. La liste exclut les réservations de relecture du Studio. Le graphe G5 dépend des deux bases SQLite de Graph Lab et de l’archive SCI-002 vérifiée. La page utilise G5 uniquement si le routage choisit GraphRAG.

## Reproduire la campagne

Les commandes utilisent l’environnement qui sert déjà au mode CPU du Studio. Le protocole figé est livré avec le code.

```powershell
.\.venv_live\Scripts\python.exe -B -X utf8 -m demo_d3.evaluate retrieve
.\.venv_live\Scripts\python.exe -B -X utf8 -m demo_d3.evaluate generate
.\.venv_live\Scripts\python.exe -B -X utf8 -m demo_d3.evaluate validate
.\.venv\Scripts\python.exe -B -X utf8 -m pytest -q -p no:cacheprovider tests/test_demo_d3.py tests/test_live.py tests/test_demo_v2.py
```

Pour reproduire les résultats livrés sur un CPU lent, ajouter `--archived-rerank` à la récupération. Ce mode vérifie et restitue les contextes rendus du cross-encoder historique, puis recalcule leurs métriques. En l’absence des ressources G5, ajouter `--g1-only`. Le calcul des réponses peut suivre les contextes disponibles avec `generate --follow`. Les réponses terminées d’une campagne interrompue peuvent être exportées avec `export-partial-generation`, qui agrège les cas complets et vérifie les empreintes des prompts.

Pour une reproduction indépendante, utiliser les options `--output` et `--scratch` vers des répertoires distincts et placer une copie de `FROZEN_PARAMETERS.json` dans le parent de `--output`. L’archive de revue contient les fichiers D3 et des dépendances V2, à appliquer sur une copie du Studio équipée des ressources d’origine. Les prompts et réponses restent dans le répertoire privé désigné par `--scratch`. Les exports contiennent les mesures, les identifiants de passage et les références d’ancrage.
