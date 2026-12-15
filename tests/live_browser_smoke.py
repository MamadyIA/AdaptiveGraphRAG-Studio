"""Optional offline Chromium smoke: uses explicit synthetic API payload, not real inference."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
from live_app.server import create_app
from fastapi.testclient import TestClient

def run():
    payload={'route':'graph','classification':{'predicted_label':'complex_reasoning','probabilities':{'fact_retrieval':.1,'complex_reasoning':.7,'contextual_summarize':.1,'creative_generation':.1}},'budget':4096,'retrieval_input_tokens':80,'input_tokens':80,'output_tokens':12,'total_tokens':92,'wall_time_s':1.2,'stop_type':'eos','initial_signals':{'top_similarity':.7,'rank_gap':.1,'term_coverage':.5,'entity_coverage':None,'redundancy_rate':0},'final_signals':{'top_similarity':.7,'rank_gap':.1,'term_coverage':1,'entity_coverage':None,'redundancy_rate':0},'initial_risks':['low_term_coverage'],'final_risks':[],'answer':'Synthetic browser fixture [S1].','citations':['S1'],'invalid_citations':[],'sources':[{'source_id':'S1','source':'Synthetic fixture','chunk_id':'fixture:1','rank':1,'text':'Synthetic passage for testing the interface only.'}],'initial_sources':[],'initial_budget':4096,'selected_chunks':1,'excluded_chunks':0,'removed_duplicates':[],'graph_metrics':{'converged':True},'reranker_metrics':None,'retrieval_pipeline_s':.1,'worker_s':.5,'generation_s':.7,'tokenizer_delta':0,'versions':{},'retrieval_model_revisions':{}}
    with TestClient(create_app(pipeline=lambda task,progress:payload,testing=True)) as client, sync_playwright() as p:
        browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'],headless=True)
        page=browser.new_page(viewport={'width':1365,'height':900});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        html=client.get('/').text
        for path in ('/dashboard.css','/live.css'):
            html=html.replace(f'<link rel="stylesheet" href="{path}">','')
        html=html.replace('<script src="/live.js" defer></script>','')
        page.set_content(html)
        page.add_style_tag(content=client.get('/dashboard.css').text+'\n'+client.get('/live.css').text)
        fixtures={'/api/live/ready':client.get('/api/live/ready').json(),'/api/live/status':client.get('/api/live/status').json(),'/api/live/query':payload}
        page.evaluate('data=>{window.fetch=async url=>({ok:Object.hasOwn(data,url),status:Object.hasOwn(data,url)?200:404,json:async()=>data[url]});}',fixtures)
        page.add_script_tag(content=client.get('/live.js').text)
        page.fill('#question','Synthetic interface test only');page.click('#submit');page.wait_for_selector('#results:not([hidden])');assert 'Synthetic browser fixture' in page.locator('#answer').inner_text();page.locator('.citation').click();assert page.locator('#source-S1').get_attribute('open') is not None;assert 'Graph RAG' in page.locator('#kpis').inner_text();page.set_viewport_size({'width':375,'height':812});assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth+1');assert not errors,errors;browser.close()
    print('Offline Chromium: submission, results, citation link, mobile width; synthetic API fixture only.')
if __name__=='__main__':run()
