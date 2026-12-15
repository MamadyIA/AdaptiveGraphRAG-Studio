'use strict';

(() => {
  const $ = (id) => document.getElementById(`ov-${id}`);
  const int = new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 0});
  const dec = new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 4});
  const pct = new Intl.NumberFormat('fr-FR', {style: 'percent', maximumFractionDigits: 4});
  const na = 'Information indisponible';
  const arms = {
    vector: 'Vector RAG', rerank: 'RAG + Reranking', graph: 'GraphRAG G1', d2: 'D2 G1', d3: 'D3 G1',
    unprotected_g1: 'Fusion D2 · G1 à route D3', unprotected_g5: 'Fusion D2 · G5 à route D3', d3_g5: 'D3 G5',
  };
  const variantNotes = {
    G0: 'G0 relie chaque passage aux entités qu’il mentionne.',
    G1: 'G1 part de G0 et ajoute des relations candidates tirées de la syntaxe.',
    G2: 'G2 part de G1 et écarte les occurrences signalées par les filtres lexicaux.',
    G3: 'G3 ajoute à G2 des unités de texte plus fines pour localiser les mentions.',
    G4: 'G4 relie chaque affirmation retenue à son sujet, à son objet et à l’extrait qui l’étaye.',
    G5: 'G5 forme une branche issue de G1. Il conserve les mentions et enrichit les relations candidates avec spaCy.',
  };
  const variantExamples = {
    G0: ['Passage', '↔', 'Entité mentionnée'],
    G1: ['Entité', '↔', 'Entité liée par la syntaxe'],
    G2: ['Entité', '↔', 'Entité reliée après filtrage'],
    G3: ['Passage', '↔', 'Unité de texte', '↔', 'Mention'],
    G4: ['Sujet', '↔', 'Nœud affirmation', '↔', 'Objet'],
    G5: ['Entité', '↔', 'Entité liée par spaCy'],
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
  const finite = (values) => values.filter(Number.isFinite);
  const mean = (values) => {
    const numbers = finite(values);
    return numbers.length ? numbers.reduce((sum, value) => sum + value, 0) / numbers.length : null;
  };
  const median = (values) => {
    const numbers = finite(values).sort((a, b) => a - b);
    const middle = Math.floor(numbers.length / 2);
    return numbers.length ? (numbers.length % 2 ? numbers[middle] : (numbers[middle - 1] + numbers[middle]) / 2) : null;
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

  let results = [];
  const selectedRows = () => results.filter((r) => ($('domain').value === 'all' || r.domain === $('domain').value) &&
    ($('category').value === 'all' || r.category === $('category').value));

  function insight(value, label) {
    const paragraph = make('p');
    paragraph.append(make('strong', value), document.createTextNode(label));
    return paragraph;
  }

  function paintInsights(data) {
    const n = data.cases.length;
    text('questions', int.format(n));
    text('arms', int.format(Object.keys(data.arms).length));
    text('observations', int.format(Object.values(data.arms).reduce((sum, item) => sum + item.n, 0)));
    const contrast = data.paired.find(r => r.reference === 'd2' && r.experiment === 'd3');
    const saving = 1 - data.arms.d3.prompt_tokens / data.arms.vector.prompt_tokens;
    const counts = data.arms.d3.routes;
    $('insights').replaceChildren(
      insight(`${counts.vector} / ${counts.rerank} / ${counts.graph}`, 'Routes Vector RAG / Reranking / GraphRAG, identiques à D2'),
      insight(`${dec.format(contrast.lexical_delta * 100)} point`, `Écart D3 − D2 · ${contrast.rendered_set_changed} ensembles modifiés`),
      insight(pct.format(saving), 'Tokens d’entrée économisés par D3 par rapport à Vector RAG'),
      insight(`${data.arms.d3.accepted} / ${data.arms.d3_g5.accepted}`, 'Complément accepté en G1 et en G5 · même passage'),
    );
    $('ablations').replaceChildren(...data.paired.map(row => make('li',
      `${arms[row.reference]} → ${arms[row.experiment]} · ${row.n} cas · ${row.rendered_set_changed} ensembles modifiés · ${dec.format(row.lexical_delta * 100)} point de recouvrement`)));
  }

  function paintPlot(groups) {
    const metricName = $('result-chart').value;
    const plot = $('results-plot');
    if (metricName === 'tradeoff') {
      const canvas = make('canvas');
      canvas.width = 900;
      canvas.height = 215;
      canvas.setAttribute('aria-label', 'Nuage de points. Les coordonnées sont également disponibles dans le tableau.');
      plot.replaceChildren(canvas);
      const ctx = canvas.getContext('2d');
      const palette = getComputedStyle(document.documentElement);
      const ink = palette.getPropertyValue('--stu-ink');
      const dots = groups.filter(group => Number.isFinite(group.lexical) && Number.isFinite(group.tokens));
      if (!dots.length) return;
      const xs = dots.map(group => group.tokens);
      const ys = dots.map(group => group.lexical);
      const xMin = Math.min(...xs) - 140;
      const xMax = Math.max(...xs) + 190;
      const yMin = Math.min(...ys) - .005;
      const yMax = Math.max(...ys) + .005;
      ctx.strokeStyle = ink;
      ctx.fillStyle = ink;
      ctx.font = '16px system-ui';
      ctx.beginPath();
      ctx.moveTo(56, 18);
      ctx.lineTo(56, 174);
      ctx.lineTo(840, 174);
      ctx.stroke();
      ctx.fillText(pct.format(yMax), 60, 18);
      ctx.fillText(int.format(xMin), 58, 200);
      ctx.fillText(`${int.format(xMax)} tokens`, 732, 200);
      const labeled = [];
      for (const group of dots) {
        const x = 62 + 750 * (group.tokens - xMin) / (xMax - xMin);
        const y = 161 - 137 * (group.lexical - yMin) / (yMax - yMin);
        ctx.fillStyle = palette.getPropertyValue(`--stu-series-${Object.keys(arms).indexOf(group.arm) % 6}`);
        ctx.beginPath();
        ctx.arc(x, y, 6, 0, 2 * Math.PI);
        ctx.fill();
        let labelY = y + 4;
        while (labeled.some(p => Math.abs(p.x - x) < 184 && Math.abs(p.y - labelY) < 17)) labelY += 18;
        labeled.push({x, y: labelY});
        ctx.fillStyle = ink;
        ctx.fillText(group.arm.toUpperCase(), x + 9, labelY);
      }
      return;
    }
    plot.replaceChildren(...groups.map(group => {
      const lexical = metricName === 'lexical';
      const value = lexical ? group.lexical : group.tokens;
      const bar = make('div', null, 'ov-bar');
      const meter = make('meter');
      meter.max = lexical ? 1 : 4096;
      meter.value = value ?? 0;
      meter.setAttribute('aria-label', arms[group.arm]);
      bar.append(make('span', arms[group.arm]), meter, make('strong', format(value, lexical ? pct : dec)));
      return bar;
    }));
  }

  function resultCase() {
    const current = results.filter(row => row.case === $('result-case').value);
    const a = current.find(row => row.arm === 'd2');
    const b = current.find(row => row.arm === 'd3');
    $('open-case').disabled = !a || !b;
    text('case-delta', a && b ? `D3 − D2 · ${dec.format((b.evidence_term_overlap - a.evidence_term_overlap) * 100)} point · ${int.format(b.prompt_tokens - a.prompt_tokens)} tokens` : na);
  }
  function paintResults() {
    const subset = selectedRows();
    const armNames = Object.keys(arms).slice(0, $('result-view').value === 'all' ? 8 : 5);
    const groups = armNames.map(arm => {
      const values = subset.filter(row => row.arm === arm);
      const latency = finite(values.map(r => r.latency_s));
      return {arm, n: values.length, lexical: mean(values.map(r => r.evidence_term_overlap)),
        tokens: mean(values.map(r => r.prompt_tokens)), latency: median(latency), latencyN: latency.length};
    });
    text('results-count', `${groups[0].n} questions · ${subset.length} observations sur huit bras`);
    $('results-body').replaceChildren(...groups.map(group => {
      const row = make('tr');
      const label = make('th', arms[group.arm]);
      label.scope = 'row';
      const latency = group.latencyN ? `${dec.format(group.latency)} s (n = ${group.latencyN})` : na;
      row.append(label, make('td', group.n), make('td', format(group.lexical, pct)),
        make('td', format(group.tokens)), make('td', latency));
      return row;
    }));
    const lastCase = $('result-case').value;
    $('result-case').replaceChildren(...subset.filter(r => r.arm === 'd3').map(row => new Option(row.case, row.case)));
    if ([...$('result-case').options].some(item => item.value === lastCase)) $('result-case').value = lastCase;
    resultCase();
    paintPlot(groups);
  }
  for (const id of ['domain', 'category', 'result-view', 'result-chart']) $(id).addEventListener('change', paintResults);
  $('result-case').addEventListener('change', resultCase);
  $('open-case').addEventListener('click', () => {
    location.hash = 'demonstration';
    window.dispatchEvent(new CustomEvent('overview:d3-case', {detail: {case: $('result-case').value}}));
  });
  read('/api/d3/results').then(paintInsights).catch(() => {
    for (const id of ['questions', 'arms', 'observations']) text(id, na);
  });
  read('/api/d3/observations').then(rows => { results = rows; paintResults(); }).catch(() => text('results-count', na));

  let topology = [];
  let network;
  const graphScope = () => $('network-domain').value;
  function graphTotals(rows) {
    const keys = ['nodes', 'simple_edges', 'components'];
    return Object.fromEntries(keys.map(key => [key, rows.length ? rows.reduce((sum, row) => sum + row[key], 0) : null]));
  }
  function paintTopology() {
    const name = $('graph').value;
    for (const button of document.querySelectorAll('[data-variant]')) {
      button.setAttribute('aria-pressed', String(button.dataset.variant === name));
    }
    text('variant-note', variantNotes[name]);
    $('variant-example').replaceChildren(...variantExamples[name].map(label => make('span', label,
      label === '↔' ? 'ov-variant-edge' : 'ov-variant-node')));
    const rows = topology.filter(row => row.variant === name && (graphScope() === 'all' || row.domain === graphScope()));
    const totals = graphTotals(rows);
    const degree = totals.nodes ? 2 * totals.simple_edges / totals.nodes : null;
    const density = totals.nodes ? degree / (totals.nodes - 1) : null;
    const maximum = rows.length ? Math.max(...rows.map(r => r.max_degree)) : null;
    $('topology').replaceChildren(...[
      ['Sommets', totals.nodes], ['Arêtes simples', totals.simple_edges], ['Composantes connexes', totals.components],
      ['Degré moyen', degree], ['Degré maximal', maximum], ['Densité', density],
    ].map(([label, value]) => metric(label, format(value))));
    if (network) paintHistoricalTopology();
  }
  read('/api/overview/graphs').then(data => {
    topology = data.topology;
    const g5 = graphTotals(topology.filter(row => row.variant === 'G5'));
    for (const [target, key] of [['nodes', 'nodes'], ['edges', 'simple_edges'], ['components', 'components']]) {
      text(target, format(g5[key], int));
    }
    paintTopology();
  }).catch(() => {
    for (const id of ['nodes', 'edges', 'components']) text(id, na);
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

  const canvas = $('neighborhood');
  const context = canvas.getContext('2d');
  let nearby;
  let zoom = 1;
  let panX = 0;
  let panY = 0;
  let drag;
  let lastNodes = [];
  let requestNumber = 0;

  function paintNeighborhood() {
    const {width, height} = canvas;
    context.clearRect(0, 0, width, height);
    if (!nearby) return;
    const styles = getComputedStyle(document.documentElement);
    const center = [width / 2 + panX, height / 2 + panY];
    const ring = nearby.neighbors.slice(0, 12);
    lastNodes = ring.map((item, i) => {
      const angle = i * 2 * Math.PI / ring.length - Math.PI / 2;
      return {item, x: center[0] + Math.cos(angle) * 205 * zoom, y: center[1] + Math.sin(angle) * 115 * zoom};
    });
    context.font = '14px system-ui';
    for (const {x, y, item} of lastNodes) {
      context.strokeStyle = styles.getPropertyValue('--stu-control-border');
      context.setLineDash(item.edge === 'syntax' ? [4, 4] : []);
      context.beginPath();
      context.moveTo(...center);
      context.lineTo(x, y);
      context.stroke();
      context.setLineDash([]);
      context.fillStyle = styles.getPropertyValue(item.kind === 'chunk' ? '--stu-series-5' : '--stu-series-0');
      if (item.kind === 'chunk') context.fillRect(x - 6, y - 6, 12, 12);
      else {
        context.beginPath();
        context.arc(x, y, 6, 0, Math.PI * 2);
        context.fill();
      }
      context.fillStyle = styles.getPropertyValue('--stu-ink');
      context.textAlign = 'center';
      const label = item.kind === 'chunk' ? `Passage ${item.label.split(':').at(-1)}` : item.label;
      context.fillText(label.length > 24 ? `${label.slice(0, 23)}…` : label, x, y + 21);
    }
    context.fillStyle = styles.getPropertyValue('--stu-accent');
    context.beginPath();
    context.arc(...center, 10, 0, Math.PI * 2);
    context.fill();
    context.fillStyle = styles.getPropertyValue('--stu-ink');
    context.textAlign = 'center';
    context.fillText(nearby.center.label, center[0], center[1] - 15);
  }

  async function inspect(item) {
    const target = $('passage');
    target.replaceChildren(make('strong', item.label));
    target.closest('details').open = true;
    if (item.proof?.evidence) target.append(make('blockquote', item.proof.evidence));
    if (!item.passage) {
      if (item.kind === 'entity') loadNeighbors(item.id);
      return;
    }
    try {
      const passage = await read(`/api/graph-lab/chunk/${encodeURIComponent(item.passage)}`);
      target.append(make('p', passage.id), make('p', passage.text));
    } catch (error) {
      target.append(make('p', error.message));
    }
  }
  function graphParams() {
    return new URLSearchParams({graph: $('graph').value, domain: graphScope()});
  }
  async function loadNeighbors(entity) {
    if (!entity) return;
    const current = ++requestNumber;
    text('network-status', 'Lecture du voisinage…');
    try {
      const params = graphParams();
      params.set('entity', entity);
      const data = await read(`/api/overview/neighbors?${params}`);
      if (current !== requestNumber) return;
      nearby = data;
      zoom = 1;
      panX = panY = 0;
      paintNeighborhood();
      text('network-status', `${data.center.label} · degré ${int.format(data.center.degree)} · ${data.neighbors.length} liens dans la liste, jusqu’à 12 dessinés`);
      $('neighbors').replaceChildren(...data.neighbors.map(item => {
        const li = make('li');
        const button = make('button', `${item.label} · ${item.edge === 'syntax' ? 'relation candidate' : item.edge}`);
        button.type = 'button';
        button.addEventListener('click', () => inspect(item));
        li.append(button);
        return li;
      }));
    } catch (error) {
      if (current === requestNumber) text('network-status', error.message);
    }
  }
  async function search() {
    const current = ++requestNumber;
    text('network-status', 'Recherche dans le graphe vérifié…');
    const params = graphParams();
    params.set('q', $('entity-query').value);
    nearby = null;
    $('neighbors').replaceChildren();
    $('passage').replaceChildren();
    paintNeighborhood();
    try {
      const {entities} = await read(`/api/overview/neighbors?${params}`);
      if (current !== requestNumber) return;
      $('entity').replaceChildren(...entities.map(item => new Option(`${item.label} · ${item.source}`, item.id)));
      if (entities.length) loadNeighbors($('entity').value);
      else text('network-status', 'Aucune entité dans ce périmètre.');
    } catch (error) {
      if (current === requestNumber) text('network-status', error.message);
    }
  }
  $('entity-form').addEventListener('submit', event => { event.preventDefault(); search(); });
  $('entity').addEventListener('change', () => loadNeighbors($('entity').value));
  for (const id of ['graph', 'network-domain']) $(id).addEventListener('change', () => { paintTopology(); search(); });
  for (const button of document.querySelectorAll('[data-variant]')) button.addEventListener('click', () => {
    $('graph').value = button.dataset.variant;
    paintTopology();
    search();
  });
  $('zoom-in').addEventListener('click', () => { zoom = Math.min(3, zoom * 1.2); paintNeighborhood(); });
  $('zoom-out').addEventListener('click', () => { zoom = Math.max(.45, zoom / 1.2); paintNeighborhood(); });
  $('zoom-reset').addEventListener('click', () => { zoom = 1; panX = panY = 0; paintNeighborhood(); });
  function canvasPoint(event) {
    const rect = canvas.getBoundingClientRect();
    return {x: (event.clientX - rect.left) * canvas.width / rect.width, y: (event.clientY - rect.top) * canvas.height / rect.height};
  }
  canvas.addEventListener('pointerdown', event => {
    drag = {...canvasPoint(event), startX: panX, startY: panY};
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener('pointermove', event => {
    if (!drag) return;
    const point = canvasPoint(event);
    panX = drag.startX + point.x - drag.x;
    panY = drag.startY + point.y - drag.y;
    paintNeighborhood();
  });
  canvas.addEventListener('pointerup', event => {
    if (!drag) return;
    const point = canvasPoint(event);
    if (Math.hypot(point.x - drag.x, point.y - drag.y) < 6) {
      const selected = lastNodes.find(item => Math.hypot(item.x - point.x, item.y - point.y) < 14);
      if (selected) inspect(selected.item);
    }
    drag = null;
  });
  canvas.addEventListener('pointercancel', () => { drag = null; });
  new MutationObserver(() => { paintNeighborhood(); if (results.length) paintResults(); }).observe(document.documentElement, {
    attributes: true, attributeFilter: ['data-theme'],
  });
  search();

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
