import {getJSON as api, formatNumber} from '/studio/data.js';
const $=id=>document.getElementById(id);
const order=['vector','rerank','graph','budget_only','router_only','adaptive_d2'];
const names={vector:'Vector RAG',rerank:'Reranked RAG',graph:'Graph RAG',budget_only:'Budget Only',router_only:'Router Only',adaptive_d2:'Adaptive D2',complexity_only:'Complexity Only',adaptive_d1:'Adaptive D1'};
const categories={fact_retrieval:'Fact Retrieval',complex_reasoning:'Complex Reasoning',contextual_summarize:'Contextual Summarize',creative_generation:'Creative Generation'};
const metrics={rouge_l_local:['ROUGE-L','%',2],evidence_term_overlap:['Recouvrement lexical','%',2],source_hit:['Source Hit','%',2],source_rr:['Source MRR','%',2],input_tokens:['Tokens d’entrée','',1],output_tokens:['Tokens de sortie','',1],total_tokens:['Tokens totaux','',1],selected_chunks:['Passages sélectionnés','',2],has_citation:['Présence de citations','%',2],has_invalid_citation:['Identifiants de citation invalides','%',2],abstention_prefix:['Abstention explicite','%',2]};
const semMetrics={correctness:'Exactitude',faithfulness:'Fidélité',evidence_sufficiency:'Suffisance des preuves',citation_correctness:'Pertinence des citations'};
const pages={overview:['Vue d’ensemble','Corpus, campagne de rejeu et ressources graphes du poste local.'],performance:['Performances','Comparer les six architectures sur les mêmes questions.'],routing:['Choix des stratégies et rôle des composants','Comprendre le routage adaptatif et les études d’ablation.'],statistics:['Analyse statistique','Différences appariées et intervalles de confiance sur les questions.'],classification:['Classification','Évaluer le classificateur de complexité avant le test final.'],semantic:['Analyse sémantique','Résultats exploratoires des annotations à l’aveugle assistées par IA.'],method:['Méthodologie','Provenance, protocole et limites de l’expérimentation.']};
const color=s=>({adaptive_d2:'var(--stu-series-1, #176eae)',rerank:'var(--stu-series-4, #118c86)',graph:'var(--stu-series-2, #6e69b2)',vector:'var(--stu-series-0, #667b8d)',budget_only:'var(--stu-series-3, #bf8839)',router_only:'var(--stu-series-5, #b46588)'}[s]||'#7890a9');
const fmt=(value,digits=2)=>formatNumber(value,digits,'N/A');
const pct=(v,d=2)=>v==null?'N/A':fmt(v,d)+' %';
const signed=(v,d=2)=>v==null?'N/A':(v>0?'+':'')+fmt(v,d);
const display=(v,key)=>fmt(v,metrics[key][2])+(metrics[key][1]?' %':'');
const sortRows=rows=>[...rows].sort((a,b)=>order.indexOf(a.system)-order.indexOf(b.system));
function el(tag,cls='',text=null){const x=document.createElement(tag);if(cls)x.className=cls;if(text!==null)x.textContent=text;return x;}
function add(parent,...children){for(const x of children)if(x)parent.append(x);return parent;}
function panel(title,description=''){return add(el('section','panel'),el('h2','',title),description?el('p','description',description):null);}
function note(text,warning=false){return el('div','note'+(warning?' warning':''),text);}
function cards(items){const c=el('div','kpis');for(const [label,value,sub,em] of items)c.append(add(el('div','kpi'+(em?' emphasis':'')),el('div','label',label),el('div','value',value),el('small','',sub)));return c;}
function table(headers,rows,highlights=[]){const t=el('table'),head=el('thead'),tr=el('tr');for(const h of headers){let th=el('th','',h);th.scope='col';tr.append(th);}head.append(tr);t.append(head);const body=el('tbody');rows.forEach((row,i)=>{let r=el('tr',highlights.includes(i)?'highlight':'');row.forEach((v,j)=>{const td=el(j===0?'th':'td','',String(v??'N/A'));if(j===0)td.scope='row';r.append(td);});body.append(r);});return add(el('div','table-wrap'),add(t,body));}
function control(label,id,options,value,change){const d=el('div','control'),l=el('label','',label),s=el('select');l.htmlFor=id;s.id=id;for(const [v,name] of options){const o=el('option','',name);o.value=v;s.append(o);}s.value=value;s.addEventListener('change',()=>change(s.value));return add(d,l,s);}
function defs(entries){const d=el('dl','definition');for(const [k,v] of entries)add(d,el('dt','',k),el('dd','',String(v)));return d;}
const NS='http://www.w3.org/2000/svg';
function sv(tag,attrs={},text=null){const x=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(attrs))x.setAttribute(k,String(v));if(text!==null)x.textContent=text;return x;}
function canvas(w,h,title){const s=sv('svg',{viewBox:`0 0 ${w} ${h}`,class:'chart',role:'img','aria-label':title});s.append(sv('title',{},title));return s;}
function bars(rows,key,options={}){
 const d=options.decimals??metrics[key]?.[2]??1,suffix=options.suffix??(metrics[key]?.[1]?' %':''),w=540,left=128,right=70,rowH=36,top=15,bottom=34,plot=w-left-right,h=top+rows.length*rowH+bottom;
 const max=options.max??(metrics[key]?.[1]?100:Math.max(1,...rows.map(r=>r[key]??0))*1.12);
 const s=canvas(w,h,options.title??metrics[key]?.[0]??key);
 for(let i=0;i<=4;i++){const v=max*i/4,x=left+plot*i/4;add(s,sv('line',{x1:x,x2:x,y1:top,y2:h-bottom,class:'gridline'}),sv('text',{x,y:h-10,'text-anchor':'middle',class:'tick'},fmt(v,max<=10?1:0)));}
 rows.forEach((r,i)=>{const y=top+i*rowH+rowH/2;const label=options.label?options.label(r):names[r.system]??r.system;add(s,sv('text',{x:left-9,y:y+4,'text-anchor':'end'},label));let val=r[key];if(val==null){s.append(sv('text',{x:left+5,y:y+4},'N/A'));return;}const bw=Math.max(0,val/max*plot);add(s,sv('rect',{x:left,y:y-9,width:bw,height:18,rx:3,fill:options.color?options.color(r):color(r.system)}),sv('text',{x:left+bw+7,y:y+4,class:'value'},fmt(val,d)+suffix));});return s;
}
function scatter(rows){const w=600,h=306,L=65,R=25,T=22,B=48,plotW=w-L-R,plotH=h-T-B;const xmin=Math.max(0,Math.floor(Math.min(...rows.map(r=>r.total_tokens))/250)*250-100),xmax=Math.ceil(Math.max(...rows.map(r=>r.total_tokens))/250)*250+100,ymax=Math.max(5,Math.ceil(Math.max(...rows.map(r=>r.rouge_l_local))/5)*5+5);const x=v=>L+(v-xmin)/(xmax-xmin)*plotW,y=v=>T+plotH-v/ymax*plotH,s=canvas(w,h,'Compromis entre tokens totaux et ROUGE-L');for(let i=0;i<=4;i++){let xv=xmin+(xmax-xmin)*i/4,yv=ymax*i/4;add(s,sv('line',{x1:x(xv),x2:x(xv),y1:T,y2:h-B,class:'gridline'}),sv('text',{x:x(xv),y:h-B+17,'text-anchor':'middle',class:'tick'},fmt(xv,0)),sv('line',{x1:L,x2:w-R,y1:y(yv),y2:y(yv),class:'gridline'}),sv('text',{x:L-8,y:y(yv)+4,'text-anchor':'end',class:'tick'},fmt(yv,1)+' %'));}add(s,sv('text',{x:w/2,y:h-6,'text-anchor':'middle',class:'tick'},'Tokens totaux moyens · moins = mieux'),sv('text',{x:13,y:14,class:'tick'},'ROUGE-L (%)'));
 // Distinct system colors plus the accompanying numerical table.
 rows.forEach((r,i)=>{const cx=x(r.total_tokens),cy=y(r.rouge_l_local);const g=sv('g');g.append(sv('title',{},`${names[r.system]} : ${fmt(r.total_tokens,1)} tokens, ${pct(r.rouge_l_local)}`));g.append(sv('circle',{cx,cy,r:r.system==='adaptive_d2'?9:6,fill:color(r.system),stroke:'#fff','stroke-width':1.5}));s.append(g);});return s;}
function forest(rows,key){const w=750,L=146,R=145,plot=w-L-R,H=rows.length*42+50,extent=Math.max(.001,...rows.flatMap(r=>[Math.abs(r.ci_low),Math.abs(r.ci_high),Math.abs(r.delta)]))*1.08,x=v=>L+(v+extent)/(2*extent)*plot;const s=canvas(w,H,'Différence D2 moins chaque référence et IC à 95 %');for(let i=0;i<5;i++){let val=extent*(i-2)/2;add(s,sv('line',{x1:x(val),x2:x(val),y1:12,y2:H-34,class:i===2?'axis':'gridline'}),sv('text',{x:x(val),y:H-12,'text-anchor':'middle',class:'tick'},signed(val,metrics[key][1]?2:0)));}rows.forEach((r,i)=>{let y=20+i*42;add(s,sv('text',{x:L-8,y:y+4,'text-anchor':'end'},names[r.baseline]),sv('line',{x1:x(r.ci_low),x2:x(r.ci_high),y1:y,y2:y,stroke:'#7890a9','stroke-width':3}),sv('line',{x1:x(r.ci_low),x2:x(r.ci_low),y1:y-5,y2:y+5,stroke:'#7890a9'}),sv('line',{x1:x(r.ci_high),x2:x(r.ci_high),y1:y-5,y2:y+5,stroke:'#7890a9'}),sv('circle',{cx:x(r.delta),cy:y,r:5,fill:'#176eae'}),sv('text',{x:w-R+9,y:y+4,class:'value'},signed(r.delta,metrics[key][1]?2:1)));});return s;}
const incoming = new URLSearchParams(location.search);
const requestedView = incoming.get('vue');
let catalogData,overviewData,scopeData,page=Object.hasOwn(pages,requestedView)?requestedView:'overview',perfMetric='rouge_l_local',ciMetric='total_tokens',semMetric='correctness',semGroup='global',semValue='',requestId=0,pending=false;
let exportData=null;
function comparison(){return {v:scopeData.systems.find(r=>r.system==='vector'),d:scopeData.systems.find(r=>r.system==='adaptive_d2')};}
function scopeText(){const s=scopeData.scope;return `${s.questions} questions / architecture · ${s.observations} observations · ${s.unique_generations} générations distinctes`;}
function tableSystems(rows,keys){return table(['Architecture',...keys.map(k=>metrics[k][0])],rows.map(r=>[names[r.system],...keys.map(k=>display(r[k],k))]),rows.map((r,i)=>r.system==='adaptive_d2'?i:-1));}
function corpusSummary(audit) {
  const values = [
    ['Corpus', 'GraphRAG-Bench', true],
    ['Documents', catalogData ? fmt(catalogData.documents, 0) : 'Indisponible'],
    ['Passages', fmt(audit.graph.chunks, 0)],
    ['Graphes · fichiers présents', catalogData ? `${catalogData.graphs_present} / ${catalogData.graphs_expected}` : 'Indisponible'],
    ['Entités historiques', fmt(audit.graph.entities, 0)],
    ['Relations candidates historiques', fmt(audit.graph.syntactic_relations, 0)],
    ['Observations de la campagne', fmt(audit.generations, 0)],
    ['Archive de rejeu', 'Vérifiée', true],
  ];
  const summary = el('dl', 'stu-metrics');
  for (const [label, value, text] of values) {
    summary.append(add(el('div'), el('dt', '', label), el('dd', text ? 'stu-text-value' : '', value)));
  }
  return summary;
}

function researchPaths() {
  const list = el('ul', 'stu-paths');
  list.setAttribute('role', 'list');
  for (const [key, description] of [
    ['lab', 'Comparer G0–G5 sur les graines vectorielles archivées.'],
    ['playground', 'Suivre une question, les réponses et leurs preuves.'],
    ['topology', 'Consulter les degrés, communautés et tests de robustesse.'],
    ['report', 'Lire et imprimer le rapport en six pages.'],
    ['diagnostic', 'Vérifier les fichiers et la provenance.'],
  ]) {
    const nav = document.querySelector(`[data-destination="${key}"]`);
    if (!nav) continue;
    const link = add(el('a'), el('strong', '', nav.lastChild.textContent.trim()), el('small', '', description));
    link.href = nav.href;
    list.append(add(el('li'), link));
  }
  return add(panel('Parcours de recherche'), list);
}

function historicalHighlights(vector, adaptive) {
  const scope = scopeData.scope;
  const summary = panel('Campagne historique D2 · Qwen 7B',
    'Compromis observé entre le coût en tokens et le recouvrement lexical des réponses.');
  const economy = 100 * (1 - adaptive.total_tokens / vector.total_tokens);
  add(summary, cards([
    ['Économie de tokens D2', pct(economy), 'Face à Vector RAG', true],
    ['ROUGE-L D2', pct(adaptive.rouge_l_local), 'Similarité lexicale des réponses'],
    ['ROUGE-L Vector RAG', pct(vector.rouge_l_local), 'Même jeu de questions'],
    ['Questions finales et observations', fmt(scope.questions, 0),
      `${fmt(scope.observations, 0)} observations · ${scopeData.systems.length} configurations · ${fmt(scope.unique_generations, 0)} générations distinctes`],
  ]));
  return summary;
}

function d2Pipeline() {
  const process = panel('Pipeline D2', 'Adapter les ressources de récupération à la complexité et aux risques de la question.');
  const steps = el('ol', 'stu-pipeline');
  steps.setAttribute('role', 'list');
  for (const step of ['Question', 'Classification', 'Recherche vectorielle', 'Analyse des risques',
    'Routage adaptatif', 'Sélection du contexte', 'Génération unique']) {
    steps.append(el('li', '', step));
  }
  return add(process, steps, el('p', 'small',
    'Selon la route, D2 garde le contexte vectoriel, le reclasse ou l’enrichit par les liens du graphe.'));
}

function overview() {
  const {v, d} = comparison();
  const audit = overviewData.audit;
  const classifier = overviewData.classification.find(row => row.model === 'tfidf_logreg');
  const validation = panel('Validation du classifieur · TF-IDF et régression logistique',
    `${fmt(classifier.n, 0)} questions de validation, distinctes du test final.`);
  add(validation, defs([
    ['Macro-F1 de validation', pct(classifier.macro_f1 * 100)],
    ['Accuracy de validation', pct(classifier.accuracy * 100)],
  ]));

  const root = el('div');
  const campaign = panel('Coût par architecture', 'Tokens d’entrée et de sortie, moyenne par réponse sur le périmètre sélectionné.');
  add(campaign, bars(scopeData.systems, 'total_tokens'));
  add(root, historicalHighlights(v, d), add(el('div','two-col'), d2Pipeline(), validation), corpusSummary(audit),
    add(el('div', 'stu-overview-grid'), campaign, researchPaths()));

  const quality = panel('Qualité lexicale', 'Le ROUGE-L compare la formulation des réponses à celle des références.');
  add(quality, bars(scopeData.systems, 'rouge_l_local'),
    el('p', 'small', `Adaptive D2 · ${pct(d.rouge_l_local)} (${signed(d.rouge_l_local-v.rouge_l_local)} pts vs Vector)`));
  add(root, quality,
    note('Le test final concerne ce corpus et Qwen 7B. Les relations du graphe restent des candidates et le ROUGE-L mesure uniquement la similarité lexicale.'));
  return root;
}
function performanceView(){const rows=scopeData.systems,{v,d}=comparison();const root=el('div');add(root,cards([['Tokens D2',fmt(d.total_tokens,1),`${signed(d.total_tokens-v.total_tokens,1)} tokens vs Vector`,true],['ROUGE-L D2',pct(d.rouge_l_local),`${signed(d.rouge_l_local-v.rouge_l_local)} pts vs Vector`],['Source Hit D2',pct(d.source_hit),`${signed(d.source_hit-v.source_hit)} pts vs Vector`],['Recouvrement lexical D2',pct(d.evidence_term_overlap),`${signed(d.evidence_term_overlap-v.evidence_term_overlap)} pts vs Vector`]]));let p=panel('Comparer les architectures','Sélectionne la métrique à afficher. Toutes les moyennes utilisent les mêmes questions.');add(p,control('Métrique','perf-metric',Object.entries(metrics).map(([k,[n]])=>[k,n]),perfMetric,v=>{perfMetric=v;render();}),bars(rows,perfMetric));let trade=panel('Qualité–coût','Un point = une architecture. Les valeurs exactes se trouvent dans le tableau ci-dessous.');add(trade,scatter(rows));const key=el('div','legend');for(const r of rows){const s=el('span');const sw=el('i',r.system==='adaptive_d2'?'d2':r.system);s.append(sw,document.createTextNode(names[r.system]));key.append(s);}add(trade,key);add(root,add(el('div','two-col'),p,trade));let t=panel('Tableau complet','Scores de récupération et de génération en % ou tokens moyens.');add(t,tableSystems(rows,['rouge_l_local','source_hit','source_rr','evidence_term_overlap','input_tokens','output_tokens','total_tokens','selected_chunks']),tableSystems(rows,['has_citation','has_invalid_citation','abstention_prefix']));add(root,t,note('Source Hit = présence du document de référence dans les passages sélectionnés. Source MRR = rang réciproque de sa première occurrence. Le recouvrement lexical des preuves est un proxy local, pas l’Evidence Recall officiel. La présence ou la validité syntaxique d’une citation ne prouve pas son bien-fondé. Le temps de génération n’est pas comparable entre systèmes car des prompts identiques ont été réutilisés.'));exportData=rows;return root;}
function routing(){const root=el('div'),r=scopeData.routing,rows=scopeData.systems.filter(v=>['vector','budget_only','router_only','adaptive_d2'].includes(v.system));let p=panel('Distribution des routes D2','Nombre de questions par stratégie réellement archivée.');let n=scopeData.scope.questions;add(p,bars(r.map(x=>({system:x.route,count:x.count})), 'count',{max:n,decimals:0,suffix:'',label:x=>({vector:'Vector',rerank:'Rerank',graph:'Graphe + fusion'}[x.system]),title:'Routes D2'}),note(`${r.filter(x=>x.route!=='vector').reduce((sum,x)=>sum+x.count,0)} / ${n} questions ont utilisé une stratégie avancée. Les risques et probabilités intermédiaires ne sont pas archivés pour chaque question finale.`));let b=panel('Budgets contextuels D2','Limites maximales du prompt, pas des tokens effectivement consommés.');let cfg=overviewData.d2_config;add(b,table(['Complexité','Budget'],Object.entries(cfg.budgets).map(([k,v])=>[categories[k],fmt(v,0)+' tokens'])),el('p','small',`Fact Retrieval après reranking : ${fmt(cfg.fact_expanded_budget,0)} tokens. Top K = ${cfg.top_k}, candidats rerank = ${cfg.candidate_k}.`));add(root,add(el('div','two-col'),p,b));let a=panel('Étude d’ablation finale','Vector (référence), Budget Only, Router Only et D2 complet.');add(a,tableSystems(rows,['rouge_l_local','evidence_term_overlap','source_hit','input_tokens','total_tokens']));let ab1=panel('Effet observé sur les tokens'),ab2=panel('Effet observé sur ROUGE-L');add(ab1,bars(rows,'total_tokens'));add(ab2,bars(rows,'rouge_l_local'));add(root,a,add(el('div','two-col'),ab1,ab2),note('Le budget de Budget Only dépend de la route théorique calculée par D2 ; Router Only conserve une logique de sélection liée aux risques D2. Ces comparaisons ne constituent pas un plan factoriel causal parfaitement indépendant.'));let pilot=panel('Historique : pilote de validation (20 questions)','Les six configurations du pilote diffèrent des six configurations du test final. Données non filtrées par le périmètre final.');add(pilot,table(['Architecture','ROUGE-L','Tokens pipeline','Temps total moyen (s)'],overviewData.pilot.map(r=>[names[r.system],pct(100*r.rouge_l),fmt(r.pipeline_tokens,1),fmt(r.latency_s,2)])),el('p','small','D1 incluait des appels de validation LLM ; D2 les supprime. Les temps historiques ne doivent pas être comparés aux temps de la campagne finale.'));add(root,pilot);exportData=rows;return root;}
function statistics(){let root=el('div'),p=panel('Différence appariée : D2 − référence','IC descriptifs à 95 % par bootstrap stratifié domaine × complexité ; 20 000 rééchantillonnages des questions.');let rows=scopeData.paired.filter(r=>r.metric===ciMetric),vec=rows.find(r=>r.baseline==='vector'),unit=metrics[ciMetric][1]?'points de pourcentage':'tokens',dec=metrics[ciMetric][1]?2:1;add(root,cards([['Différence D2 − Vector',signed(vec.delta,dec),unit,true],['IC 95 % · borne basse',signed(vec.ci_low,dec),unit],['IC 95 % · borne haute',signed(vec.ci_high,dec),unit],['Questions appariées',fmt(vec.n,0),`${scopeData.bootstrap.strata} strates`]]));add(p,control('Métrique','ci-metric',Object.keys(metrics).filter(k=>scopeData.paired.some(r=>r.metric===k)).map(k=>[k,metrics[k][0]]),ciMetric,v=>{ciMetric=v;render();}),forest(rows,ciMetric),table(['Référence','Δ D2 − réf.','IC 95 %','D2 > réf.','Égalité','D2 < réf.'],rows.map(r=>[names[r.baseline],signed(r.delta,dec),`[${fmt(r.ci_low,dec)} ; ${fmt(r.ci_high,dec)}]`,r.higher,r.equal,r.lower])));add(root,p);if(ciMetric.endsWith('_tokens')){let e=panel('Économie relative de tokens','Réduction du rapport des moyennes, avec IC bootstrap. Positive = moins de tokens pour D2.');add(e,table(['Référence','Réduction','IC 95 %'],rows.map(r=>[names[r.baseline],pct(r.reduction_pct),`[${pct(r.reduction_ci_low)} ; ${pct(r.reduction_ci_high)}]`])));root.append(e);}add(root,note('IC recalculés localement sur les observations archivées, avec seed 20261128. Ils sont conditionnels à l’échantillon, ne modélisent pas les dépendances entre questions d’un même document et ne sont pas ajustés pour comparaisons multiples. Un IC qui inclut zéro ne démontre pas une équivalence. Aucun test de non-infériorité ni p-value n’est calculé ici.',true));exportData=rows;return root;}
function classification(){let root=el('div'),rows=overviewData.classification,c=rows.find(r=>r.model==='tfidf_logreg'),base=rows.find(r=>r.model==='majority');add(root,cards([['Accuracy',pct(c.accuracy*100),'TF-IDF + logreg',true],['Macro-F1',pct(c.macro_f1*100),'Validation',true],['Questions de validation',fmt(c.n,0),'Séparées du test final'],['Baseline majoritaire',pct(base.accuracy*100),'Accuracy']]));let p=panel('Comparaison sur la validation','Modèle entraîné sur le corpus d’apprentissage et évalué sur le jeu de validation archivé.');add(p,table(['Modèle','N','Accuracy','Macro-F1','Inférence ms / question'],rows.map(r=>[r.model==='majority'?'Majorité':'TF-IDF + régression logistique',r.n,pct(100*r.accuracy),pct(100*r.macro_f1),fmt(r.inference_ms_per_question,4)])));let chart=panel('Macro-F1');add(chart,bars(rows.map(r=>({system:r.model,score:r.macro_f1*100})),'score',{max:100,decimals:2,suffix:' %',label:r=>r.system==='majority'?'Majorité':'TF-IDF + LR',color:r=>r.system==='majority'?'#7890a9':'#176eae',title:'Macro-F1 validation'}));add(root,add(el('div','two-col'),p,chart));let cat=panel('Les quatre catégories','Catégories du benchmark, pas prédictions du classificateur.');add(cat,table(['Catégorie','Type de requête','N test final / domaine'],[['Fact Retrieval','Fait ciblé',10],['Complex Reasoning','Combinaison de plusieurs informations',10],['Contextual Summarize','Synthèse de passages',10],['Creative Generation','Production créative fondée sur les sources',10]]));add(root,cat,note('Ces métriques sont celles du jeu de validation de 347 questions. L’accuracy et la macro-F1 sur les 80 questions du test final ne sont pas disponibles dans les résultats de cette campagne.'));exportData=rows;return root;}
function semantic(){const root=el('div'),s=overviewData.semantic;const groupOpts=[['global','Toutes les 16 questions'],['domain','Par domaine'],['complexity','Par complexité']];let p=panel('Scores sémantiques par architecture','Notes 0/1/2 normalisées sur 100 ; N/A exclu des moyennes.');add(p,control('Périmètre qualitatif','sem-group',groupOpts,semGroup,v=>{semGroup=v;semValue=v==='domain'?'novel':v==='complexity'?'fact_retrieval':'';render();}));let rows=s[semGroup];if(semGroup!=='global'){const field=semGroup==='domain'?'domain':'label',opts=semGroup==='domain'?[['novel','Novel'],['medical','Medical']]:Object.entries(categories);if(!semValue)semValue=opts[0][0];add(p,control('Sous-groupe','sem-value',opts,semValue,v=>{semValue=v;render();}));rows=rows.filter(r=>r[field]===semValue);}rows=sortRows(rows);let d=rows.find(r=>r.system==='adaptive_d2'),v=rows.find(r=>r.system==='vector');add(root,cards([['Questions / architecture',fmt(d.observations,0),'Échantillon qualitatif'],['Exactitude D2',pct(d.correctness),`${signed(d.correctness-v.correctness)} pts vs Vector`,true],['Fidélité D2',pct(d.faithfulness),`${d.faithfulness_n}/${d.observations} notes applicables`],['Suffisance D2',pct(d.evidence_sufficiency),'Jugement sur les passages']]));add(root,note('ÉVALUATION EXPLORATOIRE ASSISTÉE PAR IA : 66 dossiers distincts, 96 observations, 16 questions. Pas de validation humaine indépendante à ce stade. Pas de validation clinique. Ne pas confondre ces scores avec les résultats quantitatifs sur 80 questions.',true));add(p,control('Critère','sem-metric',Object.entries(semMetrics),semMetric,v=>{semMetric=v;render();}),bars(rows,semMetric,{max:100,decimals:2,suffix:' %',title:semMetrics[semMetric]}),table(['Architecture',...Object.values(semMetrics),'Présence citations'],rows.map(r=>[names[r.system],...Object.keys(semMetrics).map(k=>`${pct(r[k])} (${r[k+'_n']}/${r.observations})`),pct(r.citation_rate_pct)]),rows.map((r,i)=>r.system==='adaptive_d2'?i:-1)));add(root,p);let pair=panel('Comparaisons appariées D2 · échantillon complet','Uniquement les questions où les deux notes sont applicables. Ce tableau global ne suit pas le filtre ci-dessus.');add(pair,table(['Référence','Critère','N apparié','Δ points','D2 meilleur','Égalité','D2 inférieur'],s.paired.filter(r=>r.metric===semMetric).map(r=>[names[r.baseline],semMetrics[r.metric],r.paired_questions,signed(r.delta_percentage_points),r.wins,r.ties,r.losses])),note('Les taux de citation et les scores de pertinence des citations mesurent des propriétés différentes. La comparaison appariée est préférable lorsque les nombres de notes applicables diffèrent.'));root.append(pair);exportData=rows;return root;}
function method(){const a=overviewData.audit;let root=el('div'),p=panel('Protocole et provenance','Le serveur vérifie les empreintes et les correspondances avant de présenter les résultats.');add(p,defs([['Corpus','GraphRAG-Bench — Novel et Medical'],['Test final',`${a.questions} questions · ${a.generations} observations · ${a.unique_generations} générations distinctes`],['Évaluation qualitative',`${a.blind_cases} dossiers anonymisés · 96 observations · 16 questions`],['Questions réservées',`${a.reserved_questions} exclues de l’API de rejeu`],['Archives vérifiées',a.archives_verified],['Fichiers sémantiques',a.semantic_files_verified],['Empreinte du bundle',a.bundle_sha256],['Protocole figé',a.protocol_sha256],['Campagne Qwen',a.generation_campaign]]));let g=panel('Configuration du routage','Valeurs originales, non modifiées après le test.');add(g,defs(Object.entries(overviewData.d2_config.thresholds).map(([k,v])=>[k,v])),defs(Object.entries(overviewData.d2_config.graph_config).map(([k,v])=>[k,v])));let l=panel('Limites et lecture des résultats');for(const t of ['Le test comporte 80 questions échantillonnées, et non l’intégralité du benchmark. Les documents peuvent induire une dépendance entre questions. Le domaine médical est représenté par un seul document agrégé.','La qualité lexicale et la suffisance des preuves ne démontrent pas la correction clinique. Les relations du graphe sont des relations syntaxiques candidates.','Les 16 questions d’analyse sémantique ont été évaluées par ChatGPT. Le juge Mistral a échoué sur la validation réelle ; ses scores ne sont pas utilisés comme résultats finaux.','Les scores de validation du classificateur ne sont pas des scores de test final. Les temps de génération par architecture ne sont pas comparables en raison de la déduplication des prompts.','Le serveur scientifique est privé et local. Ne pas partager ce port avec les évaluateurs, ni les archives contenant les correspondances anonymes. Le service d’annotation séparé reste inchangé.'])l.append(el('p','',t));add(root,p,g,l);return root;}
const renderers={overview,performance:performanceView,routing,statistics,classification,semantic,method};
function render(){if(!overviewData||!scopeData||pending)return;exportData=null;const [title,subtitle]=pages[page];$('page-title').textContent=title;$('subtitle').textContent=subtitle;$('eyebrow').textContent=page==='semantic'?'ÉVALUATION EXPLORATOIRE':page==='overview'?'ESPACE SCIENTIFIQUE':'CAMPAGNE HISTORIQUE';$('filters').hidden=!['overview','performance','routing','statistics'].includes(page);$('scope-note').textContent=scopeText();$('content').replaceChildren(renderers[page]());$('export').hidden=!exportData;}
async function refresh(){const id=++requestId;pending=true;$('loading').hidden=false;$('error').hidden=true;$('export').hidden=true;$('content').replaceChildren();const params=new URLSearchParams();if($('domain').value)params.set('domain',$('domain').value);if($('complexity').value)params.set('label',$('complexity').value);try{const endpoint=page==='overview'?'/api/dashboard/home':'/api/dashboard/scope';const data=await api(endpoint+'?'+params);if(id!==requestId)return;if(page==='overview'){overviewData=data;catalogData=data.catalog;}scopeData=data;pending=false;render();}catch(e){if(id!==requestId)return;$('error').textContent='Impossible de charger les résultats : '+e.message;$('error').hidden=false;$('content').replaceChildren();$('export').hidden=true;}finally{if(id===requestId){pending=false;$('loading').hidden=true;}}}
function exportCSV(){if(!exportData?.length)return;const keys=Object.keys(exportData[0]),escape=v=>'"'+String(v??'').replaceAll('"','""')+'"';const csv='\ufeff'+[keys.map(escape).join(';'),...exportData.map(r=>keys.map(k=>escape(r[k])).join(';'))].join('\r\n');const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));const a=el('a');a.href=url;a.download=`agrag_${page}_${page==='semantic'?semGroup+'_'+(semValue||'all'):($('domain').value||'all')+'_'+($('complexity').value||'all')}.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
const viewFilters = [['domain', 'domain'], ['complexity', 'label']];
for (const [id, key] of viewFilters) {
  const control = $(id);
  if ([...control.options].some(option => option.value === incoming.get(key))) control.value = incoming.get(key);
  control.addEventListener('change', () => {
    const url = new URL(location.href);
    for (const [id, key] of viewFilters) {
      if ($(id).value) url.searchParams.set(key, $(id).value);
      else url.searchParams.delete(key);
    }
    history.replaceState(null, '', url);
    refresh();
  });
}
$('export').addEventListener('click', exportCSV);
(async () => {
  try {
    if (page !== 'overview') overviewData = await api('/api/dashboard/overview');
    await refresh();
  } catch (error) {
    $('loading').hidden = true;
    $('error').hidden = false;
    $('error').textContent = 'Erreur de démarrage : ' + error.message;
  }
})();
