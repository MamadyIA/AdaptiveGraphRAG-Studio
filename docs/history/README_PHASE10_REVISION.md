# Révision du rapport scientifique — v0.10.1

Cette mise à jour nécessite la Phase 10 déjà installée. Elle remplace uniquement les trois fichiers HTML/CSS/JavaScript du rapport, et ses deux fichiers de test. Aucun modèle, résultat original, serveur ni fichier de collecte humaine n'est modifié.

## Installation Windows

Fermer Studio. Depuis sa racine :

```powershell
$zip = "$HOME\Downloads\AdaptiveGraphRAG_Studio_Phase10_Revision.zip"
Expand-Archive -LiteralPath $zip -DestinationPath $PWD.Path -Force
```

Relancer `Lancer_Studio.cmd`, choisir le dashboard scientifique et ouvrir http://127.0.0.1:8000/scientific-report. Si la version antérieure apparaît, actualiser avec Ctrl+F5.

## Changements

- Suppression des six pieds de page du rapport, des compteurs répétitifs et du pied de la barre latérale du rapport.
- Nouvelle hiérarchie typographique, tableaux alignés, schéma complet en deux phases : préparation hors ligne et inférence adaptative.
- Formules et détails du graphe pondéré, PPR (y compris masse pendante, initialisation et convergence), classification, risques, routage, fusion, déduplication et budget.
- Simulateur des règles D2, distinct des résultats archivés. Le choix de la classe et des risques met en évidence le chemin et le budget. Aucun modèle n'est chargé pour ce simulateur.
- Impression A4 de six pages sans pied de page de l'application ; l'exemple de décision imprimé est explicitement illustratif. Désactiver également « En-têtes et pieds de page » dans les options d'impression du navigateur, car le logiciel ne peut pas imposer ce réglage.

## Contrôles exécutés

- Quatre tests Python spécifiques au rapport réussis (API, données, confidentialité, assets).
- 256/256 combinaisons (4 classes × 64 ensembles de risques) : concordance entre le simulateur JavaScript, la fonction originale `select_d2_route` et les budgets figés de D2.
- Chromium hors ligne : rendu, interactions du simulateur, filtres existants, navigation clavier, largeur mobile et restauration des filtres après impression.
- PDF produit avec Chromium : 6 pages A4, sans pieds de page ; contrôle des six pages rendues avec Poppler. Les paramètres de navigateur peuvent influer sur la pagination.

Le navigateur a été alimenté par les véritables réponses du TestClient FastAPI via un transport simulé. Le test n'a pas été exécuté sur le serveur Windows de l'utilisateur et la suite cumulative de toutes les phases n'a pas été relancée. Aucun résultat scientifique nouveau ni validation humaine n'est revendiqué.
