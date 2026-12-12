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
let result, enriched, offset=0,searchSeq=0,chunkSeq=0,auditSeq=0;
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
  const link = $('g5-details');
  link.href = '/graph-lab-spacy?' + new URLSearchParams({domain:d}) + '#relations';
}

function referenceMatches(candidate) {
  const reference = result.retrieval.filter(row => row.variant === 'G1');
  return candidate.retrieval.filter(row => row.variant === 'G1').length === reference.length &&
    reference.every(row => {
      const control = candidate.retrieval.find(x => x.variant === 'G1' && x.domain === row.domain && x.label === row.label);
      return control && ['n','overlap','source_hit','mrr','converged'].every(key => Math.abs(control[key] - row[key]) <= 1e-10);
    });
}

async function loadEnriched() {
  const status = $('g5-status');
  try {
    const candidate = await get('/api/graph-lab/g5/summary');
    if (!referenceMatches(candidate)) throw Error('Le contrôle G1 diffère entre les deux jeux de résultats.');
    enriched = candidate;
    status.textContent = 'G5 remplace les relations de G1. Le contrôle G1 reproduit les mêmes agrégats de récupération. L’écart apparié, les nouveaux passages et la robustesse G5 ne sont pas disponibles.';
  } catch (error) {
    status.textContent = 'G5 indisponible pour la comparaison. ' + error.message;
  }
  renderVariantSelection();
  renderCompare();
}

function renderKpis() {
  const c = result.catalog;
  const items = [['Passages vérifiés',result.integrity.chunks,'Corpus archivé'],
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
async function searchChunks(){const s=++searchSeq;const p=new URLSearchParams({domain:$('chunk-domain').value,q:$('search').value,limit:'50'});const rows=await get('/api/graph-lab/chunks?'+p);if(s!==searchSeq)return;const select=$('chunks');select.replaceChildren(...rows.map(r=>{const o=el('option',r.id+' · '+r.token_count+' tokens');o.value=r.id;return o;}));select.disabled=!rows.length;if(rows.some(row=>row.id===$('search').value))select.value=$('search').value;if(rows.length)await loadChunk();else replace('chunk-content',el('p','Aucun passage trouvé.','muted'));}
async function loadChunk(){const id=$('chunks').value;if(!id)return;const s=++chunkSeq;const c=await get('/api/graph-lab/chunk/'+encodeURIComponent(id));if(s!==chunkSeq||$('chunks').value!==id)return;const root=$('chunk-content');const parts=[el('h3',c.id),el('p',c.units.length+' unités · '+c.mentions.length+' occurrences de mentions · '+c.claims.length+' affirmations candidates','muted'),el('div',c.text,'source-text')];if(c.claims.length){const label=el('label','Affirmation à visualiser'),sel=el('select'),box=el('div');c.claims.forEach((a,i)=>{const o=el('option',(i+1)+'. '+a.subject_label+' — '+a.predicate+' → '+a.object_label);o.value=i;sel.append(o);});function show(){const a=c.claims[Number(sel.value)];box.replaceChildren(claimGraph(a,c.units.find(u=>u.id===a.unit),c),claimCard(a));}sel.addEventListener('change',show);label.append(sel);parts.push(label,box);show();}else parts.push(el('p','Aucune affirmation syntaxique candidate dans ce passage.','note'));const details=el('details');details.append(el('summary','Unités textuelles et mentions ('+c.units.length+')'));const list=el('div',null,'unit-list');c.units.forEach(u=>{const item=el('div',null,'unit');item.append(el('b','['+u.start_char+'–'+u.end_char+']'),el('p',u.text),el('p',c.mentions.filter(m=>m.unit===u.id).map(m=>m.label+' ('+m.type+')').join(' · '),'muted'));list.append(item);});details.append(list);parts.push(details);root.replaceChildren(...parts);}
async function loadAudit(){const s=++auditSeq;const p=new URLSearchParams({domain:$('audit-domain').value,verdict:$('verdict').value,offset,limit:25});const rows=await get('/api/graph-lab/audit?'+p);if(s!==auditSeq)return;replace('audit-list',...rows.map(c=>{const n=claimCard(c,'h3');const link=el('button','Voir le passage '+c.chunk_id);link.addEventListener('click',async()=>{try{$('chunk-domain').value='all';$('search').value=c.chunk_id;await searchChunks();$('chunks').value=c.chunk_id;await loadChunk();$('explore').scrollIntoView();}catch(e){fail(e);}});n.append(link);return n;}));$('audit-count').textContent=rows.length?`${offset+1}–${offset+rows.length}`:'Aucun résultat';$('audit-prev').disabled=offset===0;$('audit-next').disabled=rows.length<25||offset>=275;}
async function init(){result=await get('/api/graph-lab/summary');renderKpis();renderVariantSelection();renderCompare();const ac=result.audit.counts;replace('audit-summary',table(['Verdict IA antérieur','Conservées','Signalées','Total'],ac.map(x=>[verdicts[x.verdict],x.retained,x.flagged,x.retained+x.flagged])));$('protocol-hash').textContent='SHA-256 protocole : '+result.protocol.fingerprint;$('protocol').textContent=JSON.stringify(result.protocol,null,2);replace('limitations',...['Relations candidates non validées sémantiquement.','Pas de génération nouvelle ni de test indépendant.','Pas de fusion des entités interdocuments.','Les marqueurs ne déterminent pas à eux seuls le sens ou la vérité.','G4 enrichit la structure, pas la connaissance validée.','Comparaison non directe avec les métriques D2 historiques.'].map(t=>el('li',t)));$('loading').hidden=true;$('lab-export').hidden=false;$('content').hidden=false;await Promise.all([loadEnriched(),searchChunks(),loadAudit(),get('/api/graph-lab/pilot').then(p=>replace('pilot-status',el('p',p.status==='not_run'?'Non exécuté : aucune relation LLM produite.':`${p.status} · ${p.processed}/${p.target} passages · ${p.candidates} candidats · ${p.failed||0} échecs`,'note')))]);if(location.hash){const target=document.getElementById(location.hash.slice(1));target?.scrollIntoView();}}
const safe=f=>(...args)=>Promise.resolve().then(()=>f(...args)).catch(fail);setOption('domain',filters.get('domaine'));
setOption('label',filters.get('type'));
setOption('chunk-domain',filters.get('domaine'));
if(filters.has('passage'))$('search').value=filters.get('passage').slice(0,100);
['domain','label'].forEach(id=>$(id).addEventListener('change',()=>{if(result){saveComparison();renderCompare();}}));$('search-btn').addEventListener('click',safe(searchChunks));$('search').addEventListener('keydown',e=>{if(e.key==='Enter')safe(searchChunks)();});$('chunk-domain').addEventListener('change',safe(searchChunks));$('chunks').addEventListener('change',safe(loadChunk));['audit-domain','verdict'].forEach(id=>$(id).addEventListener('change',safe(()=>{offset=0;return loadAudit();})));$('audit-prev').addEventListener('click',safe(()=>{offset=Math.max(0,offset-25);return loadAudit();}));$('audit-next').addEventListener('click',safe(()=>{offset+=25;return loadAudit();}));safe(init)();
