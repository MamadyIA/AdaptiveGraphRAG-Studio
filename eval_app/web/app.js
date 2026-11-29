'use strict';
const root=document.getElementById('root'),logout=document.getElementById('logout');
const names={fact_retrieval:'Recherche factuelle',complex_reasoning:'Raisonnement complexe',contextual_summarize:'Résumé contextuel',creative_generation:'Génération créative'};
const criteria=[['correctness','Exactitude','La réponse satisfait-elle la demande et conserve-t-elle les faits centraux ?',false],['faithfulness','Fidélité','Les affirmations factuelles sont-elles soutenues par les passages ?',true],['evidence_sufficiency','Suffisance des preuves','Les passages permettent-ils de répondre à la question, indépendamment de la réponse produite ?',false],['citation_correctness','Pertinence des citations','Les passages cités justifient-ils les affirmations auxquelles ils sont associés ?',true]];
function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;}
function append(parent,...children){parent.append(...children);return parent;}
function panel(label,text,cls=''){return append(el('section','panel '+cls),el('p','section-label',label),el('div','textbody',text));}
async function api(path,body){const response=await fetch('/api/'+path,{credentials:'same-origin',cache:'no-store',...(body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})});let data;try{data=await response.json();}catch{throw new Error('Réponse du serveur illisible.');}if(!response.ok){const msg=typeof data.detail==='string'?data.detail:'Vérifie les données saisies.';const err=new Error(msg);err.status=response.status;throw err;}return data;}
function page(node){root.replaceChildren(node);window.scrollTo(0,0);}
function entry(title,sub){return append(el('section','panel entry'),el('div','eyebrow','Étude / Protocole v1'),el('h1','',title),el('p','muted',sub));}
function button(label,cls='primary',type='button'){const b=el('button',cls,label);b.type=type;return b;}
function loginPage(message=''){
 logout.hidden=true;
 const card=entry('Évaluation des réponses','Connecte-toi avec le code individuel fourni par le responsable de l’étude. Tu retrouveras automatiquement ta progression.');
 const form=el('form'),lab=el('label','field','Code individuel'),input=el('input'),err=el('div','error',message),submit=button('Accéder à l’évaluation','primary','submit');
 input.type='password';input.id='login-code';input.name='code';input.autocomplete='current-password';input.required=true;input.minLength=16;lab.htmlFor=input.id;
 append(form,lab,input,err,submit);append(card,form);page(card);
 form.addEventListener('submit',async e=>{e.preventDefault();submit.disabled=true;err.textContent='';try{await api('login',{code:input.value.trim()});await refresh();}catch(ex){err.textContent=ex.message;submit.disabled=false;}});
}
function consentPage(session){
 const card=entry('Avant de commencer','Participant : '+session.evaluator_code);
 append(card,el('p','','Cette étude compare la qualité des réponses de plusieurs systèmes RAG. Tu examineras 66 dossiers en anglais, présentés dans un ordre aléatoire. La participation est volontaire et tu peux interrompre l’évaluation à tout moment.'),el('p','','Ton code pseudonyme, tes notes, tes commentaires et les dates d’enregistrement seront conservés pour l’analyse scientifique. N’indique aucun nom, contact ou renseignement personnel dans les commentaires. Pour toute question ou demande de retrait, contacte la personne qui t’a transmis le code.'),el('div','note','Évalue les réponses uniquement à partir des documents fournis et du barème. Les exemples médicaux sont des données de recherche. Cette activité ne constitue pas une validation clinique. Ne consulte pas les autres évaluateurs ni les résultats des architectures pendant l’annotation.'));
 const form=el('form'),check=el('input'),lab=el('label','consent-check'),err=el('div','error'),submit=button('Commencer','primary','submit');check.type='checkbox';check.required=true;append(lab,check,el('span','','J’ai lu les informations ci-dessus et j’accepte volontairement de participer.'));append(form,lab,err,submit);append(card,form);page(card);
 form.addEventListener('submit',async e=>{e.preventDefault();if(!check.checked)return;submit.disabled=true;try{await api('consent',{accept:true});await refresh();}catch(ex){err.textContent=ex.message;submit.disabled=false;}});
}
function progressBox(data){const p=el('progress');p.max=data.total;p.value=data.completed;p.setAttribute('aria-label','Progression de l’évaluation');return append(el('div','progressbox'),append(el('div','progresslabel'),el('span','','Progression'),el('strong','',data.completed+' / '+data.total)),p);}
function sourcesPanel(payload){
 const s=el('section','panel sources');append(s,append(el('h2',''),'Passages récupérés ',el('span','source-count',`(${payload.retrieved_passages.length})`)),el('p','muted','Ouvre les passages pour vérifier les affirmations. Tous les textes originaux sont conservés.'));
 const open=button('Tout déplier','quiet'),close=button('Tout replier','quiet');append(s,append(el('div','actions'),open,close));
 for(const source of payload.retrieved_passages){const d=el('details'),sum=el('summary');append(sum,el('span','citation-id','['+source.source_id+']'));if(payload.bracketed_citations.includes(source.source_id)){append(sum,el('span','source-cited','Cité dans la réponse'));}append(sum,el('span','muted',' · '+source.text.slice(0,75)+'…'));append(d,sum,el('div','textbody',source.text));append(s,d);}
 open.onclick=()=>s.querySelectorAll('details').forEach(d=>d.open=true);close.onclick=()=>s.querySelectorAll('details').forEach(d=>d.open=false);return s;
}
function ratingField(criterion,payload,rubrics){const [key,title,description,nullable]=criterion;const field=el('fieldset','rating');append(field,el('legend','',title),el('p','muted',description));
 if(key==='citation_correctness'&&!payload.bracketed_citations.length){append(field,el('div','note','Non applicable : aucune citation dans la réponse.'));return field;}
 const choices=el('div','choices');const options=[['0','Insuffisant'],['1','Partiel'],['2','Satisfaisant']];if(nullable&&key==='faithfulness')options.push(['na','N/A']);
 for(const [value,label] of options){const input=el('input');input.type='radio';input.name=key;input.value=value;input.required=true;const lab=el('label');append(lab,input,el('strong','',value==='na'?'N/A':value),el('span','',label));append(choices,lab);}
 const detail=el('details');append(detail,el('summary','','Barème détaillé (EN)'),el('div','rubric',rubrics[key]));append(field,choices,detail);return field;}
function casePage(session,data,rubrics){
 const current=data.case,payload=current.payload;
 const layout=el('div');append(layout,append(el('div','heading'),append(el('div'),el('div','eyebrow','Participant '+session.evaluator_code),el('h1','','Dossier '+current.position+' sur '+data.total)),progressBox(data)));
 const question=append(el('section','panel'),el('p','section-label',names[payload.task_type]||payload.task_type),el('div','question',payload.question));
 const ref=panel('Réponse de référence',payload.reference_answer);const ev=el('details');append(ev,el('summary','','Éléments de preuve de référence'),el('div','textbody',payload.reference_evidence.map(x=>'• '+x).join('\n')));append(ref,ev);
 const response=panel('Réponse du système anonyme',payload.candidate_answer,'candidate');
 const left=append(el('div','stack'),question,ref,response,sourcesPanel(payload));
 const form=el('form','panel formpanel');append(form,el('div','eyebrow','Annotation indépendante'),el('h2','','Attribuer les notes'),el('p','muted','Chaque critère est distinct. Accepte les paraphrases correctes ; pour les tâches créatives, la référence n’est pas un modèle obligatoire. N/A en fidélité seulement si aucune affirmation factuelle n’est évaluable.'));
 for(const c of criteria)append(form,ratingField(c,payload,rubrics));
 const comment=el('textarea');comment.id='comments';comment.name='comments';comment.maxLength=4000;comment.placeholder='Justifie les erreurs, ambiguïtés ou réserves (sans données personnelles)…';const lab=el('label','field','Commentaires (facultatifs)');lab.htmlFor=comment.id;
 const err=el('div','error'),submit=button('Enregistrer et continuer','primary','submit');append(form,lab,comment,err,submit,el('p','muted','Les notes sont définitives après enregistrement. Tu peux reprendre plus tard avec le même code.'));
 append(layout,append(el('div','workarea'),left,form));page(layout);
 form.addEventListener('submit',async e=>{e.preventDefault();const fields=new FormData(form);const scores={};for(const [key] of criteria){if(key==='citation_correctness'&&!payload.bracketed_citations.length){scores[key]=null;continue;}const value=fields.get(key);if(value===null){err.textContent='Sélectionne une note pour chaque critère applicable.';return;}scores[key]=value==='na'?null:Number(value);}
 submit.disabled=true;err.textContent='';try{await api('annotations',{review_id:current.review_id,scores,comments:comment.value});await refresh();}catch(ex){err.textContent=ex.message+' Les notes restent affichées pour réessayer.';submit.disabled=false;}});
}
async function refresh(){try{const session=await api('session');logout.hidden=false;if(!session.consented){consentPage(session);return;}const [data,rubrics]=await Promise.all([api('cases/next'),api('rubrics')]);if(!data.case){const card=entry('Évaluation terminée','Merci pour ta participation indépendante.');append(card,el('div','complete',`${data.completed} / ${data.total}`),el('p','','Toutes tes annotations sont enregistrées sur le serveur. Tu peux te déconnecter.'));page(card);return;}casePage(session,data,rubrics);}catch(ex){if(ex.status===401){loginPage();return;}const card=entry('Connexion indisponible',ex.message);const retry=button('Réessayer');retry.onclick=refresh;append(card,retry);page(card);}}
logout.addEventListener('click',async()=>{try{await api('logout',{});loginPage('Session fermée.');}catch(ex){alert(ex.message);}});refresh();
