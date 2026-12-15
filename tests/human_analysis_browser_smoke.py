"""Offline Chromium. HTML/CSS/JS exact; fetch mocked with actual test API reports.
No real human annotations: the released fixture exists only in a temporary test DB.
"""
import json
import os
import sys
import tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright
from rag_engine.resources import ResourceStore
from eval_app.db import EvaluationDB
from human_analysis_app.analysis import Study
from human_analysis_app.server import create_app


def main():
    store=ResourceStore(os.environ['STUDIO_RESOURCES']);study=Study(store)
    password='browser-smoke-temporary-password';auth=('admin',password)
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/'evaluation.sqlite3'
        with TestClient(create_app(password=password,db_path=path,store=store,testing=True)) as c:
            empty=c.get('/api/report',auth=auth).json()
            html=c.get('/',auth=auth).text.replace('<link rel="stylesheet" href="/analysis.css">','').replace('<script defer src="/analysis.js"></script>','')
            css=c.get('/analysis.css',auth=auth).text;script=c.get('/analysis.js',auth=auth).text
        db=EvaluationDB(path,study.sample_hash,study.ids)
        for label in ('EVAL-001','EVAL-002'):db.create_evaluator(label)
        for eid in (1,2):
            db.consent(eid)
            while (item:=db.next_case(eid)) is not None:
                rid=item['review_id'];db.submit(eid,rid,study.ai[rid],'Synthetic browser test only')
        export=Path(temp)/'closed.json';export.write_text(json.dumps(db.export()),encoding='utf-8')
        with TestClient(create_app(password=password,export_path=export,release=True,store=store,testing=True)) as c:
            released=c.get('/api/report',auth=auth).json();assert released['released']
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.set_content(html);page.add_style_tag(content=css)
            page.evaluate('data=>{window.fixture=data;window.fetch=async()=>({ok:true,status:200,json:async()=>window.fixture})}',empty)
            page.add_script_tag(content=script);page.wait_for_function('document.querySelector("#registered").textContent==="0"')
            assert page.locator('#locked').is_visible() and not page.locator('#unlocked').is_visible()
            assert 'absente' in page.locator('#source').inner_text()
            if os.getenv('STUDIO_HUMAN_SCREENSHOT'):page.screenshot(path=os.environ['STUDIO_HUMAN_SCREENSHOT'],full_page=True)
            page.evaluate('data=>window.fixture=data',released);page.locator('#refresh').click();page.locator('#unlocked').wait_for(state='visible')
            assert page.locator('#participants tr').count()==2 and page.locator('#scores tr').count()==6
            assert page.locator('#bars meter').count()==12 and page.locator('#agreement tr').count()==1
            assert page.locator('#human-ai tr').count()==2
            for m in ('faithfulness','evidence_sufficiency','citation_correctness'):
                page.select_option('#metric',m);assert page.locator('#scores tr').count()==6
                assert page.locator('#agreement tr').count()==1
            assert page.locator('.exports a').count()==4
            page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth')
            assert not errors,errors
            browser.close()
    print('PASS: offline Chromium; empty/closed states, refresh, real API test fixtures, metric filters, charts, agreement tables, mobile width; no JS errors.')
if __name__=='__main__':main()
