'use strict';
const $=id=>document.getElementById(id);
const names={vector:'Vector RAG',rerank:'Reranked RAG',graph:'Graph RAG',budget_only:'Budget Only',router_only:'Router Only',adaptive_d2:'Adaptive D2'};
const labels={fact_retrieval:'Fact Retrieval',complex_reasoning:'Complex Reasoning',contextual_summarize:'Contextual Summarize',creative_generation:'Creative Generation'};
const routeNames={vector:'Vector',rerank:'Reranking',graph:'Graph + fusion'};
const int=v=>new Intl.NumberFormat('fr-FR').format(v);
const svgNS='http://www.w3.org/2000/svg';
function el(tag,cls='',text=null){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==null)n.textContent=text;return n;}
function svg(tag,attrs={}){const n=document.createElementNS(svgNS,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));return n;}
function add(parent,...children){for(const c of children)if(c)parent.append(c);return parent;}
function tag(text){return el('span','pg-tag',text);}
function action(text,cb,cls='secondary-button'){const b=el('button',cls,text);b.type='button';b.addEventListener('click',cb);return b;}
function err(text){$('gx-error').textContent=text;$('gx-error').hidden=!text;}
async function api(path){const r=await fetch(path,{cache:'no-store'});if(!r.ok)throw Error('HTTP '+r.status);return r.json();}
let all=[],data=null,seq=0,nodes=new Map(),sources=new Map(),nodeEls=new Map(),edgeEls=new Map(),nodeButtons=new Map(),edgeButtons=new Map(),selected=null,viewport=null;
let transform={x:0,y:0,k:1},drag=null;
const incoming=new URLSearchParams(location.search);
if(Object.hasOwn(names,incoming.get('system')))$('gx-system').value=incoming.get('system');
function filter(first=false){
 const q=$('gx-search').value.trim().toLowerCase(),domain=$('gx-domain').value,label=$('gx-label').value,old=first?incoming.get('uid'):$('gx-question').value;
 const filtered=all.filter(x=>(!domain||domain===x.domain)&&(!label||label===x.label)&&(!q||x.question.toLowerCase().includes(q)||x.uid.toLowerCase().includes(q)));
 const s=$('gx-question');s.replaceChildren();for(const x of filtered){const o=el('option','',`${x.uid} · ${x.question}`);o.value=x.uid;s.append(o);}s.disabled=!filtered.length;
 if(filtered.some(x=>x.uid===old))s.value=old;
 $('gx-count').textContent=`${filtered.length} / ${all.length} questions`;
 if(!filtered.length){++seq;data=null;$('gx-loading').hidden=true;$('gx-content').hidden=true;err('Aucune question ne correspond aux filtres.');return;}
 load();
}
async function load(){
 const uid=$('gx-question').value;if(!uid)return;const id=++seq;data=null;err('');$('gx-content').hidden=true;$('gx-loading').hidden=false;
 const params=new URLSearchParams({system:$('gx-system').value,max_entities:$('gx-limit').value,selection:$('gx-selection').value});
 try{const d=await api('/api/graph-explorer/'+encodeURIComponent(uid)+'?'+params.toString());if(id!==seq)return;data=d;draw();$('gx-content').hidden=false;}
 catch(e){if(id===seq)err('Impossible de charger ce sous-graphe : '+e.message);}
 finally{if(id===seq)$('gx-loading').hidden=true;}
}
function kpi(title,value,caption,em=false){return add(el('div','kpi'+(em?' emphasis':'')),el('div','label',title),el('div','value',value),el('small','',caption));}
function draw(){
 nodes=new Map(data.nodes.map(n=>[n.id,n]));sources=new Map(data.sources.map(s=>[s.chunk_id,s]));selected=null;$('gx-node-search').value='';$('gx-mentions').checked=true;$('gx-relations').checked=true;
 const v=data.stats.visible,c=data.stats.context;
 $('gx-stats').replaceChildren(kpi('Entités affichées',`${int(v.entities)} / ${int(c.entities)}`,'Dans le contexte sélectionné',true),kpi('Passages',int(c.chunks),`Budget du prompt : ${int(data.input_budget)} tokens`),kpi('Relations candidates',`${int(v.syntactic_relations)} / ${int(c.syntactic_relations)}`,'Affichées / dans le contexte'),kpi('Passages communs avec Vector',`${int(data.stats.shared_with_vector)} / ${int(c.chunks)}`,`${int(data.stats.unique_vs_vector)} absents du contexte Vector`));
 $('gx-context').replaceChildren(el('span','gx-question',data.question.question),el('span','small',`${names[data.system]} · ${labels[data.question.label]} (référence) · Route archivée : ${data.system==='graph'?'Graph':routeNames[data.route]||data.route}`));
 const href='/playground?'+new URLSearchParams({uid:data.question.uid,system:data.system});$('gx-playground').href=href;
 buildNetwork();buildLists();buildPassages();buildMethod();inspect();updateFocus();
}
function layout(){
 const ps=new Map(),chunks=data.nodes.filter(n=>n.kind==='chunk').sort((a,b)=>sources.get(a.chunk_id).rank-sources.get(b.chunk_id).rank),entities=data.nodes.filter(n=>n.kind==='entity');
 const rank=new Map(chunks.map((n,i)=>[n.id,i])),primary=new Map();
 for(const e of data.edges)if(e.kind==='mention'){const r=rank.get(e.to);primary.set(e.from,Math.min(primary.get(e.from)??Infinity,r));}
 entities.sort((a,b)=>(primary.get(a.id)??0)-(primary.get(b.id)??0)||a.label.localeCompare(b.label)||a.id.localeCompare(b.id));
 // Chunks form an inner ring; entities form an outer ring ordered by their first
 // selected passage. Layout is deterministic and does not encode PPR weights.
 chunks.forEach((n,i)=>{const a=-Math.PI/2+2*Math.PI*i/Math.max(1,chunks.length);ps.set(n.id,{x:500+(chunks.length>1?175*Math.cos(a):0),y:350+(chunks.length>1?125*Math.sin(a):0),r:23,a});});
 entities.forEach((n,i)=>{const a=-Math.PI/2+2*Math.PI*i/Math.max(1,entities.length);const ring=entities.length>55&&i%2===1?.82:1;ps.set(n.id,{x:500+360*ring*Math.cos(a),y:350+255*ring*Math.sin(a),r:entities.length>60?6:entities.length>35?8:10,a});});
 return ps;
}
function curve(a,b,offset){
 if(a===b||a.x===b.x&&a.y===b.y){const r=a.r+13+Math.abs(offset);return `M ${a.x+a.r} ${a.y} C ${a.x+r} ${a.y-r*2} ${a.x-r} ${a.y-r*2} ${a.x-a.r} ${a.y}`;}
 const dx=b.x-a.x,dy=b.y-a.y,dist=Math.hypot(dx,dy)||1,ux=dx/dist,uy=dy/dist;
 const x1=a.x+ux*a.r,y1=a.y+uy*a.r,x2=b.x-ux*(b.r+3),y2=b.y-uy*(b.r+3);
 return `M ${x1} ${y1} Q ${(x1+x2)/2-uy*offset} ${(y1+y2)/2+ux*offset} ${x2} ${y2}`;
}
function interactive(n,fn,keyboard=true){n.addEventListener('click',e=>{e.stopPropagation();fn();});if(keyboard){n.setAttribute('role','button');n.setAttribute('tabindex','0');n.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();fn();}});}}
function buildNetwork(){
 const canvas=$('gx-canvas');canvas.replaceChildren();nodeEls=new Map();edgeEls=new Map();transform={x:0,y:0,k:1};
 const defs=svg('defs');for(const [id,color] of [['gx-arrow-mention','#8495a5'],['gx-arrow-relation','#bf6a28']]){const m=svg('marker',{id,viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:5,markerHeight:5,orient:'auto-start-reverse'});m.append(svg('path',{d:'M 0 0 L 10 5 L 0 10 z',fill:color}));defs.append(m);}canvas.append(defs);
 viewport=svg('g');canvas.append(viewport);const pos=layout(),edgeLayer=svg('g'),nodeLayer=svg('g');viewport.append(edgeLayer,nodeLayer);
 const pairs=new Map();for(const e of data.edges){const key=JSON.stringify([e.from,e.to].sort());if(!pairs.has(key))pairs.set(key,[]);pairs.get(key).push(e);}
 for(const group of pairs.values())group.forEach((e,i)=>{
  const a=pos.get(e.from),b=pos.get(e.to),offset=(i-(group.length-1)/2)*9*(e.from<e.to?1:-1)+(e.kind==='syntactic_relation'?12:0),d=curve(a,b,offset);
  const g=svg('g',{class:'gx-graph-edge '+(e.kind==='syntactic_relation'?'relation':'mention'),'data-edge':e.id});
  const title=svg('title');title.textContent=`${nodes.get(e.from).label} → ${e.relation} → ${nodes.get(e.to).kind==='chunk'?nodes.get(e.to).source_id:nodes.get(e.to).label}`;
  g.append(title,svg('path',{d,class:'gx-line','marker-end':`url(#gx-arrow-${e.kind==='mention'?'mention':'relation'})`}),svg('path',{d,class:'gx-hit'}));edgeLayer.append(g);edgeEls.set(e.id,g);interactive(g,()=>select('edge',e.id),false);
 });
 for(const n of data.nodes){const p=pos.get(n.id),chunk=n.kind==='chunk',g=svg('g',{class:'gx-graph-node '+(chunk?'chunk':'entity')+(!chunk&&data.stats.visible.entities>40?' gx-hidden-label':''),transform:`translate(${p.x} ${p.y})`,'data-node':n.id,'aria-label':chunk?`Passage ${n.source_id} · ${n.source}`:`Entité ${n.label} · ${n.source}`});
  const title=svg('title');title.textContent=chunk?`${n.source_id} · ${n.chunk_id}`:`${n.label} · ${n.entity_type} · ${n.source}`;g.append(title);
  if(chunk){g.append(svg('rect',{x:-22,y:-16,width:44,height:32,rx:7,class:'gx-shape'}));const t=svg('text',{'text-anchor':'middle',y:4});t.textContent=n.source_id;g.append(t);}
  else{g.append(svg('circle',{r:p.r,class:'gx-shape'}));const side=Math.cos(p.a),vertical=Math.abs(side)<.30,t=svg('text',{'text-anchor':vertical?'middle':side>0?'start':'end',x:vertical?0:(p.r+5)*Math.sign(side),y:vertical?(Math.sin(p.a)>0?p.r+15:-p.r-6):4});t.textContent=n.label.length>23?n.label.slice(0,21)+'…':n.label;g.append(t);}
  nodeLayer.append(g);nodeEls.set(n.id,g);interactive(g,()=>select('node',n.id));
 }
 applyTransform();
}
function applyTransform(){if(viewport)viewport.setAttribute('transform',`translate(${transform.x} ${transform.y}) scale(${transform.k})`);}
function zoom(f,x=500,y=350){const old=transform.k,k=Math.max(.55,Math.min(4.5,old*f));transform={k,x:x-(x-transform.x)*k/old,y:y-(y-transform.y)*k/old};applyTransform();}
$('gx-canvas').addEventListener('keydown', event => {
 const moves = {ArrowLeft: [35,0], ArrowRight: [-35,0], ArrowUp: [0,35], ArrowDown: [0,-35]};
 if (event.target !== $('gx-canvas') || !Object.hasOwn(moves, event.key)) return;
 event.preventDefault();
 const [x,y] = moves[event.key];
 transform.x += x;
 transform.y += y;
 applyTransform();
});
function svgPoint(e){const c=$('gx-canvas'),matrix=c.getScreenCTM();if(!matrix)return {x:500,y:350};return new DOMPoint(e.clientX,e.clientY).matrixTransform(matrix.inverse());}
$('gx-canvas').addEventListener('wheel',e=>{if(!data||!e.ctrlKey)return;e.preventDefault();const p=svgPoint(e);zoom(e.deltaY<0?1.14:1/1.14,p.x,p.y);},{passive:false});
$('gx-canvas').addEventListener('pointerdown',e=>{if(e.button!==0||e.target.closest('.gx-graph-node,.gx-graph-edge'))return;const p=svgPoint(e);drag={id:e.pointerId,p,x:transform.x,y:transform.y};$('gx-canvas').setPointerCapture(e.pointerId);});
$('gx-canvas').addEventListener('pointermove',e=>{if(!drag||drag.id!==e.pointerId)return;const p=svgPoint(e);transform.x=drag.x+p.x-drag.p.x;transform.y=drag.y+p.y-drag.p.y;applyTransform();});
for(const event of ['pointerup','pointercancel','lostpointercapture'])$('gx-canvas').addEventListener(event,()=>{drag=null;});
$('gx-plus').addEventListener('click',()=>zoom(1.25));$('gx-minus').addEventListener('click',()=>zoom(.8));$('gx-reset').addEventListener('click',()=>{transform={x:0,y:0,k:1};applyTransform();});
function title(n){return n.kind==='chunk'?`${n.source_id} · ${n.source}`:n.label;}
function buildLists(){
 nodeButtons=new Map();edgeButtons=new Map();const ns=$('gx-nodes'),es=$('gx-edges');ns.replaceChildren();es.replaceChildren();
 const ordered=[...data.nodes].sort((a,b)=>(a.kind===b.kind?title(a).localeCompare(title(b)):a.kind==='chunk'?-1:1));
 for(const n of ordered){const b=action(title(n),()=>select('node',n.id),'gx-detail-button');b.setAttribute('aria-pressed','false');b.append(el('small','',n.kind==='chunk'?n.chunk_id:`${n.entity_type} · ${n.source} · ${n.context_mention_chunks} passage(s)`));ns.append(b);nodeButtons.set(n.id,b);}
 const rels=data.edges.filter(e=>e.kind==='syntactic_relation');
 if(!rels.length)es.append(el('p','small','Aucune relation candidate visible. Augmente le nombre d’entités ou choisis la priorité Relations candidates.'));
 for(const e of rels){const b=action('',()=>select('edge',e.id),'gx-detail-button');b.append(el('span','',nodes.get(e.from).label+' → '),el('span','gx-relation-text',e.relation),el('span','',' → '+nodes.get(e.to).label),el('small','',`${sources.get(e.chunk_id).source_id} · ${e.evidence}`));b.setAttribute('aria-pressed','false');es.append(b);edgeButtons.set(e.id,b);}
}
function select(kind,id){selected={kind,id};inspect();updateFocus();}
function edgeEnabled(edge) {
 return $(edge.kind === 'mention' ? 'gx-mentions' : 'gx-relations').checked;
}
function neighborList(center, edges) {
 const neighbors = new Map();
 for (const edge of edges) {
  const id = edge.from === center.id ? edge.to : edge.from;
  if (id !== center.id) neighbors.set(id, nodes.get(id));
 }
 if (!neighbors.size) return el('p', 'small', 'Aucun voisin visible avec ces filtres.');
 const list = el('details', 'gx-neighbors');
 list.open = true;
 list.append(el('summary', '', `Voisins du sous-graphe (${neighbors.size})`));
 const ordered = [...neighbors.values()].sort((a, b) => title(a).localeCompare(title(b), 'fr'));
 for (const neighbor of ordered) {
  const name = title(neighbor);
  const button = action(name, () => {
   select('node', neighbor.id);
   $('gx-inspector').querySelector('h3').focus({preventScroll:true});
  }, 'gx-detail-button');
  button.append(el('small', '', neighbor.kind === 'chunk' ? 'Passage' : neighbor.source));
  list.append(button);
 }
 return list;
}
function updateFocus(){
 if(!data)return;const query=$('gx-node-search').value.trim().toLowerCase(),allowM=$('gx-mentions').checked,allowR=$('gx-relations').checked;
 const visibleEdges=data.edges.filter(e=>e.kind==='mention'?allowM:allowR),matches=new Set(data.nodes.filter(n=>!query||`${title(n)} ${n.label} ${n.source} ${n.entity_type||''}`.toLowerCase().includes(query)).map(n=>n.id)),active=new Set(matches);
 if(query)for(const e of visibleEdges)if(matches.has(e.from)||matches.has(e.to)){active.add(e.from);active.add(e.to);}
 const chosenEdge=selected?.kind==='edge'?data.edges.find(e=>e.id===selected.id):null;
 for(const n of data.nodes){const g=nodeEls.get(n.id),chosen=(selected?.kind==='node'&&selected.id===n.id)||!!(chosenEdge&&(chosenEdge.from===n.id||chosenEdge.to===n.id));g.classList.toggle('gx-dim',!!query&&!active.has(n.id)&&!chosen);g.classList.toggle('selected',chosen);g.setAttribute('aria-pressed',String(chosen));const b=nodeButtons.get(n.id);b.setAttribute('aria-pressed',String(selected?.kind==='node'&&selected.id===n.id));b.hidden=!!query&&!matches.has(n.id);}
 for(const e of data.edges){const g=edgeEls.get(e.id),chosen=selected?.kind==='edge'&&selected.id===e.id,incident=selected?.kind==='node'&&(selected.id===e.from||selected.id===e.to),enabled=e.kind==='mention'?allowM:allowR;g.classList.toggle('selected',chosen||incident);g.classList.toggle('gx-dim',!!query&&!matches.has(e.from)&&!matches.has(e.to)&&!chosen&&!incident);g.setAttribute('visibility',enabled?'visible':'hidden');const b=edgeButtons.get(e.id);if(b){b.hidden=!enabled||!!query&&!matches.has(e.from)&&!matches.has(e.to);b.setAttribute('aria-pressed',String(chosen));}}
 $('gx-network-status').textContent=`${int(data.nodes.length)} nœuds · ${int(visibleEdges.length)} arêtes activées${query?' · '+int(matches.size)+' nœud(s) correspondant à la recherche':''}${data.stats.truncated?' · sous-graphe limité par le filtre d’entités':''}`;
}
function evidenceBox(edge){
 const source=sources.get(edge.chunk_id),p=el('div','gx-evidence'),chars=Array.from(source.text),start=edge.start_char,end=edge.end_char;
 // Archived offsets are Python Unicode code-point offsets, not UTF-16 indices.
 const exact=chars.slice(start,end).join('');
 if(exact!==edge.evidence){p.textContent=edge.evidence;return p;}
 const left=Math.max(0,start-140),right=Math.min(chars.length,end+140);p.append(document.createTextNode((left?'…':'')+chars.slice(left,start).join('')),el('mark','',exact),document.createTextNode(chars.slice(end,right).join('')+(right<chars.length?'…':'')));return p;
}
function goPassage(chunkId){const s=sources.get(chunkId);const d=$('gx-passage-'+s.source_id);if(d){d.open=true;d.scrollIntoView({block:'nearest'});d.querySelector('summary').focus({preventScroll:true});}}
function inspect(){
 const p=$('gx-inspector');
 const heading=el('h3','', selected?.kind==='node' ? 'Inspecteur · '+title(nodes.get(selected.id)) : 'Inspecteur');
 heading.tabIndex=-1;
 p.replaceChildren(heading);
 if(!selected){p.append(el('p','gx-title','Explorer une preuve'),el('p','','Sélectionne une entité, un passage ou une relation. Les phrases et mentions sont issues des archives originales.'),el('p','small','Les liens orange indiquent des relations syntaxiques candidates, non des faits validés. Les nœuds bleus sont les passages réellement fournis au LLM.'));return;}
 p.append(action('Effacer la sélection',()=>{selected=null;inspect();updateFocus();}));
 if(selected.kind==='node'){
  const n=nodes.get(selected.id),edges=data.edges.filter(e=>(e.from===n.id||e.to===n.id)&&edgeEnabled(e));p.append(tag(n.kind==='chunk'?'Passage':'Entité · '+n.entity_type),el('p','small','Document : '+n.source));
  if(n.kind==='chunk'){const s=sources.get(n.chunk_id);p.append(el('p','small',n.chunk_id),el('p','',`Rang archivé : ${s.rank} · ${s.selected_by.includes('vector')?'Présent aussi dans Vector RAG':'Absent du contexte Vector RAG'}`),action('Lire le passage complet',()=>goPassage(n.chunk_id)));}
  else p.append(el('p','',`${n.context_mention_chunks} passage(s) du contexte mentionnent cette entité. Les entités sont définies par document.`));
  p.append(neighborList(n, edges), el('h4','','Arêtes affichées · '+edges.length));
  for(const e of edges){const b=action(e.kind==='mention'?`Mention · ${sources.get(e.chunk_id).source_id} · ${e.evidence}`:`${nodes.get(e.from).label} → ${e.relation} → ${nodes.get(e.to).label}`,()=>select('edge',e.id),'gx-detail-button');p.append(b);}
  if(!edges.length)p.append(el('p','small','Aucune arête vers un nœud affiché.'));
 }else{
  const e=data.edges.find(x=>x.id===selected.id),s=sources.get(e.chunk_id);p.append(el('p','gx-title',e.kind==='mention'?'Mention documentaire':'Relation syntaxique candidate'),el('p','',`${title(nodes.get(e.from))} → ${e.relation} → ${title(nodes.get(e.to))}`),el('p','small',`${s.source_id} · ${s.source} · offsets [${e.start_char}, ${e.end_char}[`),el('h4','','Extrait de preuve'),evidenceBox(e),action('Lire le passage complet',()=>goPassage(e.chunk_id)));
  if(e.kind!=='mention')p.append(el('p','small','Cette relation est extraite par dépendances sujet-verbe-objet. Elle ne constitue pas une affirmation vérifiée.'));
 }
}
function buildPassages(){
 const p=$('gx-passages');p.replaceChildren();
 for(const s of data.sources){const d=el('details','gx-passage-card');d.id='gx-passage-'+s.source_id;d.append(el('summary','',`${s.source_id} · Rang ${s.rank} · ${s.source}`),el('div','small',s.chunk_id),el('div','pg-tags'));
 const tags=d.querySelector('.pg-tags');tags.append(tag(s.selected_by.includes('vector')?'Commun avec Vector':'Absent de Vector'));for(const system of s.selected_by)tags.append(tag(names[system]));d.append(el('p','',s.text),action('Sélectionner ce passage dans le graphe',()=>{select('node','chunk:'+s.chunk_id);$('gx-canvas').scrollIntoView({block:'nearest'});}));p.append(d);}
}
function buildMethod(){
 const f=data.stats.full_graph,c=data.provenance.retrieval_parameters,items=[['Nœuds du graphe complet',int(f.nodes)],['Arêtes du graphe complet',int(f.edges)],['Entités / passages',`${int(f.entities)} / ${int(f.chunks)}`],['Mentions / relations candidates',`${int(f.mentions)} / ${int(f.syntactic_relations)}`],['Extraction',`${data.provenance.spacy_model} · ${data.provenance.graph_extraction}`],['Périmètre des entités','Document'],['PPR · α / itérations max',`${c.alpha} / ${c.max_iter}`],['Masse initiale des entités',String(c.entity_mass)],['Poids des relations',String(c.relation_weight)]];
 const grid=el('div','gx-method-list');for(const [k,v] of items)grid.append(add(el('div'),el('span','small',k),el('strong','',v)));
 $('gx-method').replaceChildren(el('p','','Les paramètres PPR sont ceux du protocole figé. Les scores, les graines effectivement choisies et le parcours individuel ne sont pas archivés dans ces traces. La disposition et le filtre d’entités sont uniquement des choix de visualisation.'),grid,el('p','note','Le sous-graphe est reconstruit avec le constructeur original à partir des passages finaux de chaque architecture, y compris les baselines vectorielles. Cela ne signifie pas que celles-ci ont utilisé le graphe pour récupérer leurs passages. Aucune inférence en direct.'));
}
for(const id of ['gx-domain','gx-label'])$(id).addEventListener('change',()=>filter());$('gx-search').addEventListener('input',()=>filter());for(const id of ['gx-question','gx-system','gx-limit','gx-selection'])$(id).addEventListener('change',load);
$('gx-node-search').addEventListener('input',updateFocus);for (const key of ['gx-mentions', 'gx-relations']) {
 $(key).addEventListener('change', () => { if (data) { inspect(); updateFocus(); } });
}
(async()=>{try{all=(await api('/api/questions')).questions;filter(true);}catch(e){err('Impossible de charger les questions : '+e.message);$('gx-count').textContent='Indisponible';}})();
