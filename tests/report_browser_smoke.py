"""Offline Chromium: actual FastAPI responses supplied to a simulated fetch.
Requires Playwright/Chromium only for optional QA, not for Studio.
"""
import os, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright, expect
from dashboard_app.server import create_app
from rag_engine.resources import ResourceStore

with TestClient(create_app(store=ResourceStore(os.environ['STUDIO_RESOURCES']),testing=True)) as c:
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox'])
        page=b.new_page(viewport={'width':1440,'height':1000},device_scale_factor=1)
        errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        console=[];page.on('console',lambda m:console.append(m.text) if m.type=='error' else None)
        html=c.get('/scientific-report').text
        paths=['/dashboard.css','/playground.css','/scientific-report.css']
        css='\n'.join(c.get(x).text for x in paths)
        for x in paths:html=html.replace(f'<link rel="stylesheet" href="{x}">','')
        html=html.replace('<script defer src="/scientific-report.js"></script>','')
        from itertools import product
        payload={'/api/scientific-report?projection=rapport':c.get('/api/scientific-report?projection=rapport').json()}
        from urllib.parse import urlencode
        for domain,label in product(['','novel','medical'],['','fact_retrieval','complex_reasoning','contextual_summarize','creative_generation']):
            q=urlencode({k:v for k,v in [('domain',domain),('label',label)] if v})
            url='/api/dashboard/scope?projection=rapport'+('&'+q if q else '')
            payload[url]=c.get(url).json()
        page.set_content(html);page.add_style_tag(content=css)
        page.evaluate('(d)=>{window.fetch=async(url)=>({ok:Object.hasOwn(d,url),status:Object.hasOwn(d,url)?200:404,json:async()=>d[url]})}',payload)
        page.add_script_tag(content=c.get('/scientific-report.js').text)
        page.wait_for_selector('html[data-report-ready=true]',state='attached',timeout=20000)
        assert page.locator('#report .report-page').count()==6
        assert page.locator('.page-foot').count()==0
        assert page.locator('.arch-branch').count()==3
        assert 'Graph RAG' in page.locator('#sim-result').inner_text()
        page.select_option('#sim-label','fact_retrieval')
        assert 'Reranking' in page.locator('#sim-result').inner_text() and '3' in page.locator('#sim-result').inner_text()
        page.select_option('#sim-label','creative_generation')
        assert 'Vector RAG' in page.locator('#sim-result').inner_text()
        page.locator('#sim-risks input[value="missing_entities"]').check()
        assert 'Reranking' in page.locator('#sim-result').inner_text()
        page.locator('#sim-risks input[value="missing_entities"]').uncheck()
        page.select_option('#sim-label','complex_reasoning')
        if os.getenv('STUDIO_REPORT_ARCH_SCREENSHOT'):
            page.locator('#p3').screenshot(path=os.environ['STUDIO_REPORT_ARCH_SCREENSHOT'])
        assert page.locator('[data-value="reduction"]').first.inner_text().replace('\u202f',' ').startswith('11,99')
        assert page.locator('#exp-table tr').count()==6
        assert page.locator('#layer-table tr').count()==3
        page.select_option('#pr-domain','medical');assert 'seule composante' in page.locator('#pr-note').inner_text()
        page.select_option('#class-metric','accuracy');assert '81,56' in page.locator('#class-note').inner_text()
        for domain in ['novel','medical','all']:
            page.select_option('#top-domain',domain)
            assert page.locator('#degree-chart svg').count()==1
        for pool in ['entity','all']:
            page.select_option('#rob-pool',pool)
            assert ('30 %' if pool=='entity' else '5 %') in page.locator('#rob-note').inner_text()
        page.select_option('#exp-domain','novel');page.select_option('#exp-label','complex_reasoning')
        expect(page.locator('#exp-scope')).to_contain_text('10 questions',timeout=15000)
        page.select_option('#exp-metric','rouge_l_local');assert 'ROUGE-L' in page.locator('#exp-title').inner_text()
        page.locator('#exp-chart .interactive-mark').first.focus();assert 'Vector' in page.locator('#exp-chart .chart-readout').inner_text()
        # Print must show the global scope and restore the interactive selection.
        page.evaluate("window.dispatchEvent(new Event('beforeprint'))")
        assert '80 questions' in page.locator('#exp-scope').inner_text()
        page.evaluate("window.dispatchEvent(new Event('afterprint'))")
        assert '10 questions' in page.locator('#exp-scope').inner_text()
        assert page.locator('#exp-domain').input_value()=='novel'
        page.select_option('#exp-label','');page.select_option('#exp-domain','');expect(page.locator('#exp-scope')).to_contain_text('80 questions')
        page.select_option('#exp-metric','total_tokens');page.select_option('#pr-domain','novel');page.select_option('#class-metric','macro_f1')
        page.evaluate('window.scrollTo(0,0)')
        if os.getenv('STUDIO_REPORT_SCREENSHOT'):page.screenshot(path=os.environ['STUDIO_REPORT_SCREENSHOT'])
        if os.getenv('STUDIO_REPORT_NETWORK_SCREENSHOT'):
            page.locator('#p4').screenshot(path=os.environ['STUDIO_REPORT_NETWORK_SCREENSHOT'])
        if os.getenv('STUDIO_REPORT_PRINT'):
            page.pdf(path=os.environ['STUDIO_REPORT_PRINT'],format='A4',print_background=True,prefer_css_page_size=True,display_header_footer=False)
        page.set_viewport_size({'width':390,'height':844})
        assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth'),page.evaluate('[document.documentElement.scrollWidth,window.innerWidth]')
        assert not errors,errors
        assert not console,console
        b.close()
print('PASS: report six sections, real API values, filters, keyboard focus, print reset, mobile width, no browser errors.')
