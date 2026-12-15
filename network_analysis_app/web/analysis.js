'use strict';
const $=id=>document.getElementById(id);
const num=(x,d=0)=>Number(x).toLocaleString('fr-FR',{minimumFractionDigits:d,maximumFractionDigits:d});
const pct=(x,d=2)=>num(Number(x)*100,d)+' %';
const SVG = 'http://www.w3.org/2000/svg';
function chartElement(tag, attributes, label) {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (label !== undefined) node.textContent = label;
  return node;
}

function drawDegrees(points, label) {
  const first = 63, top = 15, endX = 450, endY = 215;
  const xMax = Math.max(1, Math.ceil(Math.log10(points.at(-1).degree)));
  const yMax = Math.max(1, Math.ceil(-Math.log10(points.at(-1).ccdf)));
  const x = degree => first + Math.log10(degree) / xMax * (endX - first);
  const y = probability => top - Math.log10(probability) / yMax * (endY - top);
  const svg = chartElement('svg', {viewBox:'0 0 482 262', role:'img', 'aria-label':'Distribution cumulative des degrés · ' + label});
  for (let power = 0; power <= xMax; power++) {
    const degree = 10 ** power;
    const px = x(degree);
    svg.append(chartElement('line', {x1:px,x2:px,y1:top,y2:endY,class:'na-grid'}),
      chartElement('text', {x:px,y:endY+18,'text-anchor':'middle'}, num(degree)));
  }
  for (let power = 0; power <= yMax; power++) {
    const probability = 10 ** -power;
    const py = y(probability);
    svg.append(chartElement('line', {x1:first,x2:endX,y1:py,y2:py,class:'na-grid'}),
      chartElement('text', {x:first-7,y:py+4,'text-anchor':'end'}, pct(probability,Math.max(0,power-2))));
  }
  svg.append(chartElement('polyline', {
    points:points.map(row => `${x(row.degree)},${y(row.ccdf)}`).join(' '),
    fill:'none', class:'na-series',
  }));
  svg.append(chartElement('text', {x:(first+endX)/2,y:endY+38,'text-anchor':'middle'}, 'Degré k (voisins)'),
    chartElement('text', {x:6,y:top+15}, 'P(K ≥ k)'));
  return svg;
}

let degreeRequest;
async function updateDegrees() {
  degreeRequest?.abort();
  const controller = new AbortController();
  degreeRequest = controller;
  const figure = $('degree-figure');
  figure.hidden = true;
  $('degree-status').textContent = 'Chargement de la distribution…';
  const parameters = new URLSearchParams({layer:$('layer').value,domain:$('domain').value});
  try {
    const response = await fetch('/api/network-analysis/degrees?' + parameters, {signal:controller.signal});
    if (!response.ok) throw Error('HTTP ' + response.status);
    const data = await response.json();
    if (controller.signal.aborted) return;
    const points = data.points.filter(row => row.degree > 0 && row.ccdf > 0);
    if (!points.length) {
      $('degree-status').textContent = 'Aucune mesure pour ce périmètre.';
      return;
    }
    const label = `${$('layer').selectedOptions[0].text} · ${$('domain').selectedOptions[0].text}`;
    const caption = $('degree-caption');
    caption.textContent = label;
    figure.replaceChildren(drawDegrees(points, label), caption);
    $('degree-status').textContent = '';
    figure.hidden = false;
  } catch (error) {
    if (!controller.signal.aborted) $('degree-status').textContent = 'Distribution interactive indisponible. La figure de référence et le CSV restent accessibles.';
  }
}

function fill(id,rows){const t=$(id);t.replaceChildren();for(const row of rows){const tr=document.createElement('tr');for(const value of row){const td=document.createElement('td');td.textContent=String(value);tr.append(td)}t.append(tr)}}
function cards(id,rows){const root=$(id);root.replaceChildren();for(const [label,value,caption] of rows){const c=document.createElement('div');c.className='kpi';for(const [cls,text] of [['label',label],['value',value],['small',caption]]){const v=document.createElement('div');v.className=cls;v.textContent=text;c.append(v)}root.append(c)}}
async function load(){try{const r=await fetch('/api/network-analysis');if(!r.ok)throw new Error('HTTP '+r.status);const data=await r.json(),s=data.summary,g=s.raw,c=s.communities;
 cards('raw',[['Nœuds',num(g.nodes),'Graphe complet'],['Arêtes originales',num(g.raw_edges),'Multigraphe orienté'],['Composantes faibles',num(g.weak_components),'Une par document'],['Couples orientés uniques',num(g.unique_directed_pairs),'Sans répétition']]);
 const layerNotes={full_simple:'Projection simple non orientée de tous les liens. Les degrés comptent les voisins distincts.',mentions:'Réseau biparti : entités et passages. Densité bipartie = liens / (nombre entités × nombre passages). Le clustering triangulaire est nul par construction.',syntax_only:'Sous-graphe des entités impliquées dans les relations candidates. Les entités sans relation sont exclues. Ce ne sont pas des faits vérifiés.'};
 function topology(){const v=s.topology.find(x=>x.layer===$('layer').value&&x.scope===$('domain').value);fill('metrics',[['Nœuds',num(v.nodes)],['Arêtes simples',num(v.edges)],['Densité simple',pct(v.density,6)],['Densité bipartie',v.bipartite_density===null?'N/A':pct(v.bipartite_density,6)],['Degré moyen',num(v.mean_degree,3)],['Degré médian',num(v.median_degree)],['Degré maximal',num(v.max_degree)],['Nœuds de degré 1',pct(v.degree_one_fraction)],['Composantes connexes',num(v.components)],['Plus grande composante',num(v.largest_component)],['Triangles',num(v.triangles)],['Clustering moyen',num(v.average_clustering,5)],['Transitivité',num(v.transitivity,5)],['Assortativité',v.degree_assortativity===null?'N/A':num(v.degree_assortativity,5)]]);$('layer-note').textContent=layerNotes[v.layer]}
 for (const filter of ['layer','domain']) {
  $(filter).addEventListener('change', () => { topology(); updateDegrees(); });
 }
 topology();
 updateDegrees();
 cards('community-kpis',[['Communautés locales',num(c.total_local_communities),'Somme des partitions Louvain'],['Modularité documents',num(c.document_partition_modularity,3),'Partition imposée'],['Modularité locale pondérée',num(c.edge_weighted_within_document_modularity,3),'Pondération par arêtes']]);
 fill('communities',data.communities.map(x=>[x.document,num(x.nodes),num(x.communities),num(x.modularity,4)]));fill('pagerank',s.pagerank.map(x=>[x.domain==='medical'?'Médical':'Littéraire',num(x.degree_pagerank_spearman,4),pct(x.uniform_seed_document_mass),pct(x.personalized_seed_document_mass),num(x.personalized_status.iterations)]));
 function robust(){const pool=$('pool').value,rr=data.robustness.filter(x=>x.pool===pool),target=rr.filter(x=>x.strategy==='degree_static');fill('robustness',target.map(x=>{const a=rr.find(y=>y.strategy==='random'&&y.removed_fraction===x.removed_fraction);return [pct(x.removed_fraction,0),pct(x.connected_pair_retention,3),pct(a.connected_pair_retention,3),num(x.chunks_removed_mean)]}));$('robust-chart').src='/network-analysis/files/'+(pool==='all'?'02':'03')+'_robustesse.png';$('robust-note').textContent=pool==='all'?'Les attaques ciblées touchent surtout les passages, ce qui explique une forte fragmentation.':'Les passages sont maintenus : cette expérience isole l’effet de la suppression des entités.'}
 $('pool').addEventListener('change',robust);robust();$('provenance').textContent='Archive SHA-256 : '+s.source_sha256+' · Graine : '+s.seed+' · NetworkX '+s.environment.networkx+' · SciPy '+s.environment.scipy;$('body').hidden=false;$('status').hidden=true;
 }catch(e){$('status').textContent='Impossible de charger les mesures : '+e.message;}}
load();
