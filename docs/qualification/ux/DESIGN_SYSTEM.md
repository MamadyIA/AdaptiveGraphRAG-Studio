# Design system · AdaptiveGraphRAG Studio

Palette ardoise et bleu pétrole, surfaces planes et bordures fines. La lecture commence par les mesures, puis mène aux figures et aux sources. La typographie système et les chiffres tabulaires privilégient la lisibilité sur un poste local.

| Token | Clair | Sombre | Usage |
|---|---|---|---|
| `--stu-canvas` | #F5F6F8 | #101821 | Fond de travail |
| `--stu-surface` | #FFFFFF | #182331 | Panneaux, contrôles, en-tête |
| `--stu-inset` | #EEF1F5 | #202F40 | Sous-surface, entêtes de tableaux, extraits |
| `--stu-ink` | #172334 | #EFF5FB | Texte de lecture |
| `--stu-muted` | #465873 | #B2C3D6 | Contexte, légendes et unités |
| `--stu-accent` | #145A75 | #8ED9EF | Liens et sélection |
| `--stu-border` / `--stu-control-border` | #D9E0E8 / #8495A8 | #3C5167 / #8198AD | Séparateurs et contours de contrôles |
| `--stu-focus` | #087AA9 | #86DFFF | Contour clavier de 2 px |
| `--stu-success`, `--stu-warning`, `--stu-error` | Vert, ambre, rouge | Variantes claires | États associés à un libellé |
| `--stu-series-0` à `--stu-series-5` | Ardoise, bleu, violet, ocre, vert, prune | Teintes éclaircies | Séries stables G0–G5, valeurs et noms visibles |
| `--stu-novel`, `--stu-medical` | Bleu, ocre | Teintes éclaircies | Domaines, toujours nommés en toutes lettres |

La barre latérale est ardoise dans les deux thèmes. Échelle typographique de 12, 14 et 28–40 px, espacements usuels de 8, 12 et 16 px, rayon de 6 px et hauteur de contrôle minimale de 34 px. Le mode présentation retire la barre latérale, élargit le contenu et agrandit le texte principal. Les liens et les contrôles gardent leurs libellés et leur focus. Les nœuds du réseau distinguent entités et passages par forme. Les mentions et les relations se distinguent aussi par le tracé des arêtes.

## Catalogue de composants

| Composant | Source et exemple | Variantes et états |
|---|---|---|
| Barre latérale et fil d’Ariane | `shell.py`, toute page scientifique | Étendu, replié, courant, ancre courante, tablette, présentation |
| Barre locale de sections | `section_links()`, Graph Lab et G5 | Vue courante, saut vers une section, liens natifs |
| En-tête de page | `.page-head`, rapport et diagnostic | Titre, sous-titre utile, action contextuelle facultative |
| Bande d’indicateurs | `.stu-metrics`, accueil | Nombre vérifié, texte de statut, donnée indisponible |
| Panneau scientifique | `.panel`, topologie et Graph Lab | Figures, tableau, inspecteur ou méthode |
| Filtres | `.stu-toolbar`, `.controls`, `.stu-compare-options` | Sélection, champ de recherche, choix multiples, désactivé |
| Tableau | `.table-wrap`, diagnostic et mesures G5 | En-têtes natifs, défilement local, unités dans le titre ou l’en-tête |
| État | `role="status"`, `role="alert"`, `.note` | Chargement, aucun résultat, ressource indisponible, erreur de requête |
| Liste de preuves | `.stu-relations`, G5 | Candidat replié ou ouvert, citation exacte, provenance, précédent/suivant |
| Réseau | Explorateur historique | Recherche, filtre de lien, inspection, navigation de voisin en voisin, zoom et déplacement |
| Documents et figures | Rapport et topologie | Surface de lecture claire, axes et valeurs, CSV ou impression A4 |

Pour créer une page scientifique, appeler `page_response` avec un modèle local et une destination du registre. Réserver les styles du module à ses données et composants spécifiques. Utiliser un `label` explicite, le libellé de statut avec la couleur sémantique et un état vide lorsque la mesure manque. Les données issues des ressources vont dans `textContent` ou sont échappées au rendu serveur.

Références d’accessibilité et de composants. [WCAG 2.2](https://www.w3.org/TR/WCAG22/) · [Carbon Design System](https://carbondesignsystem.com/) · [Tabler UI](https://docs.tabler.io/ui/)
