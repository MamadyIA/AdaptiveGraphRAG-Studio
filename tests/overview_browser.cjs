'use strict';

// A real local Chromium session, with no npm or Internet dependencies.
const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const fs = require('node:fs/promises');
const path = require('node:path');

const root = path.resolve(__dirname, '..');
const evidence = process.env.STUDIO_OVERVIEW_EVIDENCE || path.join(root, '.runtime', 'overview-pedagogy');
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
    await until(() => evaluate("document.querySelector('#ov-observations')?.textContent === '368' && document.querySelector('#d3-status')?.textContent.includes('Archive qualifiée')"), 'qualified overview');

    const entries = [['overview', 'vue'], ['article', 'article'], ['architecture', 'architecture'],
      ['networks', 'reseaux'], ['results', 'resultats'], ['demonstration', 'demonstration'], ['conclusion', 'perspectives']];
    const labels = ['Accueil', 'Article', 'Architectures', 'Réseaux', 'Résultats', 'Démonstration', 'Conclusion'];
    assert.deepEqual(await evaluate("[...document.querySelectorAll('.stu-nav-primary .stu-nav-label')].map(label => label.textContent)"), labels);
    assert.equal(await evaluate("document.querySelector('.stu-advanced').open"), false);
    const layouts = [];
    await fs.mkdir(path.join(evidence, 'captures'), {recursive: true});
    for (const [width, height] of [[390, 844], [768, 1024], [1366, 768], [1920, 1080]]) {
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
        if (section === 'article' && width === 390) await capture('article-mobile.png');
      }
      await visit('architecture');
      await capture(`architectures-${width}x${height}.png`);
    }

    await visit('article');
    await until(() => evaluate("document.querySelector('#ov-article-edges').textContent.includes('%')"), 'archive topology for the article');
    assert.deepEqual(await evaluate("[...document.querySelectorAll('#article .ov-paper-block > h3')].map(item => item.textContent)"), [
      'Ce que montre l’article', 'Les recommandations des auteurs', 'Ce que teste notre projet', 'Ce que montrent nos résultats',
    ]);
    const articleResults = await evaluate(String.raw`['questions', 'routes', 'changed', 'edges', 'protected', 'tokens', 'overlap'].map(key =>
      document.getElementById('ov-article-' + key).textContent.replace(/\s/g, ''))`);
    assert.deepEqual(articleResults, ['46', '46/46', '16', '+7,81%', '20/20', '-14,27%', '-0,49pt']);
    assert(await evaluate("document.querySelector('#article a[href$=\"#page=19\"]')?.textContent.includes('Annexe B')"));
    await capture('article-conclusions-et-recommandations.png');
    await evaluate("document.querySelector('#ov-paper-project').scrollIntoView({block:'start'})");
    await capture('article-projet-et-resultats.png');
    for (const [axis, target] of [['retrieval', 'architecture'], ['graph', 'reseaux'], ['context', 'demonstration']]) {
      await visit('article');
      await click(`.ov-paper-map .ov-paper-${axis}`);
      await until(() => evaluate(`!document.getElementById('${target}').hidden && location.hash === '#${target}'`), target);
    }

    await visit('perspectives');
    assert.deepEqual(await evaluate("[...document.querySelectorAll('#perspectives > section > h3')].map(heading => heading.textContent)"), [
      'Bilan des contributions', 'Principaux enseignements scientifiques', 'Réponse à la problématique',
      'Limites et perspectives', 'Vision future',
    ]);
    assert.deepEqual(await evaluate(`({
      contributions: document.querySelectorAll('.ov-end-contributions dt').length,
      indicators: document.querySelectorAll('.ov-end-findings article').length,
      limits: document.querySelectorAll('.ov-end-table tbody tr').length,
      roadmap: [...document.querySelectorAll('.ov-end-roadmap h4')].map(heading => heading.textContent),
    })`), {contributions: 5, indicators: 5, limits: 6,
      roadmap: ['D3 réalisé et évalué', 'Système RAG adaptatif à évaluer']});
    const conclusionStats = await evaluate(String.raw`Object.fromEntries([...document.querySelectorAll('#perspectives [data-d3-stat]')]
      .map(node => [node.dataset.d3Stat, node.textContent.replace(/\s/g, '')]))`);
    assert.deepEqual(conclusionStats, {tokens: '-14,27%', overlap: '-0,49pt', edges: '+7,81%', 'overlap-d2': '+0,036pt',
      'changed-total': '16/46', routes: '46/46'});
    await capture('conclusion-contributions-et-enseignements.png');
    await evaluate("document.querySelector('#ov-end-limits').scrollIntoView({block:'start'})");
    await capture('conclusion-limites-et-vision.png');
    for (const [selector, target] of [['.ov-end-links a[href="#resultats"]', 'resultats'],
      ['.ov-end-links a[href="#reseaux"]', 'reseaux'], ['.ov-end-roadmap a', 'architecture']]) {
      await visit('perspectives');
      await click(selector);
      await until(() => evaluate(`!document.getElementById('${target}').hidden && location.hash === '#${target}'`), target);
    }

    await visit('vue');
    await click('.stu-advanced summary');
    assert.equal(await evaluate("document.querySelector('.stu-advanced').open"), true);
    assert.equal(await evaluate("document.querySelector('.stu-advanced [data-destination=playground]').textContent.includes('Tester une question')"), true);
    await capture('apres-outils-avances-1920x1080.png');
    await click('.stu-advanced summary');

    await visit('architecture');
    for (const key of ['vector', 'rerank', 'graph', 'c', 'd1', 'd2', 'v2', 'budget', 'router', 'd3']) {
      await evaluate(`(() => {
        const choice = document.querySelector('[data-architecture-gallery] select');
        choice.value = '${key}';
        choice.dispatchEvent(new Event('change'));
      })()`);
      const visible = await evaluate("[...document.querySelectorAll('[data-architecture]:not([hidden])')].map(panel => panel.dataset.architecture)");
      assert.deepEqual(visible, [key]);
      assert(await evaluate("document.querySelectorAll('[data-architecture]:not([hidden]) [data-step]').length") >= 4);
    }
    await evaluate("document.querySelector('[data-architecture=d3] [data-step=targets]').focus()");
    assert.equal(await evaluate("document.activeElement.dataset.step"), 'targets');
    await send('Input.dispatchKeyEvent', {type:'keyDown', key:' ', code:'Space', text:' ', windowsVirtualKeyCode:32});
    await send('Input.dispatchKeyEvent', {type:'keyUp', key:' ', code:'Space', windowsVirtualKeyCode:32});
    await until(() => evaluate("document.querySelector('[data-architecture=d3] [data-flow-caption]').textContent.includes('cibles fiables')"), 'keyboard architecture detail');

    await evaluate("location.hash = 'methodologie'");
    await until(() => evaluate("!document.querySelector('#architecture').hidden && document.querySelector('#methodologie').closest('.ov-section').id === 'architecture' && document.querySelector('.stu-nav-primary [aria-current]').dataset.destination === 'architecture'"), 'historical methodology anchor');

    await visit('vue');
    await trustedClick('#stu-present');
    await until(() => evaluate("document.documentElement.hasAttribute('data-presentation')"), 'presentation mode');
    const fullscreen = await until(() => evaluate("Boolean(document.fullscreenElement)"), 'browser full screen');
    await click('#ov-next');
    await until(() => evaluate("location.hash === '#article' && document.querySelector('#ov-progress').value === 2"), 'next section');
    await set('stu-theme', 'dark');
    await evaluate("document.querySelector('#ov-paper-project').scrollIntoView({block:'start'})");
    await capture('article-presentation.png');
    await trustedClick('.ov-paper-map .ov-paper-context');
    await until(() => evaluate("location.hash === '#demonstration' && document.querySelector('#ov-progress').value === 6"), 'article axis in presentation');
    await set('stu-theme', 'light');
    await visit('article');
    await evaluate("document.body.focus(); document.body.dispatchEvent(new KeyboardEvent('keydown', {key:'ArrowRight',bubbles:true}))");
    await until(() => evaluate("location.hash === '#architecture' && document.querySelector('#ov-progress').value === 3 && document.querySelector('#ov-progress').max === 7"), 'keyboard presentation navigation');
    await visit('perspectives');
    assert(await evaluate("document.querySelector('#ov-next').disabled && document.querySelector('#ov-progress').value === 7"));
    await set('stu-theme', 'dark');
    await capture('conclusion-presentation.png');
    await click('#ov-prev');
    await until(() => evaluate("location.hash === '#demonstration' && document.querySelector('#ov-progress').value === 6"), 'previous section from conclusion');
    await set('stu-theme', 'light');
    await click('#stu-present');
    await until(() => evaluate("!document.fullscreenElement && !document.documentElement.hasAttribute('data-presentation')"), 'exit presentation');

    await visit('reseaux');
    const graphChecks = [];
    const waitForGraph = (variant, domain) => until(() => evaluate(`(() => {
      const canvas = document.querySelector('#ov-neighborhood');
      return canvas.dataset.variant === '${variant}' && canvas.dataset.domain === '${domain}' &&
        canvas.closest('section').getAttribute('aria-busy') !== 'true';
    })()`), `${variant}/${domain}`, 20000);
    await waitForGraph('G5', 'all');
    assert.equal(await evaluate("document.querySelector('#ov-network-filters').open"), false);
    assert(!api.some(row => row.url === '/api/overview/subgraph/search'));
    for (const domain of ['novel', 'medical']) {
      await set('ov-network-domain', domain);
      await waitForGraph('G5', domain);
      const center = await evaluate("document.querySelector('#ov-neighborhood').dataset.center");
      for (const variant of ['G0', 'G1', 'G2', 'G3', 'G4', 'G5']) {
        await click(`[data-variant="${variant}"]`);
        await waitForGraph(variant, domain);
        assert.equal(await evaluate("document.querySelector('[data-variant][aria-pressed=true]').dataset.variant"), variant);
        assert.equal(await evaluate("document.querySelector('#ov-neighborhood').dataset.center"), center);
        assert(await evaluate(`document.querySelector('#ov-variant-note').textContent.startsWith('${variant}')`));
        assert.equal(await evaluate("document.querySelector('#ov-subgraph-stats dd').textContent"), '50 / 50');
        assert(await evaluate("Boolean(document.querySelector('#ov-topology dd')?.textContent.match(/\\d/))"));
        graphChecks.push({variant, domain, center, nodes: 50});
        if (domain === 'novel' && variant === 'G4') {
          await evaluate("document.querySelector('#ov-neighborhood-title').scrollIntoView({block:'start'})");
          await capture('g4-novel.png');
        }
      }
    }
    await click('[data-variant=G0]');
    await waitForGraph('G0', 'medical');
    assert(await evaluate("document.querySelector('#ov-network-diff').textContent.includes('G5 → G0')"));
    await evaluate("document.querySelector('#ov-neighborhood-title').scrollIntoView({block:'start'})");
    await capture('g0-medical.png');
    await click('[data-variant=G5]');
    await waitForGraph('G5', 'medical');
    assert(await evaluate("document.querySelector('#ov-network-diff').textContent.includes('G0 → G5')"));
    await capture('g5-medical-comparaison.png');
    const beforeZoom = await evaluate("document.querySelector('#ov-neighborhood').toDataURL()");
    await click('#ov-zoom-in');
    await until(async () => (await evaluate("document.querySelector('#ov-neighborhood').toDataURL()")) !== beforeZoom, 'graph zoom');
    await click('#ov-zoom-reset');
    await until(async () => (await evaluate("document.querySelector('#ov-neighborhood').toDataURL()")) === beforeZoom, 'graph recenter');
    const point = await evaluate(`(() => {
      const canvas = document.querySelector('#ov-neighborhood');
      canvas.scrollIntoView({block:'center'});
      const {x,y,width,height} = canvas.getBoundingClientRect();
      return {x:x+width/2,y:y+height/2};
    })()`);
    const beforePan = await evaluate("document.querySelector('#ov-neighborhood').toDataURL()");
    await send('Input.dispatchMouseEvent', {type:'mousePressed', ...point, button:'left', buttons:1, clickCount:1});
    await send('Input.dispatchMouseEvent', {type:'mouseMoved', x:point.x+65, y:point.y+32, buttons:1});
    await send('Input.dispatchMouseEvent', {type:'mouseReleased', x:point.x+65, y:point.y+32, button:'left', clickCount:1});
    await until(async () => (await evaluate("document.querySelector('#ov-neighborhood').toDataURL()")) !== beforePan, 'graph pointer pan');
    await click('#ov-zoom-reset');
    await trustedClick('#stu-present');
    await until(() => evaluate("document.documentElement.hasAttribute('data-presentation')"), 'network presentation');
    await evaluate("document.querySelector('#ov-neighborhood-title').scrollIntoView({block:'start'})");
    await capture('g5-mode-presentation.png');
    await click('#stu-present');
    await until(() => evaluate("!document.fullscreenElement && !document.documentElement.hasAttribute('data-presentation')"), 'leave network presentation');
    await trustedClick('#ov-neighborhood');
    await until(() => evaluate("document.querySelector('#ov-network-detail').textContent.includes('Degré réseau')"), 'canvas node provenance');
    await set('ov-network-edge', '0');
    await until(() => evaluate("document.querySelector('#ov-network-detail').textContent.includes('degré réseau')"), 'edge provenance');
    await evaluate("document.querySelector('#ov-entity-query').value = 'medical:Medical:375'");
    await click('#ov-entity-form button');
    await until(() => evaluate("document.querySelector('#ov-network-status').textContent.includes('Passage 375')"), 'search for a passage');
    await click('#ov-network-filters summary');
    await set('ov-network-source', 'Medical');
    await set('ov-network-depth', '1');
    await set('ov-network-limit', '25');
    await set('ov-network-kind', 'entity');
    await set('ov-network-relation', 'mention');
    await until(() => evaluate("document.querySelector('#ov-subgraph-stats dd').textContent.endsWith('/ 25') && document.querySelector('#ov-subgraph-stats dd:nth-of-type(1)')"), 'graph filters');

    await visit('architecture');
    await click('#ov-ppr > summary');
    await click('#ov-ppr-step');
    await until(() => evaluate("document.querySelector('#ov-ppr-state').textContent.includes('Étape 1')"), 'illustrative PPR');
    assert.deepEqual(await evaluate("[...document.querySelectorAll('#ov-ppr-mass meter')].map(meter => Math.round(meter.value * 100))"), [15, 85, 0, 0]);
    await evaluate("document.querySelector('#ov-ppr').scrollIntoView({block:'start'})");
    await capture('pagerank.png');
    await evaluate("const seed = document.querySelector('#ov-seed'); seed.value = '3'; seed.dispatchEvent(new Event('input'))");
    await click('#ov-ppr-step');
    assert.deepEqual(await evaluate("[...document.querySelectorAll('#ov-ppr-mass meter')].map(meter => Math.round(meter.value * 100))"), [0, 0, 85, 15]);

    await visit('resultats');
    const resultsReady = () => until(() => evaluate("!document.querySelector('#ov-result-panel').hasAttribute('aria-busy') && document.querySelector('#ov-metric-definition dl')"), 'result panel');
    const resultTab = async name => { await click(`#ov-tab-${name}`); await resultsReady(); };
    assert.deepEqual(await evaluate("[...document.querySelectorAll('[data-result-tab]')].map(item => item.textContent)"),
      ['Récupération', 'Génération', 'Efficacité', 'Classification', 'Analyse statistique']);
    await set('ov-domain', 'novel');
    await set('ov-category', 'contextual_summarize');
    await resultTab('classification');
    assert.equal(await evaluate("document.querySelector('#ov-campaign').value"), 'd3');
    assert(await evaluate("document.querySelector('#ov-campaign-filters').hidden"));
    const validation = await evaluate(`fetch('/api/overview/method').then(response => response.json()).then(({classification}) => {
      const percent = new Intl.NumberFormat('fr-FR', {style:'percent', minimumFractionDigits:4, maximumFractionDigits:4});
      const time = new Intl.NumberFormat('fr-FR', {maximumFractionDigits:6});
      const displayed = [...document.querySelectorAll('#ov-results-body tr')].map(row => [...row.cells].slice(1).map(cell => cell.textContent));
      const data = ['tfidf_logreg', 'majority'].map(model => classification.find(row => row.model === model));
      const expected = data.map(row => [percent.format(row.accuracy), percent.format(row.macro_f1), String(row.n), time.format(row.inference_ms_per_question) + ' ms']);
      return {displayed, expected, inference: data.map(row => row.inference_ms_per_question)};
    })`);
    assert.deepEqual(validation.displayed, validation.expected);
    await set('ov-result-chart', 'inference');
    assert.deepEqual(await evaluate("[...document.querySelectorAll('#ov-results-plot meter')].map(meter => meter.value)"), validation.inference);
    await resultTab('retrieval');
    assert.equal(await evaluate("document.querySelector('#ov-domain').value"), 'novel');
    assert.equal(await evaluate("document.querySelector('#ov-category').value"), 'contextual_summarize');
    await set('ov-campaign', 'd2');
    await resultTab('classification');
    assert.deepEqual(await evaluate("[...document.querySelectorAll('#ov-results-body tr')].map(row => [...row.cells].slice(1).map(cell => cell.textContent))"), validation.expected);
    assert.equal(await evaluate("document.querySelector('#ov-result-chart').value"), 'inference');
    await capture('resultats-classification.png');
    await resultTab('statistics');
    await set('ov-domain', 'all');
    await set('ov-category', 'all');
    await resultsReady();
    await set('ov-result-chart', 'total');
    assert(await evaluate("document.querySelector('#ov-results-body').textContent.includes('492,213') && Boolean(document.querySelector('#ov-results-plot canvas'))"));
    await click('#ov-results-plot button');
    assert(await evaluate("Boolean(document.querySelector('#ov-results-body .ov-result-selected'))"));
    await capture('resultats-d2-intervalles.png');
    await resultTab('retrieval');
    await set('ov-domain', 'medical');
    for (const category of ['fact_retrieval', 'complex_reasoning', 'contextual_summarize', 'creative_generation']) {
      await set('ov-category', category);
      await resultsReady();
      assert(await evaluate("[...document.querySelectorAll('#ov-results-body tr')].every(row => row.cells[2].textContent === '10')"));
    }
    await set('ov-category', 'all');
    await set('ov-campaign', 'v2');
    await resultsReady();
    assert(await evaluate("document.querySelector('#ov-result-scope').textContent.includes('23') && document.querySelectorAll('#ov-results-plot meter').length === 6"));
    await set('ov-result-chart', 'mrr');
    assert(await evaluate("[...document.querySelectorAll('#ov-results-body tr')].every(row => row.cells[1].textContent === 'N/A') && !document.querySelector('#ov-results-plot meter')"));
    await resultTab('statistics');
    assert(await evaluate("document.querySelector('#ov-results-body').textContent.includes('G-noHub') && [...document.querySelectorAll('#ov-results-body tr')].every(row => row.cells[3].textContent === 'N/A')"));
    await set('ov-campaign', 'd3');
    await resultTab('generation');
    assert.deepEqual(await evaluate("[...document.querySelector('#ov-result-chart').options].map(option => option.value)"),
      ['rouge', 'citation', 'invalid']);
    assert.equal(await evaluate("document.querySelectorAll('#ov-metric-definition math mfrac').length"), 2);
    assert(await evaluate("[...document.querySelectorAll('#ov-results-body tr')].every(row => row.cells[1].textContent === 'N/A')"));
    await set('ov-domain', 'novel');
    await set('ov-category', 'contextual_summarize');
    await resultsReady();
    assert(await evaluate("document.querySelector('#ov-results-body tr').cells[1].textContent.includes('21,62') && [...document.querySelectorAll('#ov-results-body tr')].every(row => row.cells[2].textContent === '1')"));
    await set('ov-result-chart', 'citation');
    assert(await evaluate("[...document.querySelectorAll('#ov-results-body tr')].every(row => row.cells[1].textContent.startsWith('0') && row.cells[2].textContent === '1')"));
    await set('ov-result-chart', 'rouge');
    await capture('resultats-d3-pilote.png');
    await resultTab('efficiency');
    await set('ov-result-stage', 'generation');
    await resultsReady();
    await set('ov-result-chart', 'total');
    assert(await evaluate("document.querySelector('#ov-results-body tr').cells[1].textContent.replace(/\\s/g, '') === '3991tokens'"));
    await resultTab('retrieval');
    await set('ov-domain', 'medical');
    await set('ov-category', 'fact_retrieval');
    await resultsReady();
    await set('ov-result-chart', 'overlap');
    assert.equal(await evaluate("document.querySelectorAll('#ov-metric-definition math').length"), 3);
    assert(await evaluate("document.querySelector('#ov-metric-definition math munder')?.textContent.includes('max')"));
    assert(await evaluate("document.querySelector('#ov-metric-definition math mfrac')?.textContent.includes('∩')"));
    assert(await evaluate(`(() => {
      const [top, bottom] = document.querySelector('#ov-metric-definition mfrac').children;
      return top.getBoundingClientRect().bottom <= bottom.getBoundingClientRect().top;
    })()`));
    await capture('formule-overlap.png');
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
      const key = {'Vector RAG':'vector', Reranking:'rerank', GraphRAG:'graph'}[route];
      await set('d3-archive-case', alias);
      await until(() => evaluate(`document.querySelector('#d3-status').textContent.includes('${alias}') &&
        document.querySelector('#d3-decision').textContent.includes('${route}') &&
        document.querySelectorAll('#d3-admissions .d3-accepted').length === ${admitted} &&
        !document.querySelector('#d3-comparison').hidden`), alias);
      assert(await evaluate("document.querySelector('#d3-selected[lang=en] + #d3-translation[lang=fr]:not([hidden])')?.textContent"));
      assert(await evaluate("document.querySelector('#d3-selected[lang=en]')?.textContent"));
      const active = await evaluate("[...document.querySelectorAll('#d3-result [data-trace-active]')].map(button => button.dataset.step)");
      assert.deepEqual(active, ['question', 'classification', 'dense', 'targets', 'router', key,
        ...(key === 'graph' ? ['protection'] : []), 'budget']);
    }
    await set('d3-archive-case', '6ec3c54e37e5f2a7');
    await until(() => evaluate("document.querySelector('#d3-paths details[open]')?.textContent.includes('CNB')"), 'CNB provenance');
    await evaluate("document.querySelector('#d3-result [data-flow]').scrollIntoView({block:'start'})");
    await capture('parcours-d3.png');
    await click('#d3-mode-live');
    assert.equal(await evaluate("document.querySelector('#d3-generate').checked"), false);
    assert.equal(await evaluate("document.querySelector('#d3-form').hidden"), false);
    assert.equal(await evaluate("document.querySelector('#d3-archive').hidden"), true);
    assert.equal(await evaluate("document.querySelectorAll('[data-trace-active]').length"), 0);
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
      assert(await evaluate("document.querySelector('#d3-result [data-flow-trace]').textContent.includes('exécution réelle')"));
    }
    await visit('architecture');
    await set('stu-theme', 'dark');
    await until(() => evaluate("document.documentElement.dataset.theme === 'dark'"), 'dark theme');
    await capture('architectures-sombre.png');
    await set('stu-theme', 'light');
    await send('Page.navigate', {url: new URL('/d3', url).href});
    await until(() => evaluate("location.pathname === '/d3' && !!document.querySelector('#d3-result [data-observed-route=graph]')"),
      'standalone D3');
    await send('Page.navigate', {url: new URL('/', url).href});
    await until(() => evaluate("location.pathname === '/' && document.querySelectorAll('#content [data-flow] [data-lane]').length === 3"),
      'historical D2 dashboard', 30000);
    await click('#content [data-flow] [data-step=risks]');
    assert(await evaluate("document.querySelector('#content [data-flow-caption]').textContent.includes('D2 examine')"));
    assert.deepEqual(exceptions, []);
    assert.deepEqual(api.filter(r => r.status >= 400), []);
    await fs.writeFile(path.join(evidence, 'BROWSER_CHECKS.json'), JSON.stringify({
      browser: (await send('Browser.getVersion')).product, layouts, sections: entries.map(([, section]) => section),
      labels, demos, graphChecks, fullscreen,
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
