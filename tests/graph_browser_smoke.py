"""Offline Chromium smoke test. Exact HTML/CSS/JS and actual API response
fixtures; fetch transport alone is mocked. No live network or model calls."""
import os
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright
from dashboard_app.server import create_app
from rag_engine.resources import ResourceStore


def main():
    store=ResourceStore(os.environ['STUDIO_RESOURCES'])
    with TestClient(create_app(store=store,testing=True)) as c:
        qs=c.get('/api/questions').json();first=qs['questions'][0]['uid']
        novel=next(q['uid'] for q in qs['questions'] if q['domain']=='novel')
        fixtures={'/api/questions':qs}
        for uid,system,limit,selection in [(first,'adaptive_d2',25,'shared'),(first,'adaptive_d2',25,'relations'),(first,'adaptive_d2',15,'relations'),(first,'graph',15,'relations'),(novel,'graph',15,'relations')]:
            path=f'/api/graph-explorer/{uid}?system={system}&max_entities={limit}&selection={selection}'
            r=c.get(path);assert r.status_code==200
            fixtures[path]=r.json()
        html=c.get('/graph-explorer').text
        for path in ('/dashboard.css','/playground.css','/graph-explorer.css'):
            html=html.replace(f'<link rel="stylesheet" href="{path}">','')
        html=html.replace('<script src="/graph-explorer.js" defer></script>','')
        css='\n'.join(c.get(p).text for p in ('/dashboard.css','/playground.css','/graph-explorer.css'))
        script=c.get('/graph-explorer.js').text
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':1440,'height':1000})
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.set_content(html);page.add_style_tag(content=css)
            page.evaluate('data=>{window.fetch=async url=>{const k=decodeURIComponent(url);return {ok:Object.hasOwn(data,k),status:Object.hasOwn(data,k)?200:404,json:async()=>data[k]};};}',fixtures)
            page.add_script_tag(content=script)
            page.locator('#gx-content').wait_for(state='visible')
            assert page.locator('#gx-question option').count()==64
            d=fixtures[f'/api/graph-explorer/{first}?system=adaptive_d2&max_entities=25&selection=shared']
            assert page.locator('.gx-graph-node').count()==len(d['nodes'])
            assert page.locator('.gx-graph-edge').count()==len(d['edges'])
            page.locator('.gx-graph-node.chunk').first.click()
            assert 'Passage' in page.locator('#gx-inspector').inner_text()
            page.locator('#gx-inspector').get_by_role('button',name='Lire le passage complet').click()
            assert page.locator('.gx-passage-card[open]').count()==1
            page.select_option('#gx-selection','relations');page.locator('#gx-content').wait_for(state='visible')
            d=fixtures[f'/api/graph-explorer/{first}?system=adaptive_d2&max_entities=25&selection=relations']
            assert page.locator('#gx-edges button').count()==d['stats']['visible']['syntactic_relations']
            page.locator('#gx-edges button').first.click()
            edge=next(e for e in d['edges'] if e['kind']=='syntactic_relation')
            assert page.locator('#gx-inspector mark').text_content()==edge['evidence']
            page.locator('#gx-inspector').get_by_role('button',name='Lire le passage complet').click()
            sid=next(s['source_id'] for s in d['sources'] if s['chunk_id']==edge['chunk_id'])
            assert page.locator('#gx-passage-'+sid).evaluate('x=>x.open')
            page.locator('#gx-mentions').uncheck();assert page.locator('.gx-graph-edge.mention[visibility="hidden"]').count()==d['stats']['visible']['mentions']
            page.locator('#gx-mentions').check();page.locator('#gx-relations').uncheck();assert page.locator('.gx-graph-edge.relation[visibility="hidden"]').count()==d['stats']['visible']['syntactic_relations'];page.locator('#gx-relations').check()
            page.locator('#gx-node-search').fill('zzzz_no_match_zzzz');assert '0 nœud(s)' in page.locator('#gx-network-status').inner_text();page.locator('#gx-node-search').fill('')
            page.locator('#gx-plus').click();assert 'scale(1.25)' in page.locator('#gx-canvas>g').get_attribute('transform');page.locator('#gx-reset').click();assert 'scale(1)' in page.locator('#gx-canvas>g').get_attribute('transform')
            # Screenshot the real selected relation and its highlighted evidence.
            page.evaluate('window.scrollTo(0,0)')
            if os.getenv('STUDIO_GRAPH_SCREENSHOT'):page.screenshot(path=os.environ['STUDIO_GRAPH_SCREENSHOT'],full_page=True)
            page.select_option('#gx-limit','15');page.locator('#gx-content').wait_for(state='visible');assert page.locator('.gx-graph-node.entity').count()==15
            page.select_option('#gx-system','graph');page.locator('#gx-content').wait_for(state='visible');assert 'system=graph' in page.locator('#gx-playground').get_attribute('href')
            page.select_option('#gx-domain','novel');page.locator('#gx-content').wait_for(state='visible');assert page.locator('#gx-question option').count()==32
            assert page.locator('#gx-question').input_value()==novel
            page.locator('#gx-search').fill('zzzz_no_match_zzzz');assert page.locator('#gx-error').is_visible();assert page.locator('#gx-question option').count()==0
            page.locator('#gx-search').fill('');page.locator('#gx-content').wait_for(state='visible')
            page.set_viewport_size({'width':390,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'),page.evaluate('[document.documentElement.scrollWidth,window.innerWidth]')
            assert not errors,errors
            browser.close()
    print('PASS: offline Chromium, graph nodes/edges, selection, exact highlighted evidence, passage link, edge filters, search, zoom/reset, entity limit, architecture/domain, mobile width, no JS errors.')

if __name__=='__main__':main()
