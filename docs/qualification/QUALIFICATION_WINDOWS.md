# Qualification Windows avant consolidation documentaire

Relevé du terminal communiqué par le responsable du projet. Ce relevé porte sur les phases 1–10, avec la révision du rapport et le correctif du test de chemin Windows/Linux. Il ne constitue pas un nouveau test effectué par le script de consolidation.

- `pip check` : `No broken requirements found.`
- `pytest -q tests --tb=short` : `77 passed, 1 warning in 78.56s (0:01:18)` ; code retour 0.
- Avertissement : alias `anyio.abc.BlockingPortal` déprécié dans Starlette TestClient.
- `verify_data.py` : code retour 0 (exécution immédiatement antérieure, avant le correctif du test de chemin).
- Empreinte bundle : `fbb022ba2ad8e5287e5f2da879415bb929ea0051c06ae48502d7328b1a40793a`.
- 3 archives, 101 fichiers sémantiques, 80 questions, 480 contextes, 480 générations, 343 distinctes, 66 dossiers anonymisés, 16 questions réservées, 64 questions de rejeu, 17 fragments de graphe.
- Graphe : 4 319 passages, 104 080 entités, 108 399 nœuds, 282 293 arêtes ; 724 passages contrôlés pour les offsets.

Limites : la commande standard n'a pas reconstruit intégralement le graphe, chargé les modèles réels ni collecté de notes humaines. La suite pytest ne constitue pas une certification exhaustive du navigateur ou de l'inférence live sur Windows. Les tests navigateur et les contrôles historiques sont documentés séparément.

Après consolidation, relancer pytest, verify_data.py et les essais manuels de navigation. Conserver les sorties du terminal avant de publier la version stable.
