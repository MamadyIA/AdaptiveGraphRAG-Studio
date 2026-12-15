"""Optional browser smoke test, using temporary data and synthetic scores only.
Usage: python tests/browser_smoke.py (Playwright + Chromium installed).
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from eval_app.server import load_resources
from eval_app.db import EvaluationDB

def main():
    cases,sha,_=load_resources()
    with tempfile.TemporaryDirectory() as tmp:
        db=EvaluationDB(Path(tmp)/'browser.sqlite',sha,cases)
        code=db.create_evaluator('BROWSER-TEST')
        env={**os.environ,'STUDIO_EVAL_DB':str(db.path)}
        # Smoke uses a distinct test port, no personal or real human annotations.
        proc=subprocess.Popen([sys.executable,'-m','uvicorn','eval_app.server:app','--host','127.0.0.1','--port','18001'],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            url='http://127.0.0.1:18001'
            for _ in range(100):
                try:
                    with urlopen(url,timeout=.2) as r: assert r.status==200
                    break
                except OSError: time.sleep(.1)
            else: raise RuntimeError('Test server failed to start')
            with sync_playwright() as p:
                path=os.getenv('CHROMIUM_PATH')
                browser=p.chromium.launch(headless=True,**({'executable_path':path} if path else {}),args=['--no-sandbox'])
                page=browser.new_page(viewport={'width':1440,'height':1000})
                errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto(url);page.get_by_label('Code individuel').fill(code)
                page.get_by_role('button',name='Accéder à l’évaluation').click()
                page.get_by_role('heading',name='Avant de commencer').wait_for()
                page.get_by_role('checkbox').check();page.get_by_role('button',name='Commencer',exact=True).click()
                page.get_by_role('heading',name='Dossier 1 sur 66').wait_for()
                page.get_by_role('button',name='Tout déplier').click()
                assert page.locator('.sources details:not([open])').count()==0
                page.get_by_role('button',name='Tout replier').click()
                assert page.locator('.sources details[open]').count()==0
                for name in ('correctness','faithfulness','evidence_sufficiency','citation_correctness'):
                    target=page.locator(f'input[name="{name}"][value="1"]')
                    if target.count(): target.check(force=True)
                page.locator('#comments').fill('TEST SYNTHETIQUE - ne pas analyser')
                # Capture a demonstration of the actual layout, without scores or archive names.
                if os.getenv('STUDIO_SMOKE_SCREENSHOT'):
                    page.screenshot(path=os.environ['STUDIO_SMOKE_SCREENSHOT'],full_page=True)
                page.get_by_role('button',name='Enregistrer et continuer').click()
                page.get_by_role('heading',name='Dossier 2 sur 66').wait_for()
                q=page.locator('.question').inner_text()
                page.get_by_role('button',name='Déconnexion').click()
                page.get_by_label('Code individuel').fill(code)
                page.get_by_role('button',name='Accéder à l’évaluation').click()
                page.get_by_role('heading',name='Dossier 2 sur 66').wait_for()
                assert page.locator('.question').inner_text()==q
                page.set_viewport_size({'width':390,'height':844})
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                assert not errors,errors
                browser.close()
            assert len(db.export()['annotations'])==1
            print('PASS: login, consent, sources, rating, submit, persistence, logout/relogin, mobile layout, no JavaScript exception.')
        finally:
            proc.terminate();proc.wait(timeout=10)

if __name__=='__main__':main()
