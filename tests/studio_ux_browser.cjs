const {chromium} = require('playwright');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {performance} = require('node:perf_hooks');
const {execFileSync} = require('node:child_process');

const pages = [
  ['accueil','/','#content :is(.kpi, .stu-metrics)'],
  ['playground','/playground','#pg-question option'],
  ['graph-lab','/graph-lab','#content:not([hidden])'],
  ['g5','/graph-lab-spacy','#relations details, table'],
  ['explorateur','/graph-explorer','#gx-content:not([hidden])'],
  ['topologie','/network-analysis','#body:not([hidden])'],
  ['rapport','/scientific-report','html[data-report-ready=true]'],
];
const sizes = [[1366,768],[1920,1080],[768,1024]];
(async () => {
  const stage = process.argv[2];
  assert.ok(['before', 'after', 'live'].includes(stage), 'Usage: node tests/studio_ux_browser.cjs before|after|live');
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH,headless:true});
  if (stage === 'live') {
    try { await validateLive(browser); }
    finally { await browser.close(); }
    return;
  }
  console.log('Chromium', browser.version());
  const results = [];
  const checksOnly = process.argv.includes('--checks-only');
  const memory = process.argv.includes('--memory') ? await memorySampler(browser) : null;
  const footprints = [];
  const target = process.env.STUDIO_QA_DIR || '.cache/studio-ux-browser/' + stage;
  fs.mkdirSync(target, {recursive:true});
  try {
    for (const [width,height] of checksOnly ? [] : sizes) {
      const context = await browser.newContext({viewport:{width,height},reducedMotion:'reduce'});
      const outside=[];
      await context.route('**/*', route => {
        const url=route.request().url();
        if(url.startsWith('http://127.0.0.1:8000/')) return route.continue();
        outside.push(url);
        return route.abort();
      });
      const page = await context.newPage();
      const cdp = await context.newCDPSession(page);
      await cdp.send('Performance.enable');
      for (const [name,url,ready] of pages) {
        const errors=[];
        const onError = error => errors.push(error.message);
        page.on('pageerror',onError);
        const start=performance.now();
        const response=await page.goto('http://127.0.0.1:8000'+url);
        const received=Math.round(performance.now()-start);
        let readyError;
        try {
          await page.locator(ready).first().waitFor({state:'attached',timeout:15000});
          if (stage==='after' && name==='graph-lab') {
            await page.waitForFunction(()=>document.querySelector('#retrieval')?.innerText.includes('G5'),{},{timeout:15000});
          }
          if (stage==='after' && name==='topologie') await page.locator('#degree-figure svg').waitFor();
        }
        catch(error) { readyError=error.message.split('\n')[0]; }
        const readyMs=Math.round(performance.now()-start);
        const metrics=Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map(item=>[item.name,item.value]));
        const dimensions=await page.evaluate(()=>({scroll:document.documentElement.scrollWidth,requests:(window.performance.getEntriesByType?.('resource') ?? []).length,bytes:(window.performance.getEntriesByType?.('resource') ?? []).reduce((sum,entry)=>sum+entry.encodedBodySize,0)}));
        if (memory && width===1366) footprints.push({name,...await memory()});
        const result={name,width,height,status:response.status(),documentMs:received,readyMs,heapMiB:+(metrics.JSHeapUsedSize/1048576).toFixed(2),...dimensions,errors,readyError};
        if (name==='explorateur' && !readyError) {
          const interaction=performance.now();
          await page.locator('#gx-plus').click();
          await page.locator('#gx-reset').click();
          result.zoomAndResetMs=Math.round(performance.now()-interaction);
          await page.evaluate(()=>window.scrollTo(0,0));
        }
        await page.screenshot({path:target+'/'+name+'-'+width+'.png'});
        if (name==='rapport'&&width===1366&&!readyError) {
          const bytes=await page.pdf({
            path:stage==='after' ? target+'/rapport-a4.pdf' : undefined,
            format:'A4',printBackground:true,preferCSSPageSize:true,
          });
          result.printPages=(Buffer.from(bytes).toString().match(/\/Type\s*\/Page\b/g)||[]).length;
        }
        results.push(result);
        console.log(JSON.stringify(result));
        page.off('pageerror',onError);
        assert.equal(response.status(),200);
        assert.equal(readyError,undefined,name);
        assert.equal(errors.length,0,name);
        assert.ok(dimensions.scroll<=width,JSON.stringify(result));
        if (result.printPages !== undefined) assert.equal(result.printPages,6);
      }
      assert.deepEqual(outside,[]);
      await context.close();
    }
    if (stage === 'after') await validate(browser, target);
  } finally {
    if (!checksOnly) fs.writeFileSync(target+'/mesures.json', JSON.stringify(results,null,2)+'\n');
    if (memory) fs.writeFileSync(target+'/memoire.json', JSON.stringify(footprints,null,2)+'\n');
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});


async function validate(browser, target) {
  const axePath=require.resolve('axe-core/axe.min.js');
  const context=await browser.newContext({viewport:{width:1366,height:768},colorScheme:'light',reducedMotion:'reduce',bypassCSP:true});
  const outside=[], errors=[], audits=[];
  await context.route('**/*',route=>{
    const url=route.request().url();
    if(url.startsWith('http://127.0.0.1:8000/')) return route.continue();
    outside.push(url);
    return route.abort();
  });
  const page=await context.newPage();
  page.on('pageerror', error=>errors.push(error.message));
  async function open(url) {
    assert.equal((await page.goto('http://127.0.0.1:8000'+url)).status(),200);
  }
  async function axe(name) {
    if (!await page.evaluate(()=>typeof window.axe?.run==='function')) await page.addScriptTag({path:axePath});
    const audit=await page.evaluate(async()=>window.axe.run({
      runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']},
    }));
    audits.push({
      name,
      violations:audit.violations.map(issue=>({
        id:issue.id, impact:issue.impact,
        nodes:issue.nodes.map(node=>({target:node.target, issue:node.failureSummary})),
      })),
      manual:audit.incomplete.map(issue=>({id:issue.id,nodes:issue.nodes.length})),
    });
  }
  try {
    await open('/');
    await page.locator('.stu-metrics').waitFor();
    assert.match(await page.locator('.stu-metrics').innerText(),/21/);
    assert.match(await page.locator('.stu-metrics').innerText(),/6 \/ 6/);
    await page.keyboard.press('Tab');
    assert.equal(await page.locator(':focus').getAttribute('href'),'#main');
    await page.keyboard.press('Enter');
    assert.equal(await page.locator(':focus').getAttribute('id'),'main');
    await axe('Accueil · clair');
    await page.locator('#stu-theme').selectOption('dark');
    await axe('Accueil · sombre');
    await page.evaluate(()=>window.scrollTo(0,0));
    await page.screenshot({path:target+'/accueil-sombre-1366.png'});
    await page.locator('#stu-present').click();
    assert.equal(await page.locator('#stu-sidebar').isVisible(),false);
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#stu-sidebar').isVisible(),true);
    await page.locator('#stu-theme').selectOption('light');
    assert.match(await page.locator('main').innerText(),/11,99\s*%/);
    assert.match(await page.locator('main').innerText(),/19,94\s*%/);
    assert.match(await page.locator('main').innerText(),/20,41\s*%/);
    assert.match(await page.locator('main').innerText(),/82,07\s*%/);
    assert.match(await page.locator('main').innerText(),/81,56\s*%/);
    assert.equal(await page.locator('.stu-pipeline li').count(),7);
    await page.locator('#domain').selectOption('medical');
    await page.getByText(/40 questions \/ architecture/).waitFor();
    assert.match(await page.locator('main').innerText(),/82,07\s*%/);
    await page.getByText('Outils avancés', {exact:true}).click();
    await page.locator('[data-destination="performance"]').click();
    await page.getByRole('heading',{name:'Performances',exact:true}).waitFor();
    await page.locator('#domain').selectOption('medical');
    await page.getByText(/40 questions \/ architecture/).waitFor();
    assert.match(page.url(),/domain=medical/);
    await page.reload();
    await page.getByText(/40 questions \/ architecture/).waitFor();
    const csv=page.waitForEvent('download');
    await page.locator('#export').click();
    assert.match((await csv).suggestedFilename(),/\.csv$/);

    await open('/graph-lab');
    await page.waitForFunction(()=>document.querySelector('#retrieval').innerText.includes('G5'));
    assert.equal(await page.locator('#retrieval tr').count(),6);
    await page.locator('#domain').selectOption('medical');
    await page.locator('#variant-filters').getByLabel('G0',{exact:true}).uncheck();
    assert.equal(await page.locator('#retrieval tr').count(),5);
    await page.reload();
    await page.waitForFunction(()=>document.querySelector('#retrieval').innerText.includes('G5'));
    assert.equal(await page.locator('#domain').inputValue(),'medical');
    assert.equal(await page.locator('#retrieval tr').count(),5);
    await axe('Graph Lab · comparaison');
    const retrievalLink=page.locator('#export-retrieval');
    const exportParams=new URL(await retrievalLink.getAttribute('href'),'http://127.0.0.1:8000').searchParams;
    assert.equal(exportParams.get('domain'),'medical');
    assert.deepEqual(exportParams.getAll('variant'),['G1','G2','G3','G4','G5']);
    const retrievalDownload=page.waitForEvent('download');
    await retrievalLink.click();
    const retrievalFile=await retrievalDownload;
    assert.match(retrievalFile.suggestedFilename(),/\.csv$/);
    const exported=fs.readFileSync(await retrievalFile.path(),'utf8').trim().split(/\r?\n/);
    assert.equal(exported.length,6);
    assert.equal(exported.at(-1).split(',')[2],'G5');
    const topologyURL=await page.locator('#export-topology').getAttribute('href');
    const topology=await page.request.get(topologyURL.startsWith('/')?'http://127.0.0.1:8000'+topologyURL:topologyURL);
    assert.equal(topology.status(),200);
    assert.match(await topology.text(),/pairs_retained_targeted_5pct/);
    await axe('Graph Lab · exports filtrés');
    await page.locator('#compare-reset').click();
    assert.equal(await page.locator('#domain').inputValue(),'all');
    assert.equal(await page.locator('#retrieval tr').count(),6);
    await page.locator('#domain').selectOption('medical');
    await page.locator('#g5-details').click();
    await page.locator('#relations details').first().waitFor();
    assert.equal(await page.locator('select[name=domain]').inputValue(),'medical');
    const relation=page.locator('#relations details').first();
    await relation.locator('summary').click();
    assert.ok((await relation.locator('blockquote').innerText()).length > 15);
    await axe('G5 · preuve ouverte');
    const rules=page.getByText('Occurrences par règle d’extraction · Médical',{exact:true});
    await rules.click();
    await page.getByRole('region',{name:'Occurrences par règle'}).waitFor();
    await axe('G5 · règles par domaine');
    await page.screenshot({path:target+'/g5-preuve-1366.png'});
    await relation.getByRole('link',{name:'Voir le passage et ses mentions'}).click();
    await page.locator('#chunk-content h3').waitFor();
    assert.equal(await page.locator('#search').inputValue(),await page.locator('#chunk-content h3').innerText());

    await open('/graph-lab-spacy#relations');
    const query=page.getByRole('searchbox',{name:'Entité, prédicat ou identifiant'});
    await query.fill('zzzz_123_no_match');
    await page.getByRole('button',{name:'Rechercher',exact:true}).click();
    await page.getByText('Aucune relation ne correspond à ces filtres.').waitFor();
    await page.getByRole('link',{name:'Réinitialiser',exact:true}).click();
    await page.getByRole('link',{name:'Suivant',exact:true}).click();
    assert.match(page.url(),/page=2/);
    await page.getByText(/page 2 sur/).waitFor();

    await open('/playground');
    await page.locator('#pg-question option').first().waitFor({state:'attached'});
    await axe('Playground · clair');
    await page.locator('#stu-theme').selectOption('dark');
    await axe('Playground · sombre');
    await page.locator('#stu-theme').selectOption('light');

    await open('/graph-explorer');
    await page.locator('#gx-content').waitFor();
    await page.locator('.gx-graph-node.chunk').first().click();
    await page.locator('.gx-neighbors button').first().click();
    assert.match(await page.locator('#gx-inspector h3').innerText(),/Inspecteur ·/);
    assert.equal(await page.locator('#gx-inspector h3').evaluate(node=>document.activeElement===node),true);
    await page.locator('#gx-mentions').uncheck();
    await page.locator('#gx-mentions').check();
    await page.locator('#gx-canvas').focus();
    await page.keyboard.press('ArrowRight');
    assert.match(await page.locator('#gx-canvas > g').getAttribute('transform'),/translate\(-35 0\)/);
    await page.locator('#gx-reset').click();
    assert.match(await page.locator('#gx-canvas > g').getAttribute('transform'),/scale\(1\)/);
    await axe('Explorateur · clair');
    await page.locator('.gx-network-panel').evaluate(node=>node.scrollIntoView());
    await page.screenshot({path:target+'/explorateur-inspection-1366.png'});
    await page.locator('#stu-theme').selectOption('dark');
    await axe('Explorateur · sombre');
    await page.locator('#stu-theme').selectOption('light');

    await open('/network-analysis');
    await page.locator('#degree-figure svg').waitFor();
    await page.locator('#domain').selectOption('medical');
    await page.locator('#degree-figure').getByText(/Médical/).waitFor();
    await axe('Topologie');
    await open('/scientific-report');
    await page.locator('html[data-report-ready="true"]').waitFor({state:'attached'});
    await page.locator('#exp-domain').selectOption('medical');
    await page.waitForFunction(()=>document.querySelector('#exp-scope')?.innerText.includes('40 questions'));
    assert.match(await page.locator('#exp-saving-ci').innerText(),/IC 95/);
    await page.locator('#exp-domain').selectOption('');
    await page.waitForFunction(()=>document.querySelector('#exp-scope')?.innerText.includes('80 questions'));
    await axe('Rapport');
    await page.emulateMedia({media:'print'});
    assert.equal(await page.locator('.stu-topbar').isVisible(),false);
    assert.equal(await page.locator('.stu-sidebar').isVisible(),false);
    await page.emulateMedia({media:'screen'});
    await open('/docs');
    await page.getByRole('link',{name:'Schéma OpenAPI (JSON)'}).waitFor();

    await page.setViewportSize({width:768,height:1024});
    await open('/');
    assert.equal(await page.locator('#stu-sidebar').isVisible(),false);
    await page.locator('#stu-nav-toggle').focus();
    await page.keyboard.press('Enter');
    await page.locator('[data-destination="overview"]:focus').waitFor();
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#stu-sidebar').isVisible(),false);
    assert.equal(await page.locator('#stu-nav-toggle').evaluate(node=>document.activeElement===node),true);
    await axe('Accueil · tablette');

    await context.route('**/api/graph-lab/g5/summary', route => route.fulfill({
      status:503,contentType:'application/json',body:'{"detail":"Résultats manquants."}',
    }));
    await open('/graph-lab');
    await page.getByText(/G5 indisponible pour la comparaison/).waitFor();
    assert.equal(await page.locator('#retrieval tr').count(),5);
    assert.equal(await page.locator('#variant-filters').getByLabel('G5',{exact:true}).isDisabled(),true);
    await context.unroute('**/api/graph-lab/g5/summary');
    await context.route('**/api/graph-lab/g5/summary', route => route.fulfill({
      status:503,contentType:'application/json',
      body:JSON.stringify({detail:'Empreinte source G5 différente de la base G0–G4 vérifiée.'}),
    }));
    await open('/graph-lab');
    await page.getByText(/Empreinte source G5 différente/).waitFor();
    assert.equal(await page.locator('#retrieval tr').count(),5);
    const downgraded=await page.locator('#export-retrieval').getAttribute('href');
    assert.doesNotMatch(downgraded,/variant=G5/);
    await axe('Graph Lab · provenance incompatible');
    await page.getByRole('navigation',{name:'Comparaison des graphes',exact:true}).getByRole('link',{name:'Vérification des relations',exact:true}).click();
    await page.locator('#audit-list .claim').first().waitFor();
    await page.locator('#audit-domain').selectOption('medical');
    await page.waitForFunction(()=>new URLSearchParams(location.search).get('audit_domaine')==='medical');
    await page.reload();
    await page.locator('#audit-list .claim').first().waitFor();
    assert.equal(await page.locator('#audit-domain').inputValue(),'medical');
    await page.locator('#audit-reset').click();
    await page.waitForFunction(()=>!new URLSearchParams(location.search).has('audit_domaine'));
    await axe('Graph Lab · audit filtré');
    assert.deepEqual(errors,[]);
    assert.deepEqual(outside,[]);
    assert.deepEqual(audits.filter(audit=>audit.violations.length).map(audit=>audit.name),[]);
  } finally {
    fs.writeFileSync(target+'/accessibilite.json', JSON.stringify(audits,null,2)+'\n');
    console.log('Axe', JSON.stringify(audits.map(audit=>[audit.name,audit.violations.map(issue=>issue.id+': '+issue.nodes.length)])));
    await context.close();
  }
}


async function validateLive(browser) {
  const context=await browser.newContext({viewport:{width:1366,height:768},colorScheme:'light'});
  const outside=[];
  await context.route('**/*',route=>{
    const url=route.request().url();
    if(url.startsWith('http://127.0.0.1:8003/')) return route.continue();
    outside.push(url);
    return route.abort();
  });
  const page=await context.newPage();
  const errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  try {
    assert.equal((await page.goto('http://127.0.0.1:8003/')).status(),200);
    await page.getByRole('heading',{name:'RAG en direct',exact:true}).waitFor();
    await page.locator('#stu-theme').selectOption('dark');
    assert.equal(await page.locator('html').getAttribute('data-theme'),'dark');
    await page.locator('#stu-theme').selectOption('light');
    const ready=await (await page.request.get('http://127.0.0.1:8003/api/live/ready')).json();
    assert.ok(Object.values(ready).every(value=>value===true),JSON.stringify(ready));
    await page.locator('#question').fill('What connects the people mentioned in the narrative?');
    await page.locator('#domain').selectOption('novel');
    assert.deepEqual(errors,[]);
    assert.deepEqual(outside,[]);
    const directory=process.env.STUDIO_QA_DIR || '.cache/studio-ux-browser/live';
    fs.mkdirSync(directory,{recursive:true});
    await page.locator('#question').fill('');
    await page.screenshot({path:directory+'/rag-direct-1366.png'});
    console.log('Mode direct : formulaire local, ressources prêtes, aucune requête externe.');
  } finally {
    await context.close();
  }
}


async function memorySampler(browser) {
  assert.equal(process.platform,'win32','--memory relève les compteurs Windows.');
  const endpoints=execFileSync('netstat.exe',['-ano','-p','tcp'],{encoding:'utf8',windowsHide:true});
  const serverId=Number(endpoints.match(/^\s*TCP\s+127\.0\.0\.1:8000\s+0\.0\.0\.0:0\s+\S+\s+(\d+)/m)?.[1]);
  assert.ok(Number.isSafeInteger(serverId),'PID du serveur du lanceur introuvable.');
  const session=await browser.newBrowserCDPSession();
  return async () => {
    const {processInfo}=await session.send('SystemInfo.getProcessInfo');
    const pids=[...new Set([...processInfo.map(entry=>entry.id),serverId])].filter(Number.isSafeInteger);
    const expression=`@(Get-Process -Id ${pids.join(',')} -ErrorAction SilentlyContinue | Select-Object Id, PrivateMemorySize64, WorkingSet64) | ConvertTo-Json -Compress`;
    const data=JSON.parse(execFileSync('powershell.exe',['-NoProfile','-NonInteractive','-Command',expression],{
      encoding:'utf8',windowsHide:true,
    }));
    const processes=Array.isArray(data) ? data : [data];
    const server=processes.find(entry=>entry.Id===serverId);
    assert.ok(server);
    const chrome=processes.filter(entry=>entry.Id!==serverId);
    const mebibytes=value=>+(value/1048576).toFixed(1);
    return {
      serverWorkingSetMiB:mebibytes(server.WorkingSet64),
      serverPrivateMiB:mebibytes(server.PrivateMemorySize64),
      chromiumPrivateMiB:mebibytes(chrome.reduce((sum,entry)=>sum+entry.PrivateMemorySize64,0)),
      chromiumProcesses:chrome.length,
    };
  };
}
