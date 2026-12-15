"""Offline browser smoke using real response and image bytes; transport mocked."""
import base64, os, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright
from dashboard_app.server import create_app
from rag_engine.resources import ResourceStore

with TestClient(create_app(store=ResourceStore(os.environ['STUDIO_RESOURCES']),testing=True)) as c:
    data=c.get('/api/network-analysis').json();html=c.get('/network-analysis').text
    paths=['/dashboard.css','/playground.css','/network-analysis.css'];css='\n'.join(c.get(x).text for x in paths)
    for x in paths:html=html.replace(f'<link rel="stylesheet" href="{x}">','')
    html=html.replace('<script defer src="/network-analysis.js"></script>','')
    assets={f'/network-analysis/files/{n}':'data:image/png;base64,'+base64.b64encode(c.get('/network-analysis/files/'+n).content).decode() for n in ['01_degres.png','02_robustesse.png','03_robustesse.png','04_modularite.png','05_clustering.png']}
    for url,uri in assets.items():html=html.replace(f'src="{url}"',f'src="{uri}"')
    script=c.get('/network-analysis.js').text
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox']);page=b.new_page(viewport={'width':1400,'height':950});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        page.set_content(html);page.add_style_tag(content=css)
        page.evaluate('([d,assets])=>{window.fetch=async()=>({ok:true,json:async()=>d});const im=document.getElementById("robust-chart");const proto=Object.getOwnPropertyDescriptor(HTMLImageElement.prototype,"src");Object.defineProperty(im,"src",{get(){return proto.get.call(this)},set(v){proto.set.call(this,assets[v]||v)}})}',[data,assets]);page.add_script_tag(content=script)
        page.locator('#body').wait_for(state='visible');assert page.locator('#metrics tr').count()==14
        for layer in ['full_simple','mentions','syntax_only']:
            for domain in ['all','novel','medical']:
                page.select_option('#layer',layer);page.select_option('#domain',domain)
                v=next(x for x in data['summary']['topology'] if x['layer']==layer and x['scope']==domain)
                assert int(''.join(filter(str.isdigit,page.locator('#metrics tr').first.locator('td').nth(1).inner_text())))==v['nodes']
        page.select_option('#layer','full_simple');page.select_option('#domain','all');page.select_option('#pool','entity');assert page.locator('#robustness tr').count()==6
        assert 'maintenus' in page.locator('#robust-note').inner_text();assert page.locator('#robust-chart').evaluate('x=>x.complete && x.naturalWidth>0')
        page.select_option('#pool','all');assert 'fragmentation' in page.locator('#robust-note').inner_text()
        assert page.locator('#communities tr').count()==21
        assert page.locator('#pagerank tr').count()==2
        page.evaluate('window.scrollTo(0,0)');page.screenshot(path=os.getenv('STUDIO_TOPOLOGY_SCREENSHOT','topology_check.png'))
        page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'),page.evaluate('[document.documentElement.scrollWidth,window.innerWidth]')
        assert not errors,errors;b.close()
print('PASS: offline Chromium; 9 topology filter combinations, 2 robustness modes, figures, tables, mobile width, no JS errors.')
