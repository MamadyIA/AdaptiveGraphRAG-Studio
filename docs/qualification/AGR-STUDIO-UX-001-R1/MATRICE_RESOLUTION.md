# Matrice de résolution

| Anomalie | Résolution observée | Preuve et statut |
|---|---|---|
| D01 · Confidentialité | Inventaire Git, OCR et contrôle du PDF réalisés. Preuves R1 isolées, protection des fichiers intermédiaires améliorée. Le dépôt est public | [Rapport confidentialité](CONFIDENTIALITY_REPORT.md). **Ouvert**, droits et périmètre public à décider par le propriétaire |
| D02 · Traçabilité | Empreinte source calculée, corpus canonique et contrôles G1 serveur. Catalogue G5 autonome si ses propres ressources sont conformes | [Intégrité](SCIENTIFIC_INTEGRITY_REPORT.md) et [tests](TEST_REPORT.md). Corrigé et vérifié |
| D03 · Filtres | Décompte par règle exact dans le domaine, filtres et axes globaux explicités, URL et réinitialisation par panneau | [Architecture](ARCHITECTURE_CHANGES.md) et parcours navigateur. Corrigé et vérifié |
| D04 · Export | CSV de récupération et topologie G0–G5, filtre de variante, provenance, données manquantes et contrôle bloquant G5 | [Architecture et schéma](ARCHITECTURE_CHANGES.md). Corrigé et vérifié |
| D05 · Performance | Accueil à froid 4428 → 936 ms. Graph Lab à froid 2394 → 1784 ms, à chaud 366 → 262 ms. Le calcul bootstrap est évité sur l’accueil et le chargement métier est différé dans Graph Lab | [Mesures et limites](PERFORMANCE_REPORT.md). Corrections ciblées éprouvées, variabilité du poste documentée |
