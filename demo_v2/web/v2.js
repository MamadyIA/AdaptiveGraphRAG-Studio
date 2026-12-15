'use strict';

const $ = id => document.getElementById(id);
const svgNS = 'http://www.w3.org/2000/svg';
const arms = ['V', 'E', 'P', 'W', 'G', 'G-noHub'];
const domains = {novel: 'Romans', medical: 'Médical'};
const labels = {fact_retrieval: 'Recherche factuelle', complex_reasoning: 'Raisonnement complexe',
  contextual_summarize: 'Synthèse contextuelle', creative_generation: 'Génération créative'};
const reasons = {
  complete: 'Récupération terminée', integrated: 'Compléments intégrés', no_admission: 'Aucun complément admis',
  forbidden_by_decision: 'Exploration non autorisée', deadline_fallback: 'Délai dépassé, retour à ET25',
  acquisition_validation_fallback: 'Acquisition non valide, retour à ET25', integrity_fallback: 'Vérification échouée, retour à ET25',
  execution_binding_fallback: 'Liaison de l’exécution invalide, retour à ET25',
  insufficient_information: 'Décision indéterminée', no_detected_gap: 'Aucune lacune détectée',
  potential_gap_exploration_feasible: 'Lacune potentielle et exploration autorisée',
  potential_gap_no_exploitable_seed: 'Lacune potentielle sans graine exploitable',
  no_reliable_targets: 'Aucune cible fiable', reliable_target_coverage_unknown: 'Couverture des cibles indéterminée',
  all_reliable_targets_covered: 'Cibles fiables couvertes', uncovered_reliable_target_with_scoped_seed_and_budget: 'Cible manquante et graine disponible dans le périmètre',
  no_resolved_seed_with_admissible_incidence: 'Aucune graine résolue reliée par une incidence admissible',
  relevance_unavailable_or_below_floor: 'Pertinence indisponible ou sous le seuil',
  complement_not_established: 'Apport complémentaire non établi', redundant_evidence: 'Preuve redondante',
  replacement_score_unavailable_or_margin_not_met: 'Score de remplacement indisponible ou marge insuffisante',
  token_budget: 'Budget de tokens atteint', arc_budget: 'Plafond d’incidences atteint', depth_cap: 'Profondeur maximale atteinte',
  successor_cap: 'Nombre de successeurs plafonné', admitted_trace_only: 'Candidat transmis au planificateur',
  supporting_provenance: 'Preuve supplémentaire', already_direct: 'Passage déjà dans ET25',
  duplicate_passage_or_anchor: 'Passage ou preuve en double', dominated_state: 'État dominé',
};
const count = new Intl.NumberFormat('fr-FR');
const decimal = new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 1});
const pct = new Intl.NumberFormat('fr-FR', {style: 'percent', maximumFractionDigits: 1});
const phrase = code => reasons[code] || (code ? code.replaceAll('_', ' ') : 'Indisponible');
const showCount = n => n == null ? 'Indisponible' : count.format(n);
const showPct = n => n == null ? 'Indisponible' : pct.format(n);
let study;
let state = {mode: 'archive', available: false, missing: [], loading: false, live: null};

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function svg(tag, attrs, text) {
  const node = document.createElementNS(svgNS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  if (text != null) node.textContent = text;
  return node;
}

function table(headers, values, selected) {
  const node = el('table');
  const head = node.createTHead().insertRow();
  for (const title of headers) {
    const cell = el('th', title);
    cell.scope = 'col';
    head.append(cell);
  }
  const body = node.createTBody();
  for (const data of values) {
    const row = body.insertRow();
    if (data[0] === selected) row.className = 'current';
    data.forEach((value, i) => {
      const cell = el(i === 0 ? 'th' : 'td');
      if (i === 0) cell.scope = 'row';
      if (typeof value === 'object') cell.append(value);
      else cell.textContent = value;
      row.append(cell);
    });
  }
  return node;
}

function notice(text, error = false) {
  $('message').textContent = text;
  $('message').dataset.error = error;
}

function facts(entries) {
  const list = el('dl', null, 'v2-facts');
  for (const [name, value] of entries) {
    const pair = el('div');
    pair.append(el('dt', name), el('dd', value));
    list.append(pair);
  }
  return list;
}

function cases() {
  return study.rows.filter(r => r.arm === 'E' && ($('domain').value === 'all' || r.domain === $('domain').value));
}

function updateCases(wanted = $('case').value) {
  const options = cases().map(row => new Option(`${row.alias} · ${domains[row.domain]} · ${labels[row.label]}`, row.alias));
  $('case').replaceChildren(...options);
  if (options.some(option => option.value === wanted)) $('case').value = wanted;
}

function cohortSummary() {
  const stats = study.summary.arms;
  const tiles = [[study.parameters.evaluation.length, 'Questions historiques'], [arms.length, 'Configurations'],
    [stats.G.authorized, 'Explorations G autorisées'], [stats.G.admitted, 'Compléments G admis']];
  $('headline').replaceChildren(...tiles.map(([value, caption]) => {
    const tile = el('div'); tile.append(el('strong', count.format(value)), el('span', caption)); return tile;
  }));
  const contrasts = study.summary.contrasts.filter(row => row.contrast === 'G minus W' && ['all', 'eligible'].includes(row.scope));
  $('primary-result').textContent = `Même classement et même contexte sur les ${contrasts[0].possible} questions. Les bras adaptatifs ont restitué ET25.`;
  $('contrasts').replaceChildren(...contrasts.map(row => {
    const tr = el('tr');
    const th = el('th', row.scope === 'all' ? `Lot complet (${row.possible})` : `Exploration autorisée (${row.possible})`);
    th.scope = 'row'; tr.append(th, ...[row.gain, row.tie, row.loss].map(x => el('td', count.format(x)))); return tr;
  }));
  $('topology').replaceChildren(table(['Domaine', 'Nœuds', 'Arêtes simples', 'Composantes', 'Degré médian', '99e centile', 'Degré maximal'],
    Object.entries(study.topology).map(([domain, row]) => [domains[domain],
      ...[row.nodes, row.simple_edges, row.components, row.degree_median, row.degree_p99, row.max_degree].map(showCount)])));
}

function renderChart() {
  const metric = $('metric').value;
  const latency = metric === 'ms';
  const rows = study.rows.filter(row => $('domain').value === 'all' || row.domain === $('domain').value);
  const series = arms.map(arm => {
    const values = rows.filter(row => row.arm === arm && row[metric] != null).map(row => row[metric]).sort((a, b) => a - b);
    const center = Math.floor(values.length / 2);
    const value = latency ? (values[center] + values[Math.floor((values.length - 1) / 2)]) / 2
      : values.reduce((a, b) => a + b, 0) / values.length;
    return {arm, value, n: values.length};
  });
  const max = latency ? Math.max(...series.map(item => item.value)) : 1;
  const chart = $('archive-chart');
  chart.replaceChildren();
  series.forEach(({arm, value}, i) => {
    const y = 12 + i * 44;
    const valueLabel = latency ? `${decimal.format(value)} ms` : showPct(value);
    chart.append(svg('text', {x: 0, y: y + 19, class: 'v2-chart-label'}, arm),
      svg('rect', {x: 91, y, width: 422, height: 26, rx: 3, class: 'v2-chart-background'}),
      svg('rect', {x: 91, y, width: max > 0 ? 422 * value / max : 0, height: 26, rx: 3,
        class: `v2-chart-bar${arm === $('arm').value ? ' selected' : ''}`}),
      svg('text', {x: 526, y: y + 19, class: 'v2-chart-value'}, valueLabel));
  });
  const n = series[0].n;
  chart.setAttribute('aria-label', `${latency ? 'Latence médiane' : 'Couverture lexicale'}, ${n} questions. ${series.map(x =>
    `${x.arm} ${latency ? `${decimal.format(x.value)} millisecondes` : showPct(x.value)}`).join(', ')}`);
  $('chart-caption').textContent = latency ? `Médiane sur ${n} questions par configuration. Temps CPU enregistré, préparation commune incluse.`
    : `Moyenne sur ${n} questions par configuration. Recouvrement des mots des preuves archivées.`;
  $('arm-summary').replaceChildren(table(['Bras', 'Questions', 'Lexical rendu', 'Explorations autorisées', 'Compléments admis'],
    arms.map(arm => {
      const subset = rows.filter(row => row.arm === arm);
      const adaptive = subset.some(row => row.eligible !== null);
      const mean = subset.reduce((sum, row) => sum + row.lexical_rendered, 0) / subset.length;
      return [arm, showCount(subset.length), showPct(mean),
        adaptive ? showCount(subset.filter(row => row.eligible).length) : 'Sans objet',
        adaptive ? showCount(subset.reduce((sum, row) => sum + row.changes, 0)) : 'Sans objet'];
    }), $('arm').value));
}

function reasonList(title, values) {
  const block = el('div');
  block.append(el('h3', title));
  const entries = Object.entries(values || {});
  if (!entries.length) { block.append(el('p', 'Aucun événement disponible.', 'v2-muted')); return block; }
  const list = el('ul');
  entries.forEach(([code, value]) => list.append(el('li', `${phrase(code)} (${showCount(value)})`)));
  block.append(list);
  return block;
}

function renderTrace(container, row, archived, events) {
  const entries = [['État', phrase(row.status)], ['Décision', row.decision ? phrase(row.decision) : 'Sans décision adaptative'],
    ['Incidences ou lignes', showCount(row.examined)], ['États visités', showCount(row.visited)],
    ['Passages candidats', showCount(row.candidates)], ['Compléments admis', showCount(row.changes)],
    ['Appels au scoreur', showCount(row.scorer_calls)], ['Tokens rendus', showCount(row.tokens)]];
  if (archived) entries.push(['Lexical · top 10', showPct(row.lexical_at_10)], ['Lexical · rendu', showPct(row.lexical_rendered)]);
  if (row.ms != null) entries.push(['Latence', `${decimal.format(row.ms)} ms`]);
  if (row.iterations != null) entries.push(['Itérations PPR', showCount(row.iterations)], ['Variation totale de masse', showPct(row.stationary_tv)]);
  const messages = [];
  if (row.decision_reason) messages.push(phrase(row.decision_reason));
  if (row.reason && row.reason !== row.status && row.reason !== row.decision_reason) messages.push(phrase(row.reason));
  if (['W', 'G', 'G-noHub'].includes(row.arm) && row.status !== 'integrated') messages.push('Contexte direct ET25 restitué.');
  container.replaceChildren(facts(entries));
  if (messages.length) container.append(el('p', messages.join(' '), 'v2-muted'));
  const lists = el('div', null, 'v2-lists');
  lists.append(reasonList('Admission des candidats', row.admission_reasons),
    reasonList('Limites rencontrées', Object.fromEntries((row.limits || []).map(code => [code, 1]))));
  const lengths = row.path_lengths || row.paths;
  if (Object.keys(lengths || {}).length) {
    lists.append(reasonList('Profondeur des traces', Object.fromEntries(Object.entries(lengths).map(([k, v]) => [`${k} saut(s)`, v]))));
    lists.append(reasonList('Types traversés', row.path_kinds));
  }
  if (events) lists.append(reasonList('Événements d’acquisition', events));
  container.append(lists);
}

function archiveCase() {
  const rows = study.rows.filter(row => row.alias === $('case').value);
  const current = rows.find(row => row.arm === $('arm').value);
  if (!current) return;
  renderTrace($('archive-trace'), current, true);
  $('rank-comparison').replaceChildren(table(['Bras', 'Passages dans l’ordre du classement', 'Passages rendus'],
    arms.map(arm => {
      const row = rows.find(item => item.arm === arm);
      const ranks = el('code', row.rank_aliases.map(id => id.slice(0, 8)).join(' / '));
      ranks.title = row.rank_aliases.join(' / ');
      return [arm, ranks, showCount(row.fitted_count)];
    }), current.arm));
}

function renderGraph(result) {
  const graph = $('graph');
  const data = result.graph;
  const nodes = new Map(data.nodes.map(node => [node.id, node]));
  const seeds = data.seeds.map(id => nodes.get(id));
  const anchor = seeds.length ? seeds : data.nodes.filter(node => node.rank === 1);
  const walked = new Set(data.edges.filter(edge => edge.explored).map(edge => edge.target));
  const groups = [anchor, data.nodes.filter(node => !anchor.includes(node) && (walked.has(node.id) || node.rank)),
    data.nodes.filter(node => !anchor.includes(node) && !walked.has(node.id) && !node.rank)];
  const centers = new Map();
  graph.replaceChildren();
  [0, 1, 2].forEach(i => {
    const rx = [55, 191, 302][i]; const ry = [38, 122, 195][i];
    if (i > 0) graph.append(svg('ellipse', {cx: 360, cy: 230, rx, ry, class: 'v2-orbit'}));
    groups[i].forEach((node, j) => {
      const angle = (2 * Math.PI * j / groups[i].length) - Math.PI / 2;
      centers.set(node.id, groups[i].length === 1 && i === 0 ? [360, 230] :
        [360 + rx * Math.cos(angle), 230 + ry * Math.sin(angle)]);
    });
  });
  for (const edge of data.edges) {
    const [x1, y1] = centers.get(edge.source); const [x2, y2] = centers.get(edge.target);
    const line = svg('line', {x1, y1, x2, y2, class: `v2-edge${edge.explored ? ' explored' : ''}${edge.kind === 'relation' ? ' relation' : ''}`});
    line.append(svg('title', {}, `${edge.explored ? 'Chemin tracé' : 'Voisinage structurel'} · ${edge.predicate || edge.kind}`));
    graph.append(line);
  }
  let active;
  function detail(node, dot) {
    if (active) active.classList.remove('active');
    dot.classList.add('active'); active = dot;
    $('node-detail').replaceChildren(el('strong', node.label), facts([['Degré total G5', showCount(node.degree)],
      ['Type', node.kind === 'entity' ? 'Entité' : 'Passage'], ['Rang', node.rank || 'Non classé'],
      ['Graine affichée', node.seed ? 'Oui' : 'Non'], ['Hub', node.hub ? 'Oui' : 'Non']]));
  }
  data.nodes.forEach(node => {
    const [cx, cy] = centers.get(node.id);
    const dot = svg('circle', {cx, cy, r: 6 + Math.min(10, 1.3 * Math.log2(node.degree + 1)), tabindex: 0, role: 'button',
      class: `v2-node${node.seed ? ' seed' : ''}${node.hub ? ' hub' : ''}${node.rank ? ' ranked' : ''}`,
      'aria-label': `${node.label}, degré ${node.degree}${node.seed ? ', graine' : ''}`});
    dot.append(svg('title', {}, `${node.label} · degré ${node.degree}`));
    dot.addEventListener('click', () => detail(node, dot));
    dot.addEventListener('keydown', event => { if (['Enter', ' '].includes(event.key)) { event.preventDefault(); detail(node, dot); } });
    graph.append(dot);
    if (node.seed) graph.append(svg('text', {x: cx, y: cy - 18, class: 'v2-node-caption'}, node.label.slice(0, 19)));
    if (node === anchor[0]) detail(node, dot);
  });
  $('graph-count').textContent = `${data.nodes.length} nœuds affichés · ${data.edges.length} incidences · extrait du G5`;
  const max = data.path_samples.length;
  const paths = el('ol');
  data.path_samples.forEach(path => paths.append(el('li', `${path.length} saut(s) · ${path.nodes.map(id => nodes.get(id).label).join(' → ')} (${phrase(path.reason)})`)));
  $('path-list').replaceChildren(max ? paths : el('p', 'Aucun chemin d’exploration publié pour ce bras. Les arêtes grises montrent un voisinage structurel.', 'v2-muted'));
  if (['E', 'P'].includes(result.arm)) $('path-list').append(el('p', 'Graines affichées selon la masse de redémarrage ET25, limitées aux six premières.', 'v2-muted'));
}

function showLive(result) {
  $('live-question').textContent = result.question;
  renderGraph(result);
  renderTrace($('live-trace'), result.outcome, false, result.trace_reasons);
  if (result.admission?.length) {
    const details = el('details');
    const wrap = el('div', null, 'v2-scroll');
    wrap.tabIndex = 0;
    wrap.setAttribute('role', 'region');
    wrap.setAttribute('aria-label', 'Décisions par candidat');
    const score = new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 3});
    wrap.append(table(['Passage', 'Motif', 'Cosinus BGE', 'Nouveauté lexicale'], result.admission.map(row => [
      row.passage.slice(0, 8), phrase(row.reason), row.relevance == null ? 'Indisponible' : score.format(row.relevance),
      showPct(row.novelty),
    ])));
    details.append(el('summary', 'Voir les décisions par candidat'), wrap);
    $('live-trace').append(details);
  }
  const passages = result.passages.map(row => {
    const item = el('li');
    item.append(el('strong', `${row.id.slice(0, 8)} · ${row.document} · ${row.fitted ? 'Rendu' : 'Non rendu'}`));
    const text = el('p', `${row.excerpt}${row.truncated ? '…' : ''}`); text.lang = 'en'; item.append(text);
    return item;
  });
  $('live-passages').replaceChildren(...passages);
}

function update() {
  if (!study) return;
  const live = state.mode === 'live';
  $('archive-view').hidden = live;
  $('live-view').hidden = !live;
  $('archive-mode').setAttribute('aria-pressed', !live);
  $('live-mode').setAttribute('aria-pressed', live);
  $('execute').hidden = !live;
  $('execute').disabled = state.loading || !state.available;
  $('domain').disabled = $('case').disabled = $('arm').disabled = state.loading;
  document.querySelectorAll('[data-demo]').forEach(button => { button.disabled = state.loading; });
  renderChart(); archiveCase();
  const selectedResult = state.live?.case === $('case').value && state.live?.arm === $('arm').value;
  $('live-result').hidden = !selectedResult;
  $('live-empty').hidden = selectedResult;
  if (!live) notice('Archive figée · 46 questions historiques · étude exploratoire.');
  else if (state.loading) notice('Calcul local en cours. Le chargement des ressources G5 et BGE peut prendre jusqu’à trois minutes.');
  else if (!state.available) notice(`Exécution indisponible. Ressources manquantes : ${state.missing.join(', ')}.`, true);
  else if (selectedResult) notice(`Exécution locale terminée. Chargement des ressources : ${decimal.format(state.live.setup_ms / 1000)} s.`);
  else notice('Sélectionnez un bras et lancez une seule récupération sur ce cas.');
}

async function get(url, init) {
  const response = await fetch(url, init);
  const body = await response.json();
  if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : body.detail?.message || 'Service indisponible.');
  return body;
}

$('archive-mode').addEventListener('click', () => { state.mode = 'archive'; update(); });
$('live-mode').addEventListener('click', () => { state.mode = 'live'; update(); });
$('domain').addEventListener('change', () => { updateCases(); update(); });
['case', 'arm'].forEach(id => $(id).addEventListener('change', update));
$('metric').addEventListener('change', renderChart);
document.querySelectorAll('[data-demo]').forEach(button => button.addEventListener('click', () => {
  if (!study || state.loading) return;
  const choose = button.dataset.demo;
  const source = study.rows.find(row => row.arm === 'G' && row.eligible && row.limits?.includes('arc_budget'));
  $('domain').value = 'all';
  updateCases(source?.alias);
  $('arm').value = choose === 'baseline' ? 'P' : 'G';
  state.mode = choose === 'hub' ? 'live' : 'archive';
  update(); $('arm').focus();
}));
$('selection').addEventListener('submit', async event => {
  event.preventDefault();
  if (state.mode !== 'live' || !state.available || state.loading) return;
  const selection = {case: $('case').value, arm: $('arm').value};
  state.live = null; state.loading = true; update();
  let error;
  try {
    const result = await get('/api/v2/run', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(selection)});
    showLive(result); state.live = result;
  } catch (exc) { error = exc.message; }
  finally { state.loading = false; update(); if (error && state.mode === 'live') notice(error, true); }
});

Promise.all([get('/api/v2/archive'), get('/api/v2/status').catch(() => ({interactive_available: false, missing: ['diagnostic CPU indisponible']}))])
  .then(([archive, status]) => {
    study = archive;
    state.available = status.interactive_available; state.missing = status.missing;
    updateCases(); cohortSummary(); update();
  }).catch(exc => notice(exc.message, true));
