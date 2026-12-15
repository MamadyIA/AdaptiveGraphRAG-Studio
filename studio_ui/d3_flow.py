"""Accessible, shared D3 diagram markup for the scientific views."""

from html import escape

STEPS = (
    ('question', 'Question', 'Une question en anglais est analysée dans le corpus choisi.'),
    ('classification', 'Classification', 'TF-IDF et régression logistique prédisent la catégorie et sa probabilité.'),
    ('dense', 'Recherche vectorielle', 'BGE et FAISS classent les dix premiers passages.'),
    ('risks', 'Risques D2', 'Similarité, écart de rangs, couverture des termes et entités, confiance, redondance.'),
    ('targets', 'Cibles D3', 'Les cibles fiables indiquent une absence ou une dispersion dans le contexte rendu.'),
    ('router', 'Routeur', 'La catégorie et les signaux déterminent la branche de récupération.'),
    ('vector', 'Vector RAG', 'Conserve les passages issus de la recherche vectorielle.'),
    ('rerank', 'Reranking', 'Un cross-encoder reclasse au maximum cinquante candidats.'),
    ('graph', 'GraphRAG · PPR', 'Personalized PageRank propage une masse issue des graines passages et entités.'),
    ('protection', 'Intégration protégée', 'Branche graphe uniquement. Jusqu’à deux compléments avec provenance, nouveauté et pertinence suffisantes.'),
    ('budget', 'Budget contextuel', 'Préserve le préfixe rendu et vérifie le compte de tokens du prompt complet.'),
    ('generation', 'Génération facultative', 'En mode réel, une génération activée utilise un seul appel au LLM.'),
)


def diagram(*, compact=False):
    def button(step):
        key, label, detail = step
        return (f'<button type="button" data-step="{key}" data-description="{escape(detail)}"'
                f' aria-pressed="false">{escape(label)}</button>')

    groups = (STEPS[2:3] + STEPS[5:6], STEPS[6:9], STEPS[10:11]) if compact else (STEPS[:6], STEPS[6:9], STEPS[9:])
    classes = 'stu-d3-flow compact' if compact else 'stu-d3-flow'
    return (f'<div class="{classes}" data-d3-diagram>'
            + ''.join('<div class="stu-flow-row">' + ''.join(map(button, group)) + '</div>' for group in groups)
            + '<p class="stu-flow-caption" data-flow-caption aria-live="polite">Sélectionnez une étape pour lire son rôle.</p></div>')
