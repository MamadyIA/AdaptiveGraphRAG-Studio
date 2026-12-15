"""Interactive architecture diagrams shared by the Studio and its D3 replay."""

from html import escape


QUESTION = ('question', 'Question', 'Choisir le corpus', 'La question est traitée dans le corpus sélectionné.')
CLASSIFY = ('classification', 'Classer', 'Prédire la catégorie', 'TF-IDF et régression logistique estiment la catégorie et sa probabilité.')
DENSE = ('dense', 'Chercher', 'Trouver des passages', 'BGE encode la question. FAISS classe les passages selon leur similarité vectorielle.')
RISKS = ('risks', 'Évaluer', 'Lire les signaux D2', 'D2 examine la similarité, l’écart de rangs, la couverture, la confiance et la redondance.')
TARGETS = ('targets', 'Évaluer', 'Vérifier les premiers passages', RISKS[3] + ' D3 ajoute les cibles fiables absentes ou dispersées. Une cible indéterminée laisse le routeur D2 s’exprimer.')
ROUTER = ('router', 'Décider', 'Choisir une stratégie', 'Le routeur choisit parmi la recherche vectorielle, le reclassement et le graphe.')
BY_CATEGORY = ('router', 'Décider', 'Selon la catégorie', 'Les questions factuelles suivent la route vectorielle. Les autres passent par le graphe.')
VECTOR = ('vector', 'Vector RAG', 'Garder les passages', 'Conserver les premiers passages du classement vectoriel.')
RERANK = ('rerank', 'Reranking', 'Reclasser les passages', 'Un cross-encoder évalue ensemble la question et chacun des candidats vectoriels, puis réordonne la liste.')
GRAPH = ('graph', 'GraphRAG', 'Explorer par PPR', 'Personalized PageRank diffuse un score à partir des passages vectoriels et des entités appariées à la question.')
FUSION = ('fusion', 'Fusionner', 'Combiner les classements', 'Le pipeline historique assemble les passages vectoriels et les candidats du graphe.')
PROTECT = ('protection', 'Protéger', 'Vérifier les compléments', 'Jusqu’à deux compléments. D3 vérifie la provenance, la nouveauté, la pertinence et les cibles déjà couvertes.')
BUDGET = ('budget', 'Contexte final', 'Respecter le budget', 'Le scénario détermine le plafond de tokens utilisé pour former le contexte.')
FIXED = (*BUDGET[:2], 'Budget fixe', 'Le contexte respecte le plafond commun de 4 096 tokens.')
PLANNED = ('router', 'Calculer le budget', 'À partir de la décision D2', 'Le budget prévu par D2 est appliqué aux passages vectoriels pour mesurer l’effet du budget.')
D3_BUDGET = (*BUDGET[:3], 'D3 reprend les budgets D2 et recompte le prompt réellement rendu.')
GENERATE = ('generation', 'Répondre', 'Générer avec le LLM', 'Le modèle produit une réponse à partir des passages retenus.')
D3_GENERATE = (*GENERATE[:2], 'Génération facultative', 'En exécution réelle, activer la génération déclenche un seul appel au modèle.')
D1_CONTEXT = ('validation', 'Valider le contexte', 'Demander l’avis du LLM', 'Si les preuves paraissent insuffisantes ou incertaines, D1 relance une recherche. Vector RAG peut être complété par le graphe, GraphRAG par le reclassement. D1 fusionne les passages puis valide à nouveau.')
ET25 = ('et25', 'Assembler', 'Construire le contexte ET25', 'V2 part du contexte ET25 authentifié pour étudier ses lacunes et sélectionner des compléments.')
GAP = ('targets', 'Vérifier', 'Repérer les informations manquantes', 'Les cibles de la question sont comparées au contexte ET25. Le système décide alors si une exploration est justifiée.')
LOCAL = ('graph', 'Explorer si nécessaire', 'Parcourir le voisinage G5', 'En cas de lacune exploitable, V2 explore près des graines. Le contrôle W élargit la recherche directe avec la même décision.')
V2_PROTECT = (*PROTECT[:3], 'V2 vérifie la provenance, la nouveauté, la pertinence et le budget. En l’absence de complément admis, ET25 est conservé.')
KEEP = ('vector', 'Garder ET25', 'Poursuivre avec le contexte initial', 'Sans lacune exploitable, la décision conserve le contexte ET25 authentifié.')


def step(item):
    key, title, subtitle, detail = item
    return (
        f'<button type="button" class="stu-flow-node" data-step="{key}" data-description="{escape(detail)}"'
        f' aria-pressed="false"><strong>{escape(title)}</strong><span>{escape(subtitle)}</span></button>'
    )


def chain(items):
    return '<div class="stu-flow-chain">' + ''.join(
        f'<div class="stu-flow-node-wrap">{step(item)}</div>' for item in items
    ) + '</div>'


def lanes(branches):
    columns = ' two' if len(branches) == 2 else ''
    return f'<div class="stu-flow-lanes{columns}" role="group" aria-label="Stratégies possibles">' + ''.join(
        f'<div class="stu-flow-lane" data-lane="{route}">{step(item)}'
        + ''.join(f'<div class="stu-flow-lane-extra">{step(extra)}</div>' for extra in extra_steps)
        + '<span class="stu-flow-lane-tail" aria-hidden="true"></span></div>'
        for route, item, extra_steps in branches
    ) + '</div>'


def figure(content, *, trace=False, compact=False):
    mode = ' compact' if compact else ''
    trace_attr = ' data-d3-diagram' if trace else ''
    route_status = '<p class="stu-flow-trace" data-flow-trace aria-live="polite" hidden></p>' if trace else ''
    return (
        f'<div class="stu-flow{mode}" data-flow{trace_attr}>{route_status}{content}'
        '<p class="stu-flow-caption" data-flow-caption aria-live="polite">Sélectionnez un bloc pour lire son rôle.</p></div>'
    )


def diagram(*, compact=False):
    entrance = '' if compact else chain((QUESTION, CLASSIFY, DENSE, TARGETS))
    tail = (D3_BUDGET,) if compact else (D3_BUDGET, D3_GENERATE)
    return figure(entrance + fork(ROUTER, rag_choices(() if compact else (PROTECT,)), tail), trace=True, compact=compact)


def rag_choices(graph_steps):
    return (('vector', VECTOR, ()), ('rerank', RERANK, ()), ('graph', GRAPH, graph_steps))


def fork(decision, branches, tail):
    return ('<div class="stu-flow-center stu-flow-decision">' + step(decision) + '</div>' + lanes(branches)
            + '<div class="stu-flow-center stu-flow-output">' + chain(tail) + '</div>')


def adaptive(entrance, tail=(BUDGET, GENERATE)):
    return figure(chain(entrance[:-1]) + fork(entrance[-1], rag_choices((FUSION,)), tail))


def d2_diagram():
    return adaptive((QUESTION, CLASSIFY, DENSE, RISKS, ROUTER))


def historical_routing(tail):
    return figure(chain((QUESTION, CLASSIFY)) + fork(
        BY_CATEGORY, (('vector', VECTOR, ()), ('graph', GRAPH, ())), tail
    ))


def architecture_gallery():
    figures = (
        ('d3', 'D3 · Routage et protection', diagram()),
        ('d2', 'D2 · Routage par les risques', d2_diagram()),
        ('vector', 'Vector RAG', figure(chain((QUESTION, VECTOR, FIXED, GENERATE)))),
        ('rerank', 'Reranking', figure(chain((QUESTION, DENSE, RERANK, FIXED, GENERATE)))),
        ('graph', 'GraphRAG', figure(chain((QUESTION, DENSE, GRAPH, FIXED, GENERATE)))),
        ('c', 'C · Routage par catégorie', historical_routing((FIXED, GENERATE))),
        ('d1', 'D1 · Validation par LLM', historical_routing((FIXED, D1_CONTEXT, GENERATE))),
        ('v2', 'V2 · Exploration locale', figure(chain((QUESTION, ET25)) + fork(
            GAP, (('vector', KEEP, ()), ('graph', LOCAL, (V2_PROTECT,))), (BUDGET,)
        ))),
        ('budget', 'Budget seul', figure(chain((QUESTION, CLASSIFY, DENSE, RISKS, PLANNED, BUDGET, GENERATE)))),
        ('router', 'Routage seul', adaptive((QUESTION, CLASSIFY, DENSE, RISKS, ROUTER), (FIXED, GENERATE))),
    )
    options = ''.join(f'<option value="{key}">{escape(label)}</option>' for key, label, _ in figures)
    panels = ''.join(
        f'<div data-architecture="{key}" aria-label="{escape(label)}"{"" if key == "d3" else " hidden"}>{markup}</div>'
        for key, label, markup in figures
    )
    return f'<div class="stu-architecture" data-architecture-gallery><label>Architecture <select>{options}</select></label>{panels}</div>'
