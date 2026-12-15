# Lancer la démonstration V2

## Tableau de bord scientifique

Sur un poste équipé pour le Studio scientifique, ouvrir `Lancer_Studio.cmd`, choisir le mode **1**, puis suivre **Outils avancés → Démonstration V2**. L’adresse est `http://127.0.0.1:8000/v2`. Le mode **2** lance le service historique D2.

Pour un nouveau checkout Windows, utiliser l’archive de ressources originale et la procédure principale du [README](../README.md). Après l’installation de `requirements.txt` et le placement de `data/AdaptiveGraphRAG_Studio_Resources.zip`, on peut démarrer le même service directement depuis la racine du dépôt.

```powershell
$env:STUDIO_RESOURCES = (Resolve-Path 'data/AdaptiveGraphRAG_Studio_Resources.zip').Path
& .venv/Scripts/python.exe -m uvicorn dashboard_app.server:app --host 127.0.0.1 --port 8000
```

Le tableau de bord V2 lit les cinq exports vérifiés inclus dans `demo_v2/archive/`. Les modèles, les bases G5 et les archives scientifiques supplémentaires sont nécessaires à l’exécution interactive, qui reste facultative. Les fichiers du tableau de bord restent disponibles lorsque l’exécution CPU est indisponible.

## Exécution interactive sur CPU

1. Utiliser l’environnement CPU du projet `.venv_live` avec les dépendances `requirements-live.txt`, PyTorch CPU et `en_core_web_sm` **3.8.0**. Sous Linux ou macOS, le worker recherche `.venv_live/bin/python`.
2. Conserver le BGE historique et le tokenizer de contexte dans `models/live_retrieval/embedding` et `models/live_retrieval/tokenizer`. Le contrôle porte sur les empreintes de ces fichiers dans l’archive scientifique. Les poids Qwen GGUF, llama.cpp et un service de génération sont superflus pour V2.
3. Conserver les deux bases qualifiées `data/graph_lab_v1/lab.sqlite` et `data/graph_lab_spacy_v1/graph.sqlite`, ainsi que `qualification_local/AGR-SCI-002.zip` et `qualification_local/AGR-SCI-002-B-experiment.zip`.
4. Placer `AGR-ARCH-V2-005-FINAL-independent-review.zip` dans `qualification_local/`. Si elle se trouve ailleurs, définir `AGR_V2_SCIENCE_ARCHIVE` avec son chemin absolu avant de démarrer Studio. Le SHA-256 attendu est `3f548c4eaa52f82e9b08adc743170d8e2c5938481405ffec8810e314e45aacf9`.
5. Ouvrir **Exécution interactive**, choisir un cas et un bras, puis cliquer sur **Exécuter ce cas**. Le chargement local par exécution est mesuré séparément. Prévoir jusqu’à trois minutes pour cette démonstration CPU. Le délai expérimental de deux secondes commence après le chargement et l’échauffement, et inclut la préparation commune imputée aux bras adaptatifs.

Une ressource manquante apparaît sous les filtres de l’écran interactif. Si le fichier est présent mais que ses vérifications échouent, contrôler sa version et ses empreintes avec le dossier de qualification. Le lien **Résultats archivés** donne accès aux résultats scientifiques pendant ce diagnostic. Le serveur reste sur `127.0.0.1`.
