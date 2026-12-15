import {getJSON as get, formatNumber} from '/studio/data.js';
const $=id=>document.getElementById(id);
const number=new Intl.NumberFormat('fr-FR');
const fmt=(value,digits=2)=>formatNumber(value,digits);
const pct=(v,d=2)=>v==null?'—':fmt(v*100,d)+' %';
const verdicts={S:'Soutenue',A:'Ambiguë / incomplète',I:'Incorrecte',U:'Impossible à juger'};
const descriptions={G0:'Entités + passages',G1:'G0 + relations historiques',G2:'G1 avec filtre lexical prudent',G3:'G2 + unités textuelles',G4:'G3 + nœuds affirmations',G5:'Mentions historiques et relations enrichies par règles spaCy'};
const filters = new URLSearchParams(location.search);
const variants = Object.keys(descriptions);
const enabled = new Set(filters.has('graphes') ? filters.get('graphes').split(',').filter(key => variants.includes(key)) : variants);
const domainNames = {novel: 'Littéraire', medical: 'Médical'};
const savedAuditPage = Number(filters.get('audit_page'));
let result, enriched, selectedPassage = filters.get('passage');
let offset = Number.isInteger(savedAuditPage) && savedAuditPage >= 1 && savedAuditPage <= 12 ? (savedAuditPage - 1) * 25 : 0;
let searchSeq=0,chunkSeq=0,auditSeq=0;
function el(tag,text,cls){const n=document.createElement(tag);if(text!=null)n.textContent=String(text);if(cls)n.className=cls;return n;}
function replace(id,...nodes){$(id).replaceChildren(...nodes);}
function fail(e){$('error').hidden=false;$('error').textContent='Erreur : '+e.message;$('loading').hidden=true;}
function cellrow(values){const tr=el('tr');values.forEach(v=>tr.append(el('td',v)));return tr;}
function table(headers,rows){const wrap=el('div',null,'tablewrap'),t=el('table'),head=el('thead'),r=el('tr'),b=el('tbody');headers.forEach(h=>{const th=el('th',h);th.scope='col';r.append(th);});head.append(r);rows.forEach(row=>b.append(cellrow(row)));t.append(head,b);wrap.append(t);return wrap;}
function bar(name,value){const row=el('div',null,'bar-row'),track=el('div',null,'track'),svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),rect=document.createElementNS('http://www.w3.org/2000/svg','rect');svg.setAttribute('aria-hidden','true');svg.setAttribute('width','100%');svg.setAttribute('height','17');svg.setAttribute('viewBox','0 0 100 17');svg.setAttribute('preserveAspectRatio','none');rect.setAttribute('width',Math.max(0,Math.min(100,value*100)));rect.setAttribute('height','17');rect.setAttribute('fill','var(--stu-series-'+variants.indexOf(name)+')');svg.append(rect);track.append(svg);row.append(el('strong',name),track,el('span',pct(value),'num'));return row;}
function setOption(id, value) {
  const select = $(id);
  if ([...select.options].some(option => option.value === value)) select.value = value;
}

function saveComparison() {
  const url = new URL(location.href);
  for (const [key, value] of [['domaine', $('domain').value], ['type', $('label').value]]) {
    if (value === 'all') url.searchParams.delete(key);
    else url.searchParams.set(key, value);
  }
  if (enabled.size === variants.length) url.searchParams.delete('graphes');
  else url.searchParams.set('graphes', variants.filter(key => enabled.has(key)).join(','));
  history.replaceState(null, '', url);
}

function renderVariantSelection() {
  const fieldset = $('variant-filters');
  fieldset.querySelectorAll('label').forEach(label => label.remove());
  for (const key of variants) {
    const input = el('input');
    input.type = 'checkbox';
    input.value = key;
    input.checked = enabled.has(key) && (key !== 'G5' || Boolean(enriched));
    input.disabled = key === 'G5' && !enriched;
    input.addEventListener('change', () => {
      if (input.checked) enabled.add(key);
      else enabled.delete(key);
      saveComparison();
      renderCompare();
    });
    const label = el('label');
    label.append(input, document.createTextNode(key));
    fieldset.append(label);
  }
}

function renderCompare() {
  const d = $('domain').value;
  const l = $('label').value;
  const names = variants.filter(key => enabled.has(key) && (key !== 'G5' || Boolean(enriched)));
  const scoped = row => row.domain === d && row.label === l && names.includes(row.variant);
  const rows = result.retrieval.filter(scoped);
  if (enriched) rows.push(...enriched.retrieval.filter(row => row.variant === 'G5' && scoped(row)));

  replace('bars', ...rows.map(row => bar(row.variant, row.overlap)));
  replace('retrieval', ...rows.map(row => cellrow([
    row.variant, row.n, pct(row.source_hit), fmt(row.mrr, 4),
    row.paired_delta_vs_G1 == null ? '—' : fmt(row.paired_delta_vs_G1 * 100, 3) + ' pt',
    fmt(row.new_passages), row.converged + '/' + row.n,
  ])));

  const topology = [...result.topology, ...(enriched?.topology.filter(row => row.variant === 'G5') ?? [])];
  replace('topology', ...names.map(key => {
    const parts = topology.filter(row => row.variant === key && (d === 'all' || row.domain === d));
    const nodes = parts.reduce((total, row) => total + row.nodes, 0);
    const edges = parts.reduce((total, row) => total + row.simple_edges, 0);
    return cellrow([key, number.format(nodes), number.format(edges), fmt(nodes ? 2 * edges / nodes : null),
      number.format(parts.reduce((total, row) => total + row.components, 0))]);
  }));

  const robust = result.topology.filter(row => names.includes(row.variant) && (d === 'all' || row.domain === d));
  const rowsRobust = table(['Graphe', 'Domaine', 'Paires conservées'], robust.map(row =>
    [row.variant, domainNames[row.domain], pct(row.pairs_retained_targeted_5pct, 6)]));
  replace('robustness', robust.length ? rowsRobust : el('p', 'Aucune mesure disponible pour les graphes sélectionnés.', 'muted'));
  $('compare-status').textContent = names.length ? names.join(', ') + ' · ' + (domainNames[d] || 'Tous les domaines') : 'Sélectionnez un graphe pour afficher ses mesures.';
  for (const [id, kind] of [['export-retrieval', 'retrieval'], ['export-topology', 'topology']]) {
    const params = new URLSearchParams({domain:d});
    if (kind === 'retrieval') params.set('label', l);
    for (const key of names) params.append('variant', key);
    const download = $(id);
    download.hidden = !names.length;
    download.href = '/api/graph-lab/export/' + kind + '.csv?' + params;
  }
  const link = $('g5-details');
  link.href = '/graph-lab-spacy?' + new URLSearchParams({domain:d}) + '#relations';
}

async function loadEnriched() {
  const status = $('g5-status');
  try {
    const candidate = await get('/api/graph-lab/g5/summary');
    enriched = candidate;
    status.textContent = 'Provenance G5 vérifiée par le serveur. Les mentions historiques restent fixes et les relations sont substituées. Le contrôle G1 concorde. Les mesures appariées et la robustesse G5 sont absentes.';
  } catch (error) {
    status.textContent = 'G5 indisponible pour la comparaison. ' + error.message;
  }
  renderVariantSelection();
  renderCompare();
}

function renderKpis() {
  const c = result.catalog;
  const items = [['Passages vérifiés',result.integrity.chunks,'Corpus global archivé'],
    ['Entités historiques',c.nodes.entity,'Identité limitée au document'],
    ['Unités textuelles',c.nodes.unit,'Segmentation contrôlée'],
    ['Candidats signalés',c.flagged_claims,'Sur '+number.format(c.raw_claims)+' relations']];
  replace('kpis', ...items.map(([label,value,desc]) => {
    const node = el('div', null, 'kpi');
    node.append(el('span', label), el('strong', number.format(value)), el('span', desc));
    return node;
  }));
  replace('variant-cards', ...variants.map(key => {
    const cell = el('div', null, 'variant');
    cell.append(el('strong', key), el('b', key === 'G5' ? 'spaCy enrichi' : result.protocol.variants[key]),
      el('p', descriptions[key]));
    return cell;
  }));
}
function claimCard(c,heading='h4'){const n=el('article',null,'claim');n.append(el(heading,(c.subject_label||c.subject)+' — '+c.predicate+' → '+(c.object_label||c.object)));const fs=typeof c.flags==='string'?JSON.parse(c.flags):c.flags;const tag=el('span',c.active?'Conservée (non validée)':'Signalée / exclue',c.active?'flag retain':'flag');n.append(tag);Object.entries(fs).forEach(([k,v])=>n.append(el('span',k+' : '+v.join(', '),'flag')));if(c.family)n.append(el('span','Famille lexicale : '+c.family,'flag'));n.append(el('blockquote',c.evidence));if(c.verdict)n.append(el('p','Audit IA : '+(verdicts[c.verdict]||c.verdict)+' — '+(c.justification||''),'muted'));return n;}
function claimGraph(c,u,chunk){const wrapper=el('div',null,'graph-box');const NS='http://www.w3.org/2000/svg';const svg=document.createElementNS(NS,'svg');svg.setAttribute('viewBox','0 0 720 265');svg.setAttribute('role','img');svg.setAttribute('aria-label','Affirmation, sujet, objet, unité textuelle, passage et document');function shape(t,a){const n=document.createElementNS(NS,t);Object.entries(a).forEach(([k,v])=>n.setAttribute(k,v));svg.append(n);return n;}function line(x1,y1,x2,y2){shape('line',{x1,y1,x2,y2,stroke:'#8ea7b7','stroke-width':1.5,'stroke-dasharray':c.active?'none':'5 4'});}function node(x,y,w,label,sub,color){shape('rect',{x,y,width:w,height:47,rx:7,fill:color,stroke:'#b9cad6'});const t=shape('text',{x:x+w/2,y:y+18,'text-anchor':'middle',fill:'#19364c','font-size':12,'font-weight':700});t.textContent=String(label).length>32?String(label).slice(0,29)+'…':label;const b=shape('text',{x:x+w/2,y:y+34,'text-anchor':'middle',fill:'#647586','font-size':10});b.textContent=sub;}line(175,45,360,88);line(545,45,360,88);line(360,135,360,157);line(460,180,505,180);line(610,204,610,216);node(35,3,280,c.subject_label,'Entité sujet','#e4eff9');node(405,3,280,c.object_label,'Entité objet','#e4eff9');node(240,88,240,c.predicate,c.active?'Affirmation candidate active':'Affirmation exclue','#fff2db');node(250,157,210,'Unité textuelle',u?'Offsets '+u.start_char+'–'+u.end_char:'Preuve exacte','#e6f4ef');node(505,157,210,'Passage',chunk.id.length>28?chunk.id.slice(0,25)+'…':chunk.id,'#e9eef5');node(505,216,210,'Document',chunk.source,'#eef1f5');wrapper.append(svg,el('p',c.active?'Sous-graphe G4 : liens de l’affirmation, unité et provenance. Le document est hors propagation.':'Candidat du catalogue : liens pointillés illustratifs, exclus de G4.','muted'));return wrapper;}
function persistSection(values) {
  const locationURL = new URL(location.href);
  for (const [key, value] of Object.entries(values)) {
    if (value != null) locationURL.searchParams.set(key, value);
    else locationURL.searchParams.delete(key);
  }
  history.replaceState(null, '', locationURL);
}

function persistProof(passage) {
  persistSection({
    passage,
    preuves_domaine: $('chunk-domain').value === 'all' ? null : $('chunk-domain').value,
    preuves_recherche: $('search').value.trim(),
  });
}

async function searchChunks() {
  const ticket = ++searchSeq;
  ++chunkSeq;
  const search = $('search').value.trim();
  const params = new URLSearchParams({domain:$('chunk-domain').value,q:search,limit:'50'});
  const select = $('chunks');
  select.disabled = true;
  replace('chunk-content', el('p', 'Recherche des passages…', 'muted'));
  const rows = await get('/api/graph-lab/chunks?' + params);
  if (ticket !== searchSeq) return;
  select.replaceChildren(...rows.map(row => {
    const option = el('option', row.id + ' · ' + row.token_count + ' tokens');
    option.value = row.id;
    return option;
  }));
  select.disabled = !rows.length;
  const preferred = selectedPassage || search;
  selectedPassage = null;
  if (rows.some(row => row.id === preferred)) select.value = preferred;
  if (rows.length) await loadChunk();
  else {
    replace('chunk-content', el('p', 'Aucun passage trouvé.', 'muted'));
    persistProof(null);
  }
}
async function loadChunk(){const id=$('chunks').value;if(!id)return;const s=++chunkSeq;const c=await get('/api/graph-lab/chunk/'+encodeURIComponent(id));if(s!==chunkSeq||$('chunks').value!==id)return;persistProof(id);const root=$('chunk-content');const parts=[el('h3',c.id),el('p',c.units.length+' unités · '+c.mentions.length+' occurrences de mentions · '+c.claims.length+' affirmations candidates','muted'),el('div',c.text,'source-text')];if(c.claims.length){const label=el('label','Affirmation à visualiser'),sel=el('select'),box=el('div');c.claims.forEach((a,i)=>{const o=el('option',(i+1)+'. '+a.subject_label+' — '+a.predicate+' → '+a.object_label);o.value=i;sel.append(o);});function show(){const a=c.claims[Number(sel.value)];box.replaceChildren(claimGraph(a,c.units.find(u=>u.id===a.unit),c),claimCard(a));}sel.addEventListener('change',show);label.append(sel);parts.push(label,box);show();}else parts.push(el('p','Aucune affirmation syntaxique candidate dans ce passage.','note'));const details=el('details');details.append(el('summary','Unités textuelles et mentions ('+c.units.length+')'));const list=el('div',null,'unit-list');c.units.forEach(u=>{const item=el('div',null,'unit');item.append(el('b','['+u.start_char+'–'+u.end_char+']'),el('p',u.text),el('p',c.mentions.filter(m=>m.unit===u.id).map(m=>m.label+' ('+m.type+')').join(' · '),'muted'));list.append(item);});details.append(list);parts.push(details);root.replaceChildren(...parts);}
async function loadAudit() {
  const ticket = ++auditSeq;
  const domain = $('audit-domain').value;
  const verdict = $('verdict').value;
  const params = new URLSearchParams({domain,verdict,offset,limit:25});
  const rows = await get('/api/graph-lab/audit?' + params);
  if (ticket !== auditSeq) return;
  persistSection({
    audit_domaine: domain === 'all' ? null : domain,
    verdict: verdict === 'all' ? null : verdict,
    audit_page: offset ? offset / 25 + 1 : null,
  });
  replace('audit-list', ...rows.map(candidate => {
    const card = claimCard(candidate, 'h3');
    const button = el('button', 'Voir le passage ' + candidate.chunk_id);
    button.addEventListener('click', safe(async () => {
      $('chunk-domain').value = 'all';
      $('search').value = candidate.chunk_id;
      await loadSection('explore', true);
      $('explore').scrollIntoView();
    }));
    card.append(button);
    return card;
  }));
  $('audit-count').textContent = rows.length ? `${offset+1}–${offset+rows.length}` : 'Aucun résultat';
  $('audit-prev').disabled = offset === 0;
  $('audit-next').disabled = rows.length < 25 || offset >= 275;
}

async function loadPilot() {
  const pilot = await get('/api/graph-lab/pilot');
  const note = pilot.status === 'not_run' ? 'Non exécuté : aucune relation LLM produite.' :
    `${pilot.status} · ${pilot.processed}/${pilot.target} passages · ${pilot.candidates} candidats · ${pilot.failed || 0} échecs`;
  replace('pilot-status', el('p', note, 'note'));
}

const sectionLoaders = {explore:searchChunks, audit:loadAudit, pilot:loadPilot};
const openedSections = new Set();
async function loadSection(section, reload=false) {
  if (!Object.hasOwn(sectionLoaders, section) || (!reload && openedSections.has(section))) return;
  openedSections.add(section);
  try {
    await sectionLoaders[section]();
  } catch (error) {
    openedSections.delete(section);
    throw error;
  }
}

function activateFragment() {
  const id = location.hash.slice(1);
  if (!Object.hasOwn(sectionLoaders, id)) return;
  safe(loadSection)(id);
}

function observeSections() {
  const observer = new IntersectionObserver(entries => {
    for (const {isIntersecting, target} of entries) {
      if (isIntersecting) safe(loadSection)(target.id);
    }
  });
  for (const id of Object.keys(sectionLoaders)) observer.observe($(id));
  window.addEventListener('hashchange', activateFragment);
  activateFragment();
}

async function init() {
  result = await get('/api/graph-lab/summary');
  renderKpis();
  renderVariantSelection();
  renderCompare();
  replace('audit-summary', table(['Verdict IA antérieur','Conservées','Signalées','Total'],
    result.audit.counts.map(row => [
      verdicts[row.verdict], row.retained, row.flagged, row.retained + row.flagged
    ])));
  $('protocol-hash').textContent = 'SHA-256 protocole : ' + result.protocol.fingerprint;
  $('protocol').textContent = JSON.stringify(result.protocol,null,2);
  replace('limitations', ...[
    'Relations candidates non validées sémantiquement.',
    'Pas de génération nouvelle ni de test indépendant.',
    'Pas de fusion des entités interdocuments.',
    'Les marqueurs ne déterminent pas à eux seuls le sens ou la vérité.',
    'Le recouvrement lexical des preuves est un proxy distinct de l’Evidence Recall officiel.',
    'Les agrégats arrondis ne démontrent pas une égalité des résultats individuels.',
    'Les métriques du rejeu exploratoire et de la campagne D2 ont des périmètres distincts.',
  ].map(text => el('li', text)));
  $('loading').hidden = true;
  $('lab-export').hidden = false;
  $('content').hidden = false;
  observeSections();
  if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
  await loadEnriched();
}

const safe = callback => (...args) => Promise.resolve().then(() => callback(...args)).catch(fail);
setOption('domain', filters.get('domaine'));
setOption('label', filters.get('type'));
setOption('chunk-domain', filters.get('preuves_domaine') ?? (filters.has('passage') ? filters.get('domaine') : null));
setOption('audit-domain', filters.get('audit_domaine'));
setOption('verdict', filters.get('verdict'));
$('search').value = (filters.get('preuves_recherche') ?? selectedPassage ?? '').slice(0,100);
for (const id of ['domain','label']) {
  $(id).addEventListener('change', () => { if (result) { saveComparison(); renderCompare(); } });
}
$('compare-reset').addEventListener('click', () => {
  $('domain').value = $('label').value = 'all';
  variants.forEach(key => enabled.add(key));
  saveComparison();
  renderVariantSelection();
  renderCompare();
});
$('search-btn').addEventListener('click', safe(() => loadSection('explore', true)));
$('search').addEventListener('keydown', event => {
  if (event.key === 'Enter') safe(loadSection)('explore', true);
});
$('chunk-domain').addEventListener('change', safe(() => loadSection('explore', true)));
$('chunks').addEventListener('change', safe(loadChunk));
$('proof-reset').addEventListener('click', safe(() => {
  selectedPassage = null;
  $('search').value = '';
  $('chunk-domain').value = 'all';
  return loadSection('explore', true);
}));
function restartAudit() {
  offset = 0;
  return loadSection('audit', true);
}
for (const id of ['audit-domain','verdict']) $(id).addEventListener('change', safe(restartAudit));
$('audit-reset').addEventListener('click', safe(() => {
  $('audit-domain').value = $('verdict').value = 'all';
  return restartAudit();
}));
$('audit-prev').addEventListener('click', safe(() => { offset=Math.max(0,offset-25);return loadSection('audit',true); }));
$('audit-next').addEventListener('click', safe(() => { offset+=25;return loadSection('audit',true); }));
safe(init)();
