'use strict';

const byId = (id) => document.getElementById(`d3-${id}`);
const number = new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 2});
const percent = new Intl.NumberFormat('fr-FR', {style: 'percent', maximumFractionDigits: 2});
const precise = new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 4});
const unavailable = 'Information indisponible';
const routeNames = {vector: 'Vector RAG', rerank: 'Reranking', graph: 'GraphRAG'};
const categories = {
  fact_retrieval: 'Recherche factuelle', complex_reasoning: 'Raisonnement complexe',
  contextual_summarize: 'Synthèse contextuelle', creative_generation: 'Génération créative',
};
const riskNames = {
  low_similarity: 'Similarité faible', flat_ranking: 'Classement peu discriminant',
  low_term_coverage: 'Couverture des termes faible', missing_entities: 'Entités absentes',
  uncertain_complexity: 'Classification incertaine', high_redundancy: 'Redondance élevée',
  missing_reliable_entity: 'Cible fiable absente', dispersed_reliable_entities: 'Cibles fiables dispersées',
};
const routeReasons = {
  supplementary_signal_changed_route: 'Les cibles informationnelles déclenchent une autre stratégie que D2.',
  category_and_risks_triggered_escalation: 'La règle D2 de cette catégorie déclenche une recherche complémentaire.',
  no_escalation_signal_for_category: 'Les signaux observés ne déclenchent aucune recherche complémentaire pour cette catégorie.',
};
const reasonNames = {
  duplicate_passage: 'Passage déjà classé',
  no_traceable_candidate_anchor: 'Ancrage non attesté dans le passage',
  near_duplicate: 'Passage trop proche du contexte',
  relevance_below_floor: 'Pertinence sous le seuil',
  no_new_target_or_anchor: 'Aucune cible ou ancre nouvelle',
  complement_limit: 'Maximum de deux compléments atteint',
  appended: 'Ajout en fin de contexte',
  replaced: 'Remplacement hors du préfixe protégé',
  budget_and_indeterminate_relation: 'Budget atteint et couverture relationnelle indéterminée',
  budget_or_protected_slots: 'Budget atteint ou passages protégés',
  replacement_margin: 'Marge de pertinence insuffisante',
  token_budget: 'Proposition hors budget au rendu',
  unique_target_coverage: 'La proposition perd une cible couverte',
};
const armNames = {...routeNames, d2: 'D2 · G1', d3: 'D3 · G1',
  unprotected_g1: 'Fusion D2 · G1, route D3', unprotected_g5: 'Fusion D2 · G5, route D3', d3_g5: 'D3 · G5'};

function node(tag, content, className) {
  const element = document.createElement(tag);
  if (content !== undefined) element.textContent = content;
  if (className) element.className = className;
  return element;
}

async function fetchJSON(url, parameters) {
  const response = await fetch(url, parameters);
  const body = await response.json();
  if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : 'Vérifiez la sélection et les ressources locales.');
  return body;
}

function sources(id, rows, protectedIds = []) {
  byId(id).replaceChildren(...rows.map((source) => {
    const item = node('li');
    const detail = node('details');
    detail.append(node('summary', `[${source.source_id}] ${source.source ?? ''} · ${source.chunk_id}` +
      (protectedIds.includes(source.chunk_id) ? ' · protégé' : '')), node('p', source.text ?? unavailable));
    item.append(detail);
    return item;
  }));
}

function showGraph(result) {
  byId('graph-result').hidden = !result.graph;
  byId('paths').replaceChildren();
  byId('admissions').replaceChildren();
  if (!result.graph) return;
  for (const [id, path] of Object.entries(result.paths)) {
    const detail = node('details');
    detail.open = result.admissions.some(event => event.accepted && event.passage_id === id);
    detail.append(node('summary', `${id} · ${path.length} arête(s)`));
    for (const step of path) {
      const row = node('p', undefined, 'd3-path');
      row.append(node('span', step.from_label, 'd3-node'), node('span', `→ ${step.predicate} →`),
        node('span', step.to_label, 'd3-node'),
        node('small', `${step.passage_id} · caractères ${step.start}–${step.end} · ${step.receipt}`));
      detail.append(row);
    }
    byId('paths').append(detail);
  }
  if (!byId('paths').childElementCount) byId('paths').append(node('p', 'Aucun nouveau passage avec chemin attesté.'));
  if (result.graph_metrics) {
    byId('paths').append(node('p', `PPR · ${result.graph_metrics.iterations} itérations · ${result.graph_metrics.seed_count} passages graines`));
    byId('paths').append(node('p', `Entités appariées à la requête · ${result.graph_metrics.matched_entities.join(', ') || 'aucune'}`));
  }
  if (result.graph_ranking?.length) {
    const ranking = node('details');
    ranking.append(node('summary', 'Classement PPR des passages'));
    const list = node('ol');
    for (const pid of result.graph_ranking) list.append(node('li', pid));
    ranking.append(list, node('p', `Scores PPR par passage · ${unavailable}`));
    byId('paths').append(ranking);
  }
  byId('admissions').replaceChildren(...result.admissions.map((event) => {
    const label = event.accepted ? 'Accepté' : 'Rejeté';
    const score = event.relevance == null ? '' : ` · pertinence ${precise.format(event.relevance)}`;
    const victim = event.victim ? ` · remplace ${event.victim}` : '';
    const novelty = event.accepted ? ` · nouveauté ${precise.format(event.novelty)} · nouvelle ancre ${event.new_anchor ? 'oui' : 'non'}` : '';
    return node('li', `${event.passage_id} · ${label} · ${reasonNames[event.reason]}${score}${victim}${novelty}`,
      event.accepted ? 'd3-accepted' : 'd3-rejected');
  }));
}

function show(result) {
  const listRisks = (risks) => risks.map((key) => riskNames[key]).join(', ') || 'Aucun signal';
  const signals = result.initial_signals;
  const origin = result.origin || 'live';
  const fields = {
    'Catégorie prédite': `${categories[result.classification.predicted_label]} · ${percent.format(result.classification.confidence)}`,
    'Stratégie': `${routeNames[result.route]}${result.graph ? ` · ${result.graph}` : ''}`,
    'Justification': routeReasons[result.route_reason],
    'Route historique D2': routeNames[result.historical_route],
    'Risques historiques D2': listRisks(result.initial_risks),
    'Signaux complémentaires D3': listRisks(result.supplementary_risks),
    'Similarité maximale / écart rangs 1–5': `${precise.format(signals.top_similarity)} / ${precise.format(signals.rank_gap)}`,
    'Couverture des termes / des entités': [signals.term_coverage, signals.entity_coverage].map(
      (value) => value === null ? 'indéterminée' : percent.format(value)).join(' / '),
    'Redondance initiale': percent.format(signals.redundancy_rate),
  };
  byId('selected').textContent = result.question;
  const translation = byId('translation');
  translation.textContent = result.translation ?? '';
  translation.hidden = !result.translation;
  byId('result-title').textContent = origin === 'archive' ? 'Observation archivée D3' : 'Résultat de l’exécution réelle';
  byId('decision').replaceChildren(...Object.entries(fields).flatMap(([key, value]) => [node('dt', key), node('dd', value)]));
  const states = {covered: 'couverte', uncovered: 'absente', unknown: 'indéterminée'};
  byId('targets').replaceChildren(...result.targets_initial.map((target, index) =>
    node('li', `${target.text ?? target.target} · ${target.kind} · ${states[target.state]} → ${states[result.targets_final[index]?.state] ?? unavailable}`)));
  if (!result.targets_initial.length) byId('targets').append(node('li', 'Aucune cible fiable extraite.'));
  const count = result.input_tokens ?? result.retrieval_input_tokens;
  byId('tokens').max = result.budget;
  byId('tokens').value = count;
  byId('token-label').textContent = `${number.format(count)} / ${number.format(result.budget)} tokens`;
  const protectedIds = result.protected || (result.graph ? result.initial_sources.slice(0, 5).map(s => s.chunk_id) : []);
  sources('initial', result.vector_sources || result.initial_sources, protectedIds);
  sources('sources', result.sources, protectedIds);
  byId('ranking').textContent = result.initial_ranking.join(' · ');
  byId('context').textContent = result.context ?? unavailable;
  byId('comparison').hidden = !result.d2;
  if (result.d2) {
    const metrics = {
      'Recouvrement lexical rendu (D2 → D3)': [result.d2.evidence_term_overlap, result.evidence_term_overlap]
        .map(value => value == null ? unavailable : percent.format(value)).join(' → '),
      'Tokens d’entrée (D2 → D3)': `${number.format(result.d2.prompt_tokens)} → ${number.format(result.prompt_tokens)}`,
      'Latence D3 réattribuée': result.latency_s == null ? unavailable : `${number.format(result.latency_s)} s`,
      'Document de référence retrouvé par D3': result.source_hit ? 'oui' : 'non',
      'Indicateur de reranking': result.rerank_replayed ? 'Contexte historique rejoué' : 'Branche recalculée',
    };
    byId('metrics').replaceChildren(...Object.entries(metrics).flatMap(([k, v]) => [node('dt', k), node('dd', v)]));
    sources('d2-sources', result.d2.sources);
  }
  showGraph(result);
  byId('answer').hidden = !result.answer;
  byId('answer-text').textContent = result.answer || '';
  byId('result').hidden = false;
  document.dispatchEvent(new CustomEvent('d3:trace', {detail: {
    route: result.route, name: routeNames[result.route], origin,
    generated: origin !== 'archive' && result.model_calls?.llm === 1,
  }}));
}

let currentMode = 'archive';
let requestId = 0;

function clearResult() {
  byId('result').hidden = true;
  document.dispatchEvent(new CustomEvent('d3:trace'));
}

async function replay() {
  const id = ++requestId;
  const key = byId('archive-case').value;
  const graph = byId('archive-graph').value;
  byId('status').textContent = 'Lecture de l’archive…';
  clearResult();
  try {
    const result = await fetchJSON(`/api/d3/archive/${encodeURIComponent(key)}?graph=${graph}`);
    if (id !== requestId) return;
    show(result);
    byId('status').textContent = `Archive qualifiée · ${key}`;
  } catch (error) {
    if (id === requestId) byId('status').textContent = error.message;
  }
}

function setMode(mode) {
  currentMode = mode;
  ++requestId;
  byId('archive').hidden = mode !== 'archive';
  byId('form').hidden = mode !== 'live';
  byId('mode-archive').setAttribute('aria-pressed', String(mode === 'archive'));
  byId('mode-live').setAttribute('aria-pressed', String(mode === 'live'));
  clearResult();
  byId('status').textContent = '';
  if (mode === 'archive') replay();
}

function toggleCustom() {
  const custom = !byId('case').value;
  byId('custom').hidden = !custom;
  byId('question').required = custom;
}

byId('case').addEventListener('change', toggleCustom);
byId('mode-archive').addEventListener('click', () => setMode('archive'));
byId('mode-live').addEventListener('click', () => setMode('live'));
byId('archive-case').addEventListener('change', replay);
byId('archive-graph').addEventListener('change', replay);
window.addEventListener('overview:d3-case', ({detail}) => {
  let option = [...byId('archive-case').options].find(item => item.value === detail.case);
  if (!option) {
    option = node('option', detail.case);
    option.value = detail.case;
    byId('archive-case').append(option);
  }
  byId('archive-case').value = detail.case;
  setMode('archive');
});
byId('form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const selection = {graph: byId('graph').value, generate: byId('generate').checked};
  const key = byId('case').value;
  if (key) selection.case = key;
  else Object.assign(selection, {question: byId('question').value, domain: byId('domain').value});
  clearResult();
  byId('run').disabled = true;
  byId('status').textContent = 'Exécution CPU en cours…';
  const id = ++requestId;
  try {
    const result = await fetchJSON('/api/d3/run', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(selection)});
    if (id !== requestId) return;
    show(result);
    byId('status').textContent = 'Exécution terminée. Les détails sont affichés ci-dessous.';
  } catch (error) {
    if (id === requestId) byId('status').textContent = error.message;
  } finally {
    byId('run').disabled = false;
  }
});
toggleCustom();
replay();

fetchJSON('/api/d3/cases').then((cases) => {
  for (const item of cases) {
    const option = node('option', `${item.case} · ${item.question}`);
    option.value = item.case;
    byId('case').append(option);
  }
}).catch(() => {
  if (currentMode === 'live') byId('status').textContent = 'La liste historique est indisponible. Vous pouvez saisir une question.';
});

if (byId('results-body')) fetchJSON('/api/d3/results').then(({arms}) => {
  for (const [arm, row] of Object.entries(arms)) {
    const line = node('tr');
    const title = node('th', armNames[arm]);
    title.scope = 'row';
    const latency = row.latency_n ? `${number.format(row.latency_median_s)} s (n = ${row.latency_n})` : 'Indisponible';
    line.append(title, node('td', row.n), node('td', percent.format(row.evidence_term_overlap)),
      node('td', number.format(row.prompt_tokens)), node('td', latency));
    byId('results-body').append(line);
  }
}).catch(() => {
  byId('results-caption').textContent = 'La campagne de récupération est indisponible.';
});
