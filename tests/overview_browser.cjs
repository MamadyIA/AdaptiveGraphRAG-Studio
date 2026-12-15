'use strict';

// A real local Chromium session, with no npm or Internet dependencies.
const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const fs = require('node:fs/promises');
const path = require('node:path');

const root = path.resolve(__dirname, '..');
const evidence = path.join(root, 'docs', 'qualification', 'AGR-STUDIO-OVERVIEW-001-R1');
const url = process.env.STUDIO_OVERVIEW_URL || 'http://127.0.0.1:8000/overview';
const chrome = process.env.STUDIO_CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const sleep = (ms) => new Promise(resolve => setTimeout(resolve, ms));

async function until(action, label, max = 10000) {
  const end = Date.now() + max;
  while (Date.now() < end) {
    const value = await action();
    if (value) return value;
    await sleep(100);
  }
  throw new Error(`Timeout · ${label}`);
}

async function run() {
  const runtime = path.join(root, '.runtime');
  await fs.mkdir(runtime, {recursive: true});
  const profile = await fs.mkdtemp(path.join(runtime, 'overview-chrome-'));
  const browser = spawn(chrome, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`,
    '--no-first-run', '--no-default-browser-check', '--disable-background-networking', 'about:blank'],
  {windowsHide: true, stdio: 'ignore'});
  let socket;
  try {
    const port = await until(async () => {
      try { return (await fs.readFile(path.join(profile, 'DevToolsActivePort'), 'utf8')).split(/\r?\n/)[0]; }
      catch (error) { if (!['ENOENT', 'EBUSY'].includes(error.code)) throw error; }
    }, 'local Chromium');
    const [page] = await fetch(`http://127.0.0.1:${port}/json/list`).then(r => r.json());
    socket = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((resolve, reject) => {
      socket.addEventListener('open', resolve, {once: true});
      socket.addEventListener('error', reject, {once: true});
    });
    let sequence = 0;
    const pending = new Map();
    const exceptions = [];
    const api = [];
    socket.addEventListener('message', event => {
      const message = JSON.parse(event.data);
      if (message.id) {
        const callback = pending.get(message.id);
        pending.delete(message.id);
        if (message.error) callback.reject(new Error(message.error.message));
        else callback.resolve(message.result);
      }
      if (message.method === 'Runtime.exceptionThrown') exceptions.push(message.params.exceptionDetails.text);
      if (message.method === 'Network.responseReceived' && message.params.response.url.includes('/api/')) {
        api.push({url: new URL(message.params.response.url).pathname, status: message.params.response.status});
      }
    });
    const send = (method, params = {}) => new Promise((resolve, reject) => {
      const id = ++sequence;
      pending.set(id, {resolve, reject});
      socket.send(JSON.stringify({id, method, params}));
    });
    async function evaluate(expression, userGesture = false) {
      const result = await send('Runtime.evaluate', {expression, awaitPromise: true, returnByValue: true, userGesture});
      if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
      return result.result.value;
    }
    const click = (selector) => evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`, true);
    async function trustedClick(selector) {
      const point = await evaluate(`(() => {
        const el = document.querySelector(${JSON.stringify(selector)});
        el.scrollIntoView({block:'nearest'});
        const {x,y,width,height} = el.getBoundingClientRect();
        return {x:x+width/2,y:y+height/2};
      })()`);
      for (const type of ['mousePressed', 'mouseReleased']) {
        await send('Input.dispatchMouseEvent', {type, ...point, button:'left', clickCount:1});
      }
    }
    const set = (id, value) => evaluate(`(() => {
      const el = document.getElementById(${JSON.stringify(id)});
      el.value = ${JSON.stringify(value)};
      el.dispatchEvent(new Event('change', {bubbles:true}));
    })()`);
    async function visit(hash) {
      await evaluate(`location.hash = ${JSON.stringify(hash)}`);
      await until(() => evaluate(`document.querySelector('.ov-section:not([hidden])')?.id === ${JSON.stringify(hash)}`), hash);
      await evaluate("new Promise(resolve => requestAnimationFrame(() => { window.scrollTo({top:0,behavior:'instant'}); resolve(true); }))");
    }
    const capture = async (file) => {
      const shot = await send('Page.captureScreenshot', {format: 'png', captureBeyondViewport: false});
      await fs.writeFile(path.join(evidence, 'captures', file), Buffer.from(shot.data, 'base64'));
    };

    await send('Runtime.enable');
    await send('Network.enable');
    await send('Page.enable');
    await send('Page.bringToFront');
    await send('Emulation.setEmulatedMedia', {features: [{name:'prefers-color-scheme', value:'light'}]});
    await send('Page.navigate', {url});
    await until(() => evaluate("document.querySelector('#ov-observations')?.textContent === '368' && document.querySelector('#d3-status')?.textContent.includes('Archive qualifiée') && document.querySelector('#ov-network-status')?.textContent.includes('degré')"), 'qualified overview');

    const entries = [['overview', 'vue'], ['article', 'article'], ['architecture', 'architecture'],
      ['networks', 'reseaux'], ['results', 'resultats'], ['demonstration', 'demonstration'], ['conclusion', 'perspectives']];
    const labels = ['Vue d’ensemble', 'Article de référence', 'Notre architecture D3', 'Réseaux complexes',
      'Résultats expérimentaux', 'Démonstration interactive', 'Conclusion'];
    assert.deepEqual(await evaluate("[...document.querySelectorAll('.stu-nav-primary .stu-nav-label')].map(label => label.textContent)"), labels);
    assert.equal(await evaluate("document.querySelector('.stu-advanced').open"), false);
    const layouts = [];
    await fs.mkdir(path.join(evidence, 'captures'), {recursive: true});
    for (const [width, height] of [[1366, 768], [1920, 1080]]) {
      await send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile: false});
      await visit('vue');
      await capture(`apres-${width}x${height}.png`);
      for (const [key, section] of entries) {
        if (key !== 'overview') await click(`[data-destination="${key}"]`);
        await until(() => evaluate(`document.querySelector('.ov-section:not([hidden])')?.id === ${JSON.stringify(section)} &&
          document.querySelector('.stu-nav-primary [aria-current]')?.dataset.destination === ${JSON.stringify(key)}`), section);
        const layout = await evaluate(`(() => {
          const s = document.querySelector('.ov-section:not([hidden])');
          return {section:s.id,width:innerWidth,height:innerHeight,documentWidth:document.documentElement.scrollWidth,
            clientWidth:document.documentElement.clientWidth,
            headingWidth: s.querySelector('h1,h2').getBoundingClientRect().width};
        })()`);
        assert.equal(layout.width, width);
        assert.equal(layout.height, height);
        assert(layout.documentWidth <= layout.clientWidth, section);
        assert(layout.headingWidth > 0 && layout.headingWidth <= width, section);
        layouts.push(layout);
      }
    }

    await visit('vue');
    await click('.stu-advanced summary');
    assert.equal(await evaluate("document.querySelector('.stu-advanced').open"), true);
    assert.equal(await evaluate("document.querySelector('.stu-advanced [data-destination=playground]').textContent.includes('Tester une question')"), true);
    await capture('apres-outils-avances-1920x1080.png');
    await click('.stu-advanced summary');

    await evaluate("location.hash = 'methodologie'");
    await until(() => evaluate("!document.querySelector('#architecture').hidden && document.querySelector('#methodologie').closest('.ov-section').id === 'architecture' && document.querySelector('.stu-nav-primary [aria-current]').dataset.destination === 'architecture'"), 'historical methodology anchor');

    await visit('vue');
    await trustedClick('#stu-present');
    await until(() => evaluate("document.documentElement.hasAttribute('data-presentation')"), 'presentation mode');
    const fullscreen = await until(() => evaluate("Boolean(document.fullscreenElement)"), 'browser full screen');
    await click('#ov-next');
    await until(() => evaluate("location.hash === '#article' && document.querySelector('#ov-progress').value === 2"), 'next section');
    await evaluate("document.body.focus(); document.body.dispatchEvent(new KeyboardEvent('keydown', {key:'ArrowRight',bubbles:true}))");
    await until(() => evaluate("location.hash === '#architecture' && document.querySelector('#ov-progress').value === 3 && document.querySelector('#ov-progress').max === 7"), 'keyboard presentation navigation');
    await click('#stu-present');
    await until(() => evaluate("!document.fullscreenElement && !document.documentElement.hasAttribute('data-presentation')"), 'exit presentation');

    await visit('reseaux');
    await set('ov-graph', 'G0');
    await until(() => evaluate("document.querySelector('#ov-network-status').textContent.includes('CNB') && [...document.querySelectorAll('#ov-neighbors li')].every(li => /mention/.test(li.textContent))"), 'G0 neighbors');
    await set('ov-graph', 'G5');
    await until(() => evaluate("document.querySelector('#ov-network-status').textContent.includes('CNB') && document.querySelector('#ov-topology').textContent.includes('260')"), 'G5 neighbors');
    const beforeZoom = await evaluate("document.querySelector('#ov-neighborhood').toDataURL()");
    await click('#ov-zoom-in');
    assert(await evaluate("document.querySelector('#ov-neighborhood').toDataURL()") !== beforeZoom, 'The zoom must redraw the graph.');
    await evaluate("document.querySelector('#ov-ppr').open = true");
    await click('#ov-ppr-step');
    await until(() => evaluate("document.querySelector('#ov-ppr-state').textContent.includes('Étape 1')"), 'illustrative PPR');

    await visit('resultats');
    await set('ov-domain', 'medical');
    await set('ov-category', 'fact_retrieval');
    await set('ov-result-view', 'all');
    await set('ov-result-chart', 'tradeoff');
    assert.equal(await evaluate("document.querySelector('#ov-results-body').rows.length"), 8);
    assert.equal(await evaluate("document.querySelector('#ov-result-case').options.length"), 6);
    await click('#ov-open-case');
    await until(() => evaluate("location.hash === '#demonstration' && !document.querySelector('#d3-result').hidden"), 'filtered case replay');
    const demos = [
      ['c74dc2cb1d320ca1','Vector RAG',0], ['57493cae08c89c00','Reranking',0],
      ['6ec3c54e37e5f2a7','GraphRAG',1], ['4f7c7661137e208f','GraphRAG',0],
    ];
    for (const [alias, route, admitted] of demos) {
      await set('d3-archive-case', alias);
      await until(() => evaluate(`document.querySelector('#d3-status').textContent.includes('${alias}') &&
        document.querySelector('#d3-decision').textContent.includes('${route}') &&
        document.querySelectorAll('#d3-admissions .d3-accepted').length === ${admitted} &&
        !document.querySelector('#d3-comparison').hidden`), alias);
    }
    await set('d3-archive-case', '6ec3c54e37e5f2a7');
    await until(() => evaluate("document.querySelector('#d3-paths details[open]')?.textContent.includes('CNB')"), 'CNB provenance');
    await click('#d3-mode-live');
    assert.equal(await evaluate("document.querySelector('#d3-generate').checked"), false);
    assert.equal(await evaluate("document.querySelector('#d3-form').hidden"), false);
    assert.equal(await evaluate("document.querySelector('#d3-archive').hidden"), true);
    assert(!api.some(r => r.url === '/api/d3/run'), 'Archived navigation started a live request');
    if (process.argv.includes('--live')) {
      await evaluate(`(() => {
        document.querySelector('#d3-case').value = '';
        document.querySelector('#d3-case').dispatchEvent(new Event('change'));
        document.querySelector('#d3-domain').value = 'medical';
        document.querySelector('#d3-question').value = 'How is core needle biopsy used to assess oral lesions?';
      })()`);
      await click('#d3-run');
      await until(() => evaluate("document.querySelector('#d3-status').textContent.includes('Exécution terminée')"), 'local D3 execution without generation', 290000);
      assert.equal(await evaluate("document.querySelector('#d3-answer').hidden"), true);
    }
    assert.deepEqual(exceptions, []);
    assert.deepEqual(api.filter(r => r.status >= 400), []);
    await fs.writeFile(path.join(evidence, 'BROWSER_CHECKS.json'), JSON.stringify({
      browser: (await send('Browser.getVersion')).product, layouts, sections: entries.map(([, section]) => section),
      labels, demos, fullscreen,
      noWorkerForArchive: true, liveSmoke: process.argv.includes('--live'), javascriptExceptions: exceptions,
      apiRequests: api,
    }, null, 2) + '\n');
    console.log(`Chromium · ${layouts.length} contrôles de mise en page, ${demos.length} rejeux, plein écran et parcours vérifiés.`);
    await send('Browser.close');
  } finally {
    if (socket) socket.close();
    if (browser.exitCode === null) browser.kill();
  }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
