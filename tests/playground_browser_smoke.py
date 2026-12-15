"""Offline rendering test with real responses from FastAPI TestClient.

No browser network, no running public service, no participant database.
Requires Playwright and installed Chromium. Browser transport is mocked only;
production API routes, HTML, CSS and JS are used unchanged.
"""
import os
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright
from dashboard_app.server import create_app
from rag_engine.resources import ResourceStore


def main():
    store = ResourceStore(os.environ['STUDIO_RESOURCES'])
    with TestClient(create_app(store=store, testing=True)) as client:
        qs = client.get('/api/questions').json()['questions']
        # Full real response fixtures for the 64 authorized questions, no reserved ones.
        payloads = {'/api/questions': {'questions': qs, 'count': len(qs)}}
        for q in qs:
            path = '/api/playground/' + q['uid']
            payloads[path] = client.get(path).json()
        html = client.get('/playground').text
        # Remove external resource tags from the offline fixture only.
        html = html.replace('<link rel="stylesheet" href="/dashboard.css"><link rel="stylesheet" href="/playground.css">', '')
        html = html.replace('<script src="/playground.js" defer></script>', '')
        css = client.get('/dashboard.css').text + '\n' + client.get('/playground.css').text
        script = client.get('/playground.js').text
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH', '/usr/bin/chromium'), headless=True, args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 1440, 'height': 1000})
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.set_content(html)
            page.add_style_tag(content=css)
            page.evaluate("data => { window.fetch = async url => { const key=decodeURIComponent(url); return {ok: Object.hasOwn(data,key),status: Object.hasOwn(data,key)?200:404,json: async()=>data[key]}; }; }", payloads)
            page.add_script_tag(content=script)
            page.get_by_role('heading', name='03 · Parcours d’Adaptive D2').wait_for(timeout=10000)
            assert page.locator('#pg-question option').count() == 64
            assert page.locator('.pg-table tbody tr').count() == 6
            uid = page.locator('#pg-question').input_value()
            fixture = payloads['/api/playground/' + uid]
            assert page.locator('.pg-answer').nth(0).text_content() == fixture['systems'][0]['answer']
            assert page.locator('.pg-answer').nth(1).text_content() == fixture['systems'][-1]['answer']
            page.locator('.pg-ref summary').click()
            assert page.locator('.pg-ref').evaluate('x => x.open')
            links=page.locator('.pg-answer a')
            if not links.count():
                # Pick an actual question with a recognized citation in D2.
                target=next(q for q in qs if '[S1]' in payloads['/api/playground/'+q['uid']]['systems'][-1]['answer'])
                page.select_option('#pg-question',target['uid']);page.get_by_role('heading',name='03 · Parcours d’Adaptive D2').wait_for()
                links=page.locator('.pg-answer a')
            link=links.first; dest=link.get_attribute('href');link.click()
            assert page.locator(dest).evaluate('x => x.open')
            page.select_option('#pg-system-0','rerank')
            uid=page.locator('#pg-question').input_value()
            assert page.locator('.pg-answer').nth(0).text_content()==payloads['/api/playground/'+uid]['systems'][1]['answer']
            page.locator('.pg-answer-card').first.get_by_role('button',name='Tout déplier').click()
            assert page.locator('.pg-answer-card').first.locator('details:not([open])').count()==0
            page.locator('.pg-answer-card').first.get_by_role('button',name='Tout replier').click()
            assert page.locator('.pg-answer-card').first.locator('details[open]').count()==0
            page.select_option('#pg-domain','novel')
            page.select_option('#pg-label','fact_retrieval')
            page.get_by_role('heading',name='03 · Parcours d’Adaptive D2').wait_for()
            assert page.locator('#pg-question option').count()==8
            assert page.locator('#pg-question').input_value().startswith('novel:')
            first=page.locator('#pg-question').input_value();page.locator('#pg-next').click()
            page.get_by_role('heading',name='03 · Parcours d’Adaptive D2').wait_for()
            assert first!=page.locator('#pg-question').input_value()
            page.locator('#pg-search').fill('zzzz_no_match_zzzz')
            assert page.locator('#pg-error').is_visible()
            assert page.locator('#pg-question option').count()==0
            page.locator('#pg-search').fill('');page.get_by_role('heading',name='03 · Parcours d’Adaptive D2').wait_for()
            page.evaluate('window.scrollTo(0,0)')
            if os.getenv('STUDIO_PLAYGROUND_SCREENSHOT'):
                page.screenshot(path=os.environ['STUDIO_PLAYGROUND_SCREENSHOT'],full_page=True)
            page.set_viewport_size({'width':390,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), page.evaluate('[document.documentElement.scrollWidth,window.innerWidth]')
            assert not errors, errors
            browser.close()
        print('PASS: offline Chromium rendering, 64 questions, filters, pagination, empty result, reference, exact answer text, citation navigation, comparison selector, passages, mobile width, no JS errors.')

if __name__=='__main__':
    main()
