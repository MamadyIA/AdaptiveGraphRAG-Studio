'use strict';
const $=id=>document.getElementById(id);
const systems=['vector','rerank','graph','budget_only','router_only','adaptive_d2'];
const names={vector:'Vector RAG',rerank:'Reranked RAG',graph:'Graph RAG',budget_only:'Budget Only',router_only:'Router Only',adaptive_d2:'Adaptive D2'};
const labels={fact_retrieval:'Fact Retrieval',complex_reasoning:'Complex Reasoning',contextual_summarize:'Contextual Summarize',creative_generation:'Creative Generation'};
const domains={novel:'Novel · Littéraire',medical:'Medical · Médical'};
const routeNames={vector:'Vector',rerank:'Reranking',graph:'Graph + fusion'};
const int=v=>Number.isFinite(v)?new Intl.NumberFormat('fr-FR').format(v):'N/A';
const pct=v=>Number.isFinite(v)?new Intl.NumberFormat('fr-FR',{minimumFractionDigits:1,maximumFractionDigits:2}).format(v===0?0:v*100)+' %':'N/A';
function signed(v){return (v>0?'+':'')+int(v);}
function el(tag,cls='',text=null){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==null)n.textContent=text;return n;}
function add(parent,...children){for(const child of children)if(child)parent.append(child);return parent;}
function panel(title,description=''){return add(el('section','panel'),el('h2','',title),description?el('p','description',description):null);}
function note(text,warning=false){return el('div','note'+(warning?' warning':''),text);}
function tag(text,type=''){return el('span','pg-tag'+(type?' '+type:''),text);}
function button(text,action){const b=el('button','secondary-button',text);b.type='button';b.addEventListener('click',action);return b;}
function info(label,value){return add(el('div'),el('small','',label),el('strong','',value));}
function meter(value,max){const p=el('progress','pg-meter');p.max=max;p.value=value;p.setAttribute('aria-label',`${value} tokens sur ${max}`);return p;}
function table(headers,rows){const t=el('table'),h=el('tr');headers.forEach(v=>{const th=el('th','',v);th.scope='col';h.append(th);});t.append(add(el('thead'),h));const body=el('tbody');for(const row of rows){const tr=el('tr',row.system==='adaptive_d2'?'highlight':'');row.values.forEach((v,i)=>{const c=el(i===0?'th':'td','',String(v));if(!i)c.scope='row';tr.append(c);});body.append(tr);}return add(el('div','table-wrap'),add(t,body));}
async function api(path){const res=await fetch(path,{cache:'no-store'});if(!res.ok)throw new Error('HTTP '+res.status);return res.json();}
let all=[],filtered=[],current=null,requestId=0,selection=['vector','adaptive_d2'];
const deepLink=new URLSearchParams(location.search);
if(systems.includes(deepLink.get('system')))selection[1]=deepLink.get('system');
function error(text){$('pg-error').textContent=text;$('pg-error').hidden=!text;}
function filter(){
 const old=$('pg-question').value||deepLink.get('uid'),d=$('pg-domain').value,l=$('pg-label').value,q=$('pg-search').value.trim().toLowerCase();
 filtered=all.filter(x=>(!d||d===x.domain)&&(!l||l===x.label)&&(!q||x.question.toLowerCase().includes(q)||x.uid.toLowerCase().includes(q)));
 const select=$('pg-question');select.replaceChildren();
 for(const x of filtered){const o=el('option','',`${x.uid} · ${x.question}`);o.value=x.uid;select.append(o);}
 select.disabled=!filtered.length;
 if(filtered.some(x=>x.uid===old))select.value=old;
 if(!filtered.length){++requestId;current=null;error('Aucune question ne correspond à ces filtres. Modifie la recherche.');$('pg-loading').hidden=true;$('pg-content').replaceChildren();pager();return;}
 pager();if(current?.question.uid===select.value){error('');return;}load();
}
function pager(){const i=filtered.findIndex(x=>x.uid===$('pg-question').value);$('pg-count').textContent=filtered.length?`${i+1} / ${filtered.length} questions · ${all.length} accessibles`:'0 question';$('pg-prev').disabled=i<=0;$('pg-next').disabled=i<0||i>=filtered.length-1;}
function move(delta){const i=filtered.findIndex(x=>x.uid===$('pg-question').value);const row=filtered[i+delta];if(row){$('pg-question').value=row.uid;pager();load();}}
async function load(){
 const uid=$('pg-question').value;if(!uid)return;const id=++requestId;current=null;error('');$('pg-loading').hidden=false;$('pg-content').replaceChildren();
 try{const data=await api('/api/playground/'+encodeURIComponent(uid));if(id!==requestId)return;current=data;render();}
 catch(e){if(id===requestId)error('Impossible de charger ce dossier : '+e.message);}
 finally{if(id===requestId)$('pg-loading').hidden=true;}
}
function questionPanel(data){
 const p=panel('02 · Dossier sélectionné','Question et catégorie d’origine. La catégorie affichée n’est pas une prédiction.');
 add(p,add(el('div','pg-tags'),tag(domains[data.question.domain]),tag(labels[data.question.label]),tag(data.question.uid)),el('p','pg-question-text',data.question.question));
 const details=el('details','pg-ref');add(details,el('summary','','Afficher la référence du benchmark'),el('p','',data.benchmark_reference),el('h3','','Éléments de réponse attendus'));
 const ul=el('ul');for(const evidence of data.benchmark_evidence)ul.append(el('li','',evidence));add(details,ul,el('p','pg-muted','Source de référence : '+data.benchmark_source+'. Ces données servent à l’évaluation, pas à la génération. La référence peut être incomplète ou ambiguë.'));p.append(details);return p;
}
function stage(i,title,value,description,active=false){return add(el('div','pg-stage'+(active?' pg-active':'')),el('span','stage-num',String(i)),el('h3','',title),el('strong','',value),el('p','',description));}
function flowPanel(data){
 const d=data.systems.find(x=>x.system==='adaptive_d2'),p=panel('03 · Parcours d’Adaptive D2','Visualisation des étapes du système et des valeurs réellement enregistrées pour cette question.');
 const route=stage(3,'Routage',routeNames[d.route]||d.route,'Route sauvegardée dans la campagne de récupération.',true);
 const choices=el('div','pg-choices');for(const r of ['vector','rerank','graph'])choices.append(el('span',d.route===r?'chosen':'',routeNames[r]));route.append(choices);
 const budget=stage(4,'Contexte',int(d.input_budget)+' tokens','Budget maximal du prompt (instructions incluses).',true);add(budget,meter(d.input_tokens,d.input_budget),el('p','',`${int(d.input_tokens)} tokens utilisés · ${d.selected_chunks} passages`));
 const gen=stage(5,'Génération',int(d.output_tokens)+' tokens','Réponse archivée de '+data.model.name+'.',true);
 const stages=add(el('div','pg-flow'),stage(1,'Complexité',labels[data.question.label],'Étiquette de référence. Prédiction et probabilités non enregistrées.'),stage(2,'Risques','Non enregistrés','Similarité, couverture, confiance et redondance : traces individuelles indisponibles.'),route,budget,gen);
 add(p,stages,note('Le routage D2 combine la classification et des signaux de risque pour décider entre Vector, Reranking et Graph + fusion. Le budget est adapté. Ici, seules les valeurs de sortie enregistrées sont connues ; on ne peut pas reconstituer la raison exacte du choix.'),el('p','pg-muted','Référence de modèle : '+data.model.revision+' · pas de génération en direct.'));
 return p;
}
function metricsPanel(data){
 const p=panel('04 · Comparaison des six architectures','Scores et consommation pour cette question uniquement, pas des moyennes globales.');
 const v=data.systems.find(x=>x.system==='vector'),d=data.systems.find(x=>x.system==='adaptive_d2'),delta=d.total_tokens-v.total_tokens;
 const k=add(el('div','pg-overlap'),info('Tokens totaux · Vector',int(v.total_tokens)),info('Tokens totaux · D2',int(d.total_tokens)),info('D2 − Vector',`${signed(delta)} tokens`),info('Écart relatif D2 vs Vector',pct(delta/v.total_tokens)));
 const rows=data.systems.map(r=>({system:r.system,values:[names[r.system],r.system==='graph'?'Graph':routeNames[r.route]||r.route,int(r.input_budget),int(r.input_tokens),int(r.output_tokens),int(r.total_tokens),r.selected_chunks,pct(r.rouge_l_local),pct(r.evidence_term_overlap),r.source_hit?'Oui':'Non',r.has_citation?'Oui':'Non']}));
 add(p,k,add(el('div','pg-table'),table(['Architecture','Route','Budget','Entrée','Sortie','Total','Passages','ROUGE-L','Recouvrement lexical','Source Hit','Citation présente'],rows)),note('Le ROUGE-L et le recouvrement lexical des preuves mesurent des similarités textuelles. Source Hit indique la présence du document attendu, pas la validité de la réponse. Aucun de ces scores ne constitue une validation clinique ni une note humaine.'),el('p','pg-muted','Les temps de génération par architecture ne sont pas présentés : certaines architectures partagent les mêmes générations dédupliquées.'));
 return p;
}
function picker(id,value,onChange){const label=el('label','','Architecture');label.htmlFor=id;const sel=el('select');sel.id=id;for(const s of systems){const opt=el('option','',names[s]);opt.value=s;sel.append(opt);}sel.value=value;sel.addEventListener('change',()=>onChange(sel.value));return add(el('div','control'),label,sel);}
// All candidate text is inserted as text nodes, never HTML. Citation markup only
// makes bracketed S-identifiers navigable; it does NOT verify their support.
function answerText(answer,sources,prefix){
 const node=el('div','pg-answer');const sourceIds=new Set(sources.map(s=>s.source_id));
 const pattern=/\[\s*S\d+(?:\s*[,;]\s*S\d+)*\s*\]/g;let cursor=0;
 for(const match of answer.matchAll(pattern)){
   node.append(document.createTextNode(answer.slice(cursor,match.index)));
   let groupCursor=0;
   for(const part of match[0].matchAll(/S\d+/g)){
      const id=part[0];node.append(document.createTextNode(match[0].slice(groupCursor,part.index)));
      if(sourceIds.has(id)){const a=el('a','',id);a.href='#'+prefix+'-'+id;a.title='Ouvrir le passage '+id;a.addEventListener('click',e=>{e.preventDefault();const detail=$(prefix+'-'+id);if(detail){detail.open=true;detail.scrollIntoView({block:'nearest'});detail.querySelector('summary').focus({preventScroll:true});}});node.append(a);}
      else{const b=el('span','pg-invalid',id);b.title='Identifiant absent de ce contexte';node.append(b);}
      groupCursor=part.index+id.length;
   }
   node.append(document.createTextNode(match[0].slice(groupCursor)));cursor=match.index+match[0].length;
 }
 node.append(document.createTextNode(answer.slice(cursor)));return node;
}
function answerCard(row,other,i,onChange){
 const prefix='pg-side-'+i;const p=el('article','pg-answer-card'+(row.system==='adaptive_d2'?' d2':''));
 add(p,picker('pg-system-'+i,row.system,onChange),add(el('div','pg-tags'),tag(row.system==='graph'?'Graph':routeNames[row.route]||row.route,'route'),tag('Réponse sauvegardée'),row.abstention_prefix?tag('Abstention explicite','warning'):null),add(el('div','pg-info'),info('Tokens utilisés',int(row.total_tokens)),info('Budget du prompt',int(row.input_budget)),info('Passages sélectionnés',String(row.selected_chunks)),info('ROUGE-L',pct(row.rouge_l_local))),el('h3','','Réponse générée'),answerText(row.answer,row.sources,prefix),el('p','pg-muted','Cliquer sur un identifiant [S…] pour ouvrir son passage. La présence de citations ne garantit pas leur pertinence.'),el('h3','','Passages effectivement fournis au LLM'));
 const graphLink=el('a','secondary-button','Explorer ce contexte dans le graphe');graphLink.href='/graph-explorer?'+new URLSearchParams({uid:current.question.uid,system:row.system});p.append(graphLink);
 const ids=new Set(other.sources.map(s=>s.chunk_id)),details=[];
 for(const s of row.sources){const det=el('details','pg-source');det.id=prefix+'-'+s.source_id;add(det,el('summary','',`${s.source_id} · Rang ${s.rank} · ${s.source}`),el('div','small','Passage : '+s.chunk_id),ids.has(s.chunk_id)?el('div','pg-shared','Également présent dans l’autre contexte'):null,el('pre','',s.text));details.push(det);}
 add(p,add(el('div','pg-source-actions'),button('Tout déplier',()=>details.forEach(x=>x.open=true)),button('Tout replier',()=>details.forEach(x=>x.open=false))),...details);
 return p;
}
function comparePanel(data){
 const p=panel('05 · Réponses et preuves côte à côte','Choisir deux architectures. Les sources sont comparées par identifiant de passage (chunk_id), pas par le numéro local de citation.');
 const target=el('div');p.append(target);
 function draw(){const a=data.systems.find(r=>r.system===selection[0]),b=data.systems.find(r=>r.system===selection[1]),sa=new Set(a.sources.map(s=>s.chunk_id)),sb=new Set(b.sources.map(s=>s.chunk_id)),shared=[...sa].filter(x=>sb.has(x)).length;
 const overlap=add(el('div','pg-overlap'),info('Passages communs',String(shared)),info('Exclusifs à gauche',String(sa.size-shared)),info('Exclusifs à droite',String(sb.size-shared)));
 const cols=add(el('div','pg-compare'),answerCard(a,b,0,s=>{selection[0]=s;draw();$('pg-system-0').focus();}),answerCard(b,a,1,s=>{selection[1]=s;draw();$('pg-system-1').focus();}));
 target.replaceChildren(overlap,cols);
 }
 draw();return p;
}
function render(){if(!current)return;$('pg-content').replaceChildren(questionPanel(current),flowPanel(current),metricsPanel(current),comparePanel(current));}
$('pg-domain').addEventListener('change',filter);$('pg-label').addEventListener('change',filter);$('pg-search').addEventListener('input',filter);$('pg-question').addEventListener('change',()=>{pager();load();});$('pg-prev').addEventListener('click',()=>move(-1));$('pg-next').addEventListener('click',()=>move(1));
(async()=>{try{const d=await api('/api/questions');all=d.questions;filter();}catch(e){error('Impossible de charger les questions : '+e.message);$('pg-count').textContent='Indisponible';}})();
