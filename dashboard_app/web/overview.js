'use strict';

(() => {
  const $ = (id) => document.getElementById(`ov-${id}`);
  const int = new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 0});
  const dec = new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 4});
  const scientific = new Intl.NumberFormat('fr-FR', {notation: 'scientific', maximumFractionDigits: 2});
  const pct = new Intl.NumberFormat('fr-FR', {style: 'percent', maximumFractionDigits: 4});
  const signedPct = new Intl.NumberFormat('fr-FR', {style: 'percent', maximumFractionDigits: 2, signDisplay: 'exceptZero'});
  const signedPoints = new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 2, signDisplay: 'exceptZero'});
  const pairedPoints = new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 3, signDisplay: 'exceptZero'});
  const na = 'Information indisponible';
  const variantNotes = {
    G0: 'G0 relie chaque passage aux entités qu’il mentionne.',
    G1: 'G1 part de G0 et ajoute des relations candidates tirées de la syntaxe.',
    G2: 'G2 part de G1 et écarte les occurrences signalées par les filtres lexicaux.',
    G3: 'G3 ajoute à G2 des unités de texte plus fines pour localiser les mentions.',
    G4: 'G4 relie chaque affirmation retenue à son sujet, à son objet et à l’extrait qui l’étaye.',
    G5: 'G5 forme une branche issue de G1. Il conserve les mentions et enrichit les relations candidates avec spaCy.',
  };
  const make = (tag, text, className) => {
    const element = document.createElement(tag);
    if (text != null) element.textContent = text;
    if (className) element.className = className;
    return element;
  };
  async function read(url) {
    const response = await fetch(url);
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : na);
    return data;
  }
  const text = (id, value) => { $(id).textContent = value; };
  const format = (value, formatter = dec) => value == null ? na : formatter.format(value);
  const metric = (label, value) => {
    const row = make('div');
    row.append(make('dt', label), make('dd', value));
    return row;
  };
  const sections = [...document.querySelectorAll('.ov-section')];
  const presenter = document.getElementById('stu-present');
  let active = 0;
  let fullscreenWasEntered = false;

  function syncPage() {
    const target = document.getElementById(location.hash.slice(1));
    const section = target?.closest('.ov-section') || sections[0];
    active = sections.indexOf(section);
    sections.forEach(item => { item.hidden = item !== section; });
    $('prev').disabled = active === 0;
    $('next').disabled = active === sections.length - 1;
    $('progress').value = active + 1;
    text('progress-label', `Section ${active + 1} sur ${sections.length}`);
    if (target && target !== section) {
      if (target.tagName === 'DETAILS') target.open = true;
      target.scrollIntoView();
    } else {
      requestAnimationFrame(() => window.scrollTo({top: 0, behavior: 'instant'}));
    }
  }
  function step(offset) {
    const section = sections[active + offset];
    if (section) location.hash = section.id;
  }
  const presenting = () => presenter.getAttribute('aria-pressed') === 'true';
  new MutationObserver(() => {
    $('present').hidden = !presenting();
    presenter.textContent = presenting() ? 'Quitter la présentation' : 'Mode présentation';
  }).observe(presenter, {
    attributes: true, attributeFilter: ['aria-pressed'],
  });
  presenter.textContent = 'Mode présentation';
  presenter.addEventListener('click', async () => {
    if (presenting() && document.documentElement.requestFullscreen) {
      try { await document.documentElement.requestFullscreen(); } catch { /* The in-page mode remains available. */ }
    } else if (document.fullscreenElement) {
      await document.exitFullscreen();
    }
  });
  document.addEventListener('fullscreenchange', () => {
    if (document.fullscreenElement) fullscreenWasEntered = true;
    else if (fullscreenWasEntered) {
      fullscreenWasEntered = false;
      if (presenting()) presenter.click();
    }
  });
  document.addEventListener('keydown', (event) => {
    if (!presenting() || event.target.closest('input,select,textarea,[contenteditable]')) return;
    const offsets = {ArrowRight: 1, PageDown: 1, ArrowLeft: -1, PageUp: -1};
    if (event.key in offsets) {
      event.preventDefault();
      step(offsets[event.key]);
    }
  });
  $('prev').addEventListener('click', () => step(-1));
  $('next').addEventListener('click', () => step(1));
  window.addEventListener('hashchange', syncPage);
  syncPage();

  read('/api/overview/method').then(({corpus, classification, parameters}) => {
    for (const [key, value] of Object.entries(corpus)) text(key, format(value, int));
    for (const item of document.querySelectorAll('[data-method]')) item.textContent = parameters[item.dataset.method];
    $('classification').replaceChildren(...classification.map(row => make('p',
      `${row.model === 'tfidf_logreg' ? 'TF-IDF + régression logistique' : 'Classe majoritaire'} · ${row.n} questions · exactitude ${pct.format(row.accuracy)} · F1 macro ${pct.format(row.macro_f1)}`)));
  }).catch(() => {
    for (const id of ['chunks', 'entities', 'classification']) text(id, na);
  });

  function campaignStat(key, value = na) {
    for (const stat of document.querySelectorAll(`[data-d3-stat="${key}"]`)) {
      stat.textContent = value;
      stat.toggleAttribute('data-unavailable', value === na);
    }
  }
  const sampleRatio = (count, total) => total > 0 && Number.isInteger(count)
    ? `${int.format(count)} / ${int.format(total)}` : na;
  const relativeChange = (reference, experiment) => reference > 0 && Number.isFinite(experiment)
    ? signedPct.format((experiment - reference) / reference) : na;
  const pointsChange = (proportion, formatter = signedPoints) => Number.isFinite(proportion)
    ? `${formatter.format(100 * proportion)} pt` : na;

  function paintCampaignResults({cases, arms, paired}) {
    const againstD2 = paired.find(row => row.reference === 'd2' && row.experiment === 'd3');
    const protectedGraphs = paired.find(row => row.reference === 'd3' && row.experiment === 'd3_g5');
    campaignStat('questions', int.format(cases.length));
    campaignStat('routes', sampleRatio(againstD2?.n - againstD2?.route_changed, againstD2?.n));
    campaignStat('changed', format(againstD2?.rendered_set_changed, int));
    campaignStat('changed-total', sampleRatio(againstD2?.rendered_set_changed, againstD2?.n));
    campaignStat('protected', sampleRatio(protectedGraphs?.n - protectedGraphs?.rendered_order_changed, protectedGraphs?.n));
    campaignStat('tokens', relativeChange(arms.vector?.prompt_tokens, arms.d3?.prompt_tokens));
    const baselineOverlap = arms.vector?.evidence_term_overlap;
    const d3Overlap = arms.d3?.evidence_term_overlap;
    if (Number.isFinite(baselineOverlap) && Number.isFinite(d3Overlap)) {
      campaignStat('overlap', pointsChange(d3Overlap - baselineOverlap));
    } else campaignStat('overlap');
    campaignStat('overlap-d2', pointsChange(againstD2?.lexical_delta, pairedPoints));
  }

  read('/api/d3/results').then(data => {
    text('questions', int.format(data.cases.length));
    text('arms', int.format(Object.keys(data.arms).length));
    text('observations', int.format(Object.values(data.arms).reduce((sum, arm) => sum + arm.n, 0)));
    paintCampaignResults(data);
  }).catch(() => {
    for (const id of ['questions', 'arms', 'observations']) text(id, na);
    for (const key of ['questions', 'routes', 'changed', 'changed-total', 'protected', 'tokens', 'overlap', 'overlap-d2']) campaignStat(key);
  });

  let topology = [];
  let network;
  const graphScope = () => $('network-domain').value;
  function graphTotals(rows) {
    const keys = ['nodes', 'simple_edges', 'components'];
    return Object.fromEntries(keys.map(key => [key, rows.length ? rows.reduce((sum, row) => sum + row[key], 0) : null]));
  }
  function paintTopology() {
    const name = document.querySelector('[data-variant][aria-pressed=true]').dataset.variant;
    text('variant-note', variantNotes[name]);
    const rows = topology.filter(row => row.variant === name && (graphScope() === 'all' || row.domain === graphScope()));
    const totals = graphTotals(rows);
    const degree = totals.nodes ? 2 * totals.simple_edges / totals.nodes : null;
    const density = totals.nodes ? degree / (totals.nodes - 1) : null;
    const maximum = rows.length ? Math.max(...rows.map(r => r.max_degree)) : null;
    $('topology').replaceChildren(...[
      ['Sommets', totals.nodes], ['Arêtes simples', totals.simple_edges], ['Composantes connexes', totals.components],
      ['Degré moyen', degree], ['Degré maximal', maximum], ['Densité', density, scientific],
    ].map(([label, value, formatter]) => metric(label, format(value, formatter))));
    if (network) paintHistoricalTopology();
  }
  read('/api/overview/graphs').then(data => {
    topology = data.topology;
    const g5 = graphTotals(topology.filter(row => row.variant === 'G5'));
    const g1 = graphTotals(topology.filter(row => row.variant === 'G1'));
    campaignStat('edges', relativeChange(g1.simple_edges, g5.simple_edges));
    for (const [target, key] of [['nodes', 'nodes'], ['edges', 'simple_edges'], ['components', 'components']]) {
      text(target, format(g5[key], int));
    }
    paintTopology();
  }).catch(() => {
    for (const id of ['nodes', 'edges', 'components']) text(id, na);
    campaignStat('edges');
  });

  function paintCommunity() {
    const entry = network.communities.find(item => item.document === $('community').value);
    text('community-value', entry ? `Louvain G1 · ${entry.communities} communautés · modularité ${dec.format(Number(entry.modularity))} · plus grande communauté ${int.format(entry.largest_community)} nœuds` : na);
  }
  function paintHistoricalTopology() {
    const layout = network.summary.topology.find(row => row.layer === 'full_simple' && row.scope === graphScope());
    const robustness = network.robustness.filter(r => r.pool === 'all' && Number(r.removed_fraction) === .05);
    const leader = network.summary.pagerank.find(r => r.domain === graphScope()) || network.summary.pagerank[0];
    const numberList = make('dl', null, 'ov-stat-grid');
    numberList.append(...[
      ['Degré médian G1', layout?.median_degree], ['Clustering moyen G1', layout?.average_clustering],
      ['Triangles G1', layout?.triangles], ['Corrélation degré–PageRank', leader?.degree_pagerank_spearman],
    ].map(([key, value]) => metric(key, format(value))));
    $('topology-advanced').replaceChildren(numberList);
    $('community').replaceChildren(...network.communities.filter(row => graphScope() === 'all' || row.domain === graphScope())
      .map(row => new Option(row.document, row.document)));
    paintCommunity();
    text('robustness', `G1 global, retrait de 5 % des nœuds. Paires encore connectées · ${robustness.map(r =>
      `${r.strategy === 'random' ? 'aléatoire' : 'ciblé'} ${pct.format(Number(r.connected_pair_retention))}`).join(' · ')}.`);
  }
  read('/api/network-analysis').then(data => { network = data; paintHistoricalTopology(); }).catch(() => text('robustness', na));
  $('community').addEventListener('change', paintCommunity);

  document.addEventListener('overview:network-scope', paintTopology);
  const toy = [[1], [0, 2], [1, 3], [2]];
  const toyNames = ['Passage A', 'Entité X', 'Passage B', 'Passage C'];
  let mass;
  let iteration;
  function paintPpr() {
    const alpha = Number($('alpha').value);
    const seed = Number($('seed').value);
    text('alpha-value', `${pct.format(alpha)} suit les liens · ${pct.format(1 - alpha)} revient à ${toyNames[seed]}`);
    text('ppr-state', `Étape ${iteration} · ${toyNames.map((name, i) => `${name} ${pct.format(mass[i])}`).join(' · ')}`);
    $('ppr-mass').replaceChildren(...mass.flatMap((value, i) => {
      const box = make('div', null, 'ov-ppr-node');
      box.dataset.kind = i === 1 ? 'entity' : 'passage';
      box.toggleAttribute('data-seed', seed === i);
      box.toggleAttribute('data-has-mass', value > 0);
      const meter = make('meter');
      meter.max = 1;
      meter.value = value;
      meter.setAttribute('aria-label', toyNames[i]);
      box.append(make('strong', toyNames[i]), make('span', pct.format(value)), meter);
      if (i === 0) return [box];
      const link = make('span', '⇄', 'ov-ppr-link');
      link.setAttribute('aria-hidden', 'true');
      return [link, box];
    }));
    const ordered = mass.map((value, i) => [value, i]).filter(([, i]) => i !== 1).sort((a, b) => b[0] - a[0]);
    $('ppr-ranking').replaceChildren(...ordered.map(([value, i]) => make('li', `${toyNames[i]} · score ${dec.format(value)}`)));
  }
  function resetPpr() {
    mass = toy.map((_, i) => Number($('seed').value) === i ? 1 : 0);
    iteration = 0;
    paintPpr();
  }
  $('ppr-step').addEventListener('click', () => {
    const alpha = Number($('alpha').value);
    const next = [0, 0, 0, 0];
    next[Number($('seed').value)] = 1 - alpha;
    for (const [i, neighbors] of toy.entries()) {
      for (const j of neighbors) next[j] += alpha * mass[i] / neighbors.length;
    }
    mass = next;
    iteration += 1;
    paintPpr();
  });
  for (const id of ['seed', 'alpha']) $(id).addEventListener('input', resetPpr);
  $('ppr-reset').addEventListener('click', resetPpr);
  resetPpr();
})();
