'use strict';

(() => {
  const get = id => document.getElementById(`ov-${id}`);
  const types = {entity: 'Entité', chunk: 'Passage', unit: 'Unité textuelle', claim: 'Affirmation'};
  const relations = {
    mention: 'Mention', syntax: 'Relation candidate', unit_in: 'Unité d’un passage',
    unit_mention: 'Mention dans une unité', claim_subject: 'Sujet d’une affirmation',
    claim_object: 'Objet d’une affirmation', claim_evidence: 'Preuve d’une affirmation',
  };
  const colors = {entity: '--stu-series-1', chunk: '--stu-series-5', unit: '--stu-series-3', claim: '--stu-series-2'};
  const canvas = get('neighborhood');
  const drawing = canvas.getContext('2d');
  const explorer = get('neighborhood-title').closest('section');
  const section = document.getElementById('reseaux');
  const buttons = [...document.querySelectorAll('[data-variant]')];
  const endpoint = '/api/overview/subgraph';
  let graph = 'G5';
  let view;
  let documents = [];
  let loadRequest;
  let searchRequest;
  let detailRequest = 0;
  let inspectedNode = null;
  let inspectedEdge = null;
  let positions = new Map();
  let placedNodes = [];
  let segments = [];
  let zoom = 1;
  let pan = {x: 0, y: 0};
  let pointer;
  let frame = null;

  const pointLabel = node => node.kind === 'chunk' ? `Passage ${node.label.split(':').at(-1)}`
    : node.kind === 'unit' ? `Unité ${node.label.match(/\[(.*?)\]/)?.[1] ?? node.id}` : node.label;
  const edgeKey = edge => `${edge.u}:${edge.v}:${edge.kind}`;
  const item = (tag, text) => {
    const element = document.createElement(tag);
    element.textContent = text;
    return element;
  };
  async function read(path, params, signal) {
    const response = await fetch(`${endpoint}${path}?${new URLSearchParams(params)}`, {signal});
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Graphe indisponible.');
    return data;
  }
  const scope = () => ({graph, domain: get('network-domain').value, source: get('network-source').value});

  function updateDocuments() {
    const current = get('network-source').value;
    const domain = get('network-domain').value;
    const options = documents.filter(doc => domain === 'all' || doc.domain === domain);
    get('network-source').replaceChildren(new Option('Tous les documents', ''),
      ...options.map(doc => new Option(doc.source, doc.source)));
    if (options.some(doc => doc.source === current)) get('network-source').value = current;
  }
  function clearInspection() {
    detailRequest += 1;
    inspectedNode = inspectedEdge = null;
    get('network-detail').replaceChildren();
    get('network-reseed').hidden = true;
  }
  function setStats(data, limit) {
    const counts = Object.fromEntries(Object.keys(types).map(kind => [kind, 0]));
    for (const node of data.nodes) counts[node.kind] += 1;
    const stats = [
      ['Nœuds', `${data.nodes.length} / ${limit}`],
      ['Relations visibles', data.edges.length],
      ['Entités et passages', `${counts.entity} et ${counts.chunk}`],
      ['Unités et affirmations', `${counts.unit} et ${counts.claim}`],
    ];
    get('subgraph-stats').replaceChildren(...stats.map(([name, value]) => {
      const box = document.createElement('div');
      box.append(item('dt', name), item('dd', value));
      return box;
    }));
  }

  function layout(nodes, edges) {
    const occupied = [...positions.values()];
    const parents = new Map();
    for (const edge of edges) {
      for (const [id, neighbor] of [[edge.u, edge.v], [edge.v, edge.u]]) {
        if (!parents.has(id)) parents.set(id, []);
        parents.get(id).push(neighbor);
      }
    }
    for (const node of nodes) {
      if (positions.has(node.id)) continue;
      if (node.level === 0) {
        const center = {x: 0, y: 0};
        positions.set(node.id, center);
        occupied.push(center);
        continue;
      }
      const angles = 96;
      const rings = node.level === 1 ? [.42, .61] : [.71, .88];
      const parent = (parents.get(node.id) || []).map(id => positions.get(id))
        .find(point => point && point.x ** 2 + point.y ** 2 > .01);
      const preferred = parent ? Math.atan2(parent.y, parent.x) : node.id * 2.399963;
      let best;
      let bestScore = -Infinity;
      for (const radius of rings) {
        for (let index = 0; index < angles; index += 1) {
          const angle = index * 2 * Math.PI / angles;
          const candidate = {x: radius * Math.cos(angle), y: radius * Math.sin(angle)};
          let clearance = 1;
          for (const other of occupied) {
            clearance = Math.min(clearance, (other.x - candidate.x) ** 2 + (other.y - candidate.y) ** 2);
          }
          const score = Math.sqrt(clearance) + .035 * Math.cos(angle - preferred);
          if (score > bestScore) {
            best = candidate;
            bestScore = score;
          }
        }
      }
      positions.set(node.id, best);
      occupied.push(best);
    }
  }

  function resetCamera() {
    zoom = 1;
    pan = {x: 0, y: 0};
  }
  function paint() {
    frame = null;
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!width || !height) return;
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) {
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
    }
    drawing.setTransform(ratio, 0, 0, ratio, 0, 0);
    drawing.clearRect(0, 0, width, height);
    placedNodes = [];
    segments = [];
    if (!view) return;
    const styles = getComputedStyle(document.documentElement);
    const color = name => styles.getPropertyValue(name).trim();
    const presenting = document.documentElement.hasAttribute('data-presentation');
    const focusedNode = inspectedNode ?? view.center.id;
    const changes = view.changes;
    const addedNodes = new Set(changes?.added_nodes);
    const addedEdges = new Set(changes?.added_edges.map(edgeKey));
    const currentIds = new Set(view.nodes.map(node => node.id));
    const projected = new Map();
    const ghosts = (changes?.previous_nodes ?? []).filter(node => !currentIds.has(node.id));
    for (const node of [...ghosts, ...view.nodes]) {
      const point = positions.get(node.id);
      if (!point) continue;
      projected.set(node.id, {
        node, ghost: !currentIds.has(node.id), removed: node.removed,
        x: width / 2 + pan.x + point.x * width * .46 * zoom,
        y: height / 2 + pan.y + point.y * height * .46 * zoom,
      });
    }
    const gone = changes?.removed_edges ?? [];
    const drawn = [...gone.map(edge => ({edge, removed: true})), ...view.edges.map(edge => ({edge, removed: false}))];
    const pairs = new Map();
    for (const entry of drawn) {
      const {edge} = entry;
      const pair = [edge.u, edge.v].sort((a, b) => a - b).join(':');
      if (!pairs.has(pair)) pairs.set(pair, []);
      pairs.get(pair).push(entry);
    }
    for (const group of pairs.values()) {
      group.forEach(({edge, removed}, i) => {
        const a = projected.get(edge.u);
        const b = projected.get(edge.v);
        if (!a || !b) return;
        const distance = Math.hypot(b.x - a.x, b.y - a.y) || 1;
        const offset = (i - (group.length - 1) / 2) * 4;
        const dx = (b.y - a.y) * offset / distance;
        const dy = (a.x - b.x) * offset / distance;
        const from = {x: a.x + dx, y: a.y + dy};
        const to = {x: b.x + dx, y: b.y + dy};
        const added = addedEdges.has(edgeKey(edge));
        const selected = inspectedEdge === edgeKey(edge);
        const incident = edge.u === focusedNode || edge.v === focusedNode;
        drawing.strokeStyle = color(selected ? '--stu-focus' : removed ? '--stu-error'
          : added ? '--stu-success' : incident ? '--stu-accent' : '--stu-control-border');
        drawing.globalAlpha = selected || removed || added || incident ? .95 : inspectedNode !== null ? .21 : .42;
        drawing.lineWidth = selected ? 3 : removed || added || incident ? 1.8 : 1;
        drawing.setLineDash(removed ? [6, 4] : edge.kind === 'syntax' ? [2, 3] : []);
        drawing.beginPath();
        drawing.moveTo(from.x, from.y);
        drawing.lineTo(to.x, to.y);
        drawing.stroke();
        segments.push({edge, from, to, removed});
      });
    }
    drawing.setLineDash([]);
    const labels = [];
    const annotated = new Set([view.center.id, inspectedNode]);
    const order = [...projected.values()].sort((a, b) => Number(annotated.has(b.node.id)) - Number(annotated.has(a.node.id))
      || a.node.level - b.node.level);
    const labelLimit = width < 640 ? 10 : 21;
    const nodeRadius = view.nodes.length > 100 ? 4 : 5.6;
    for (const entry of order) {
      const {node, x, y, ghost, removed} = entry;
      const marked = annotated.has(node.id);
      const radius = marked ? nodeRadius + 2.5 : nodeRadius;
      const added = addedNodes.has(node.id);
      placedNodes.push({...entry, radius});
      drawing.globalAlpha = ghost ? .62 : 1;
      drawing.fillStyle = color(removed ? '--stu-error' : colors[node.kind]);
      drawing.strokeStyle = color(removed ? '--stu-error' : added ? '--stu-success' : '--stu-accent');
      drawing.beginPath();
      if (node.kind === 'chunk') drawing.rect(x - radius, y - radius, radius * 2, radius * 2);
      else if (node.kind === 'unit' || node.kind === 'claim') {
        const corners = node.kind === 'unit' ? 4 : 3;
        for (let index = 0; index < corners; index += 1) {
          const angle = index * 2 * Math.PI / corners - Math.PI / 2;
          drawing.lineTo(x + Math.cos(angle) * (radius + 1), y + Math.sin(angle) * (radius + 1));
        }
        drawing.closePath();
      } else drawing.arc(x, y, radius, 0, 2 * Math.PI);
      if (ghost) {
        drawing.lineWidth = 1.7;
        drawing.stroke();
      } else drawing.fill();
      if (marked || added) {
        drawing.beginPath();
        drawing.arc(x, y, radius + 3, 0, 2 * Math.PI);
        drawing.lineWidth = 2;
        drawing.stroke();
      }
      if ((ghost && !marked) || (labels.length >= labelLimit && !marked)) continue;
      const size = presenting ? (marked ? 17 : 14) : (marked ? 14 : 12);
      drawing.font = `${marked ? 'bold ' : ''}${size}px system-ui`;
      const label = pointLabel(node);
      const short = label.length > 27 ? `${label.slice(0, 26)}…` : label;
      const labelWidth = drawing.measureText(short).width + 8;
      const left = x - labelWidth / 2;
      const labelHeight = size + 5;
      const top = y - radius - labelHeight - 3;
      if (left < 0 || left + labelWidth > width || top < 0 ||
          labels.some(box => left < box.right && left + labelWidth > box.left && top < box.bottom && top + labelHeight > box.top)) continue;
      labels.push({left, right: left + labelWidth, top, bottom: top + labelHeight});
      drawing.fillStyle = color('--stu-inset');
      drawing.fillRect(left, top, labelWidth, labelHeight);
      drawing.fillStyle = color('--stu-ink');
      drawing.textAlign = 'center';
      drawing.fillText(short, x, top + size + 1);
    }
    drawing.globalAlpha = 1;
  }
  function redraw() {
    if (frame === null) frame = requestAnimationFrame(paint);
  }

  function showComparison(changes) {
    const target = get('network-diff');
    target.hidden = !changes;
    target.replaceChildren();
    if (!changes) return;
    const removedNodes = changes.previous_nodes.filter(node => node.removed).length;
    target.append(item('strong', `${changes.from} → ${graph}`), ' · ',
      item('span', `+ ${changes.added_nodes.length} nœuds, ${changes.added_edges.length} relations`), ' · ',
      item('span', `− ${removedNodes} nœuds, ${changes.removed_edges.length} relations`),
      ' dans les voisinages comparés');
  }

  async function load(seed, compare) {
    loadRequest?.abort();
    const request = new AbortController();
    loadRequest = request;
    clearInspection();
    explorer.setAttribute('aria-busy', 'true');
    get('network-status').textContent = 'Lecture du graphe vérifié…';
    const scopeValues = scope();
    const limit = get('network-limit').value;
    const params = {...scopeValues, limit, depth: get('network-depth').value,
      kind: get('network-kind').value, relation: get('network-relation').value};
    if (seed != null) params.seed = seed;
    if (compare) params.compare = compare;
    try {
      const data = await read('', params, request.signal);
      if (request.signal.aborted) return;
      if (view?.center.id !== data.center.id) {
        positions = new Map();
        resetCamera();
      }
      const visibleIds = new Set([...data.nodes, ...(data.changes?.previous_nodes ?? [])].map(node => node.id));
      positions = new Map([...positions].filter(([id]) => visibleIds.has(id)));
      view = data;
      documents = data.documents;
      updateDocuments();
      layout(data.nodes, data.edges);
      layout(data.changes?.previous_nodes ?? [], data.changes?.removed_edges ?? []);
      const byId = new Map(data.nodes.map(node => [node.id, node]));
      get('network-node').replaceChildren(new Option('Sélectionner un nœud', ''), ...data.nodes.map(node =>
        new Option(`${pointLabel(node)} · ${types[node.kind]}`, node.id)));
      get('network-edge').replaceChildren(new Option('Sélectionner une relation', ''), ...data.edges.map((edge, index) =>
        new Option(`${pointLabel(byId.get(edge.u))} ↔ ${pointLabel(byId.get(edge.v))} · ${relations[edge.kind]}`, index)));
      setStats(data, limit);
      showComparison(data.changes);
      canvas.dataset.variant = data.variant;
      canvas.dataset.center = data.center.id;
      canvas.dataset.domain = scopeValues.domain;
      const relocated = seed != null && Number(seed) !== data.center.id ? ' · point de départ adapté au périmètre' : '';
      get('network-status').textContent = `${data.variant} · ${pointLabel(data.center)} · ${data.center.source} · degré ${data.center.degree} · ${data.nodes.length} nœuds visibles${relocated}`;
    } catch (error) {
      if (request.signal.aborted) return;
      view = null;
      delete canvas.dataset.variant;
      delete canvas.dataset.center;
      delete canvas.dataset.domain;
      showComparison(null);
      for (const id of ['subgraph-stats', 'network-node', 'network-edge']) get(id).replaceChildren();
      get('network-status').textContent = error.message;
    } finally {
      if (!request.signal.aborted) {
        loadRequest = null;
        explorer.removeAttribute('aria-busy');
        redraw();
      }
    }
  }

  function details(proofs, target) {
    if (!proofs.length) target.append(item('p', 'Provenance textuelle indisponible.'));
    for (const proof of proofs) {
      const offsets = proof.start == null ? '' : ` · caractères ${proof.start}–${proof.end}`;
      target.append(item('p', [proof.passage + offsets, proof.predicate, proof.rule].filter(Boolean).join(' · ')));
      if (proof.text) target.append(item('blockquote', proof.text));
    }
  }
  async function inspect(path, params, named, sourceGraph) {
    const sequence = ++detailRequest;
    const target = get('network-detail');
    target.replaceChildren(item('strong', `${named} · ${sourceGraph}`));
    target.closest('details').open = true;
    get('network-reseed').hidden = inspectedNode === null || sourceGraph !== graph;
    redraw();
    try {
      const data = await read(path, {graph: sourceGraph, ...params});
      if (sequence !== detailRequest) return;
      if (data.endpoints) {
        for (const node of data.endpoints) {
          target.append(item('p', `${pointLabel(node)} · ${node.source} · degré réseau ${node.degree}`));
        }
      } else {
        const neighbors = new Set(view.edges.filter(edge => edge.u === data.id || edge.v === data.id)
          .map(edge => edge.u === data.id ? edge.v : edge.u));
        target.append(item('p', `${types[data.kind]} · ${data.domain === 'medical' ? 'Medical' : 'Novel'} · ${data.source}`),
          item('p', `Degré réseau ${data.degree} · ${neighbors.size} voisins affichés`));
      }
      details(data.proof, target);
    } catch (error) {
      if (sequence === detailRequest) target.append(item('p', error.message));
    }
  }
  function inspectNode(node, ghost = false) {
    inspectedNode = node.id;
    inspectedEdge = null;
    get('network-node').value = ghost ? '' : node.id;
    get('network-edge').value = '';
    inspect('/node', {id: node.id}, pointLabel(node), ghost ? view.changes.from : graph);
  }
  function inspectEdge(edge, removed = false) {
    inspectedNode = null;
    inspectedEdge = edgeKey(edge);
    get('network-node').value = '';
    get('network-edge').value = removed ? '' : view.edges.indexOf(edge);
    inspect('/edge', edge, relations[edge.kind], removed ? view.changes.from : graph);
  }

  function changeZoom(multiplier) {
    zoom = Math.max(.45, Math.min(5, zoom * multiplier));
    redraw();
  }
  function at(event) {
    const rect = canvas.getBoundingClientRect();
    return {x: event.clientX - rect.left, y: event.clientY - rect.top};
  }
  function segmentDistance(point, {from, to}) {
    const dx = to.x - from.x;
    const dy = to.y - from.y;
    const t = Math.min(1, Math.max(0, ((point.x - from.x) * dx + (point.y - from.y) * dy) / (dx * dx + dy * dy || 1)));
    return Math.hypot(point.x - from.x - t * dx, point.y - from.y - t * dy);
  }
  canvas.addEventListener('pointerdown', event => {
    if (event.button !== 0 || !view) return;
    pointer = {point: at(event), originalPan: {...pan}, moved: false};
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener('pointermove', event => {
    if (!pointer) return;
    const point = at(event);
    const dx = point.x - pointer.point.x;
    const dy = point.y - pointer.point.y;
    if (Math.hypot(dx, dy) > 4) pointer.moved = true;
    if (pointer.moved) {
      pan = {x: pointer.originalPan.x + dx, y: pointer.originalPan.y + dy};
      redraw();
    }
  });
  canvas.addEventListener('pointerup', event => {
    if (!pointer) return;
    const point = at(event);
    if (!pointer.moved && view && !loadRequest) {
      let best = null;
      let distance = Infinity;
      for (const entry of placedNodes) {
        const d = Math.hypot(point.x - entry.x, point.y - entry.y);
        if (d <= entry.radius + 4 && d < distance) {
          best = entry;
          distance = d;
        }
      }
      if (best) inspectNode(best.node, best.ghost);
      else {
        distance = 6;
        for (const entry of segments) {
          const d = segmentDistance(point, entry);
          if (d < distance) {
            best = entry;
            distance = d;
          }
        }
        if (best) inspectEdge(best.edge, best.removed);
      }
    }
    pointer = null;
  });
  canvas.addEventListener('pointercancel', () => { pointer = null; });
  canvas.addEventListener('wheel', event => {
    if (!event.ctrlKey) return;
    event.preventDefault();
    changeZoom(event.deltaY < 0 ? 1.18 : 1 / 1.18);
  }, {passive: false});
  canvas.addEventListener('keydown', event => {
    const directions = {ArrowUp: [0, -32], ArrowDown: [0, 32], ArrowLeft: [-32, 0], ArrowRight: [32, 0]};
    if (event.key === '+' || event.key === '-') changeZoom(event.key === '+' ? 1.2 : 1 / 1.2);
    else if (event.key === 'Home') { resetCamera(); redraw(); }
    else if (directions[event.key]) {
      const [x, y] = directions[event.key];
      pan.x += x;
      pan.y += y;
      redraw();
    } else return;
    event.preventDefault();
    event.stopPropagation();
  });

  function clearSearch() {
    searchRequest?.abort();
    get('search-results').hidden = true;
    get('search-status').hidden = true;
    get('entity').replaceChildren();
  }
  get('entity-form').addEventListener('submit', async event => {
    event.preventDefault();
    const query = get('entity-query').value.trim();
    if (!query) return;
    clearSearch();
    const request = new AbortController();
    searchRequest = request;
    const status = get('search-status');
    status.hidden = false;
    status.textContent = 'Recherche dans le corpus…';
    try {
      const items = await read('/search', {...scope(), q: query}, request.signal);
      if (request.signal.aborted) return;
      get('entity').replaceChildren(...items.map(node =>
        new Option(`${pointLabel(node)} · ${types[node.kind]} · ${node.source}`, node.id)));
      get('search-results').hidden = items.length === 0;
      status.hidden = items.length > 0;
      status.textContent = 'Aucune entité ni passage trouvé dans ce périmètre.';
      if (items.length) load(items[0].id);
    } catch (error) {
      if (!request.signal.aborted) status.textContent = error.message;
    }
  });
  get('entity').addEventListener('change', () => load(get('entity').value));
  get('network-node').addEventListener('change', event => {
    const node = view?.nodes.find(entry => String(entry.id) === event.target.value);
    if (node) inspectNode(node);
  });
  get('network-edge').addEventListener('change', event => {
    if (event.target.value !== '' && view) inspectEdge(view.edges[Number(event.target.value)]);
  });
  get('network-reseed').addEventListener('click', () => {
    if (inspectedNode !== null) load(inspectedNode);
  });
  for (const id of ['network-depth', 'network-limit', 'network-kind', 'network-relation']) {
    get(id).addEventListener('change', () => load(view?.center.id));
  }
  const changedScope = () => document.dispatchEvent(new Event('overview:network-scope'));
  for (const id of ['network-domain', 'network-source']) {
    get(id).addEventListener('change', () => {
      clearSearch();
      updateDocuments();
      changedScope();
      load(view?.center.id);
    });
  }
  for (const button of buttons) {
    button.addEventListener('click', () => {
      const next = button.dataset.variant;
      if (next === graph && view) return;
      const keep = get('network-keep').checked;
      const previous = view && view.variant !== next && keep ? view.variant : null;
      if (!keep) { positions.clear(); resetCamera(); }
      graph = next;
      for (const other of buttons) other.setAttribute('aria-pressed', String(other === button));
      clearSearch();
      changedScope();
      load(keep ? view?.center.id : null, previous);
    });
  }
  get('zoom-in').addEventListener('click', () => changeZoom(1.2));
  get('zoom-out').addEventListener('click', () => changeZoom(1 / 1.2));
  get('zoom-reset').addEventListener('click', () => { resetCamera(); redraw(); });
  new ResizeObserver(redraw).observe(canvas);
  new MutationObserver(redraw).observe(document.documentElement, {
    attributes: true, attributeFilter: ['data-theme', 'data-presentation'],
  });
  function openSection() {
    if (!section.hidden && !view && !loadRequest) load();
    else if (!section.hidden) redraw();
  }
  new MutationObserver(openSection).observe(section, {attributes: true, attributeFilter: ['hidden']});
  openSection();
})();
