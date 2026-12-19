'use strict';

const {chromium} = require('playwright');
const {performance} = require('node:perf_hooks');
const {execFileSync} = require('node:child_process');
const fs = require('node:fs');
const assert = require('node:assert/strict');

const origin = 'http://127.0.0.1:8000';
const pages = [
  ['accueil', '/', '.stu-metrics'],
  ['playground', '/playground', '#pg-question option'],
  ['graph-lab', '/graph-lab', '#retrieval tr'],
  ['g5', '/graph-lab-spacy', '#relations details'],
  ['explorateur', '/graph-explorer', '#gx-content:not([hidden])'],
  ['topologie', '/network-analysis', '#degree-figure svg'],
  ['rapport', '/scientific-report', 'html[data-report-ready=true]'],
];

async function measure(page, name, route, ready) {
  const timings = [];
  const collect = request => {
    const timing = request.timing();
    const url = new URL(request.url());
    timings.push({path:url.pathname, ttfbMs:Math.round(timing.responseStart),
      endMs:Math.round(timing.responseEnd)});
  };
  page.on('requestfinished', collect);
  const started = performance.now();
  assert.equal((await page.goto(origin + route, {waitUntil:'domcontentloaded'})).status(),200);
  await page.locator(ready).first().waitFor({state:'attached'});
  if (name === 'graph-lab') {
    await page.waitForFunction(()=>document.querySelector('#retrieval')?.innerText.includes('G5'));
  }
  const usableMs = Math.round(performance.now() - started);
  const resources = await page.evaluate(()=>performance.getEntriesByType('resource')
    .map(item=>({path:new URL(item.name).pathname, bytes:item.encodedBodySize})));
  page.off('requestfinished', collect);
  return {name, usableMs, timings, resources};
}

async function memory(browser, page) {
  if (process.platform !== 'win32') return null;
  const session = await browser.newBrowserCDPSession();
  const {processInfo} = await session.send('SystemInfo.getProcessInfo');
  const endpoints = execFileSync('netstat.exe',['-ano','-p','tcp'],{encoding:'utf8',windowsHide:true});
  const server = Number(endpoints.match(/^\s*TCP\s+127\.0\.0\.1:8000\s+0\.0\.0\.0:0\s+\S+\s+(\d+)/m)?.[1]);
  assert.ok(Number.isSafeInteger(server));
  const ids = [server, ...processInfo.map(process=>process.id)].filter(Number.isSafeInteger);
  const command = `@(Get-Process -Id ${ids.join(',')} -ErrorAction SilentlyContinue | Select-Object Id, PrivateMemorySize64, WorkingSet64) | ConvertTo-Json -Compress`;
  const processes = JSON.parse(execFileSync('powershell.exe',['-NoProfile','-NonInteractive','-Command',command],{
    encoding:'utf8',windowsHide:true,
  }));
  const {usedSize} = await (await page.context().newCDPSession(page)).send('Runtime.getHeapUsage');
  return {
    serverResidentMiB:processes.find(process=>process.Id===server).WorkingSet64/1048576,
    chromiumPrivateMiB:processes.filter(process=>process.Id!==server).reduce((sum,p)=>sum+p.PrivateMemorySize64,0)/1048576,
    pageHeapMiB:usedSize/1048576,
  };
}

(async()=>{
  const [stage,round] = process.argv.slice(2);
  assert.ok(['before','after'].includes(stage) && /^[1-3]$/.test(round));
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH,headless:true});
  const context = await browser.newContext({viewport:{width:1366,height:768},colorScheme:'light',reducedMotion:'reduce'});
  await context.route('**/*',route=>route.request().url().startsWith(origin+'/')?route.continue():route.abort());
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror',error=>errors.push(error.message));
  try {
    const results = [];
    for (const [name,route,ready] of pages) {
      const runs = [];
      for (let repeat=0;repeat<5;repeat++) runs.push(await measure(page,name,route,ready));
      results.push({name,runs,memory:await memory(browser,page)});
    }
    assert.deepEqual(errors,[]);
    fs.writeFileSync(`.cache/agr-ux-r1/evidence/perf-${stage}-${round}.json`,JSON.stringify({chromium:browser.version(),results},null,2)+'\n');
    console.log(stage,round,results.map(screen=>[screen.name,...screen.runs.map(run=>run.usableMs)]));
  } finally {
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1});
