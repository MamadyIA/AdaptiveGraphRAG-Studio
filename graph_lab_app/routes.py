"""Local read-only endpoints. Never reveal reserved benchmark questions or gold labels."""
import csv,io,json,sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Literal
from fastapi import HTTPException,Query
from fastapi.responses import FileResponse,Response
from .protocol import BUNDLE_SHA,VERSION,fingerprint
from .verified import ResourceError, ResultFiles
from studio_ui.shell import LAB_SECTIONS, page_response, section_links
WEB=Path(__file__).resolve().parent/'web'
DATA=Path(__file__).resolve().parents[1]/'data'/'graph_lab_v1'
Domain=Literal['novel','medical','all']
class Lab:
    def __init__(self, data):
        self.data = Path(data)
        self.files = ResultFiles(self.data, VERSION, 'lab.sqlite')

    @staticmethod
    def _validate(manifest, summary):
        publication = summary['protocol']
        material = {key: value for key, value in publication.items() if key != 'fingerprint'}
        if manifest['source_sha256'] != BUNDLE_SHA or material['bundle_sha256'] != BUNDLE_SHA:
            raise ResourceError('Archive source du protocole différente.')
        digest = publication['fingerprint']
        if digest != manifest['protocol_sha256'] or digest != fingerprint(material):
            raise ResourceError('Empreinte du protocole différente.')

    def verified(self):
        try:
            return self.files.verified(self._validate)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise HTTPException(503, 'Résultats G0–G4 absents ou non conformes. Vérifiez le manifeste, le protocole et la base du laboratoire.') from None

    def summary(self):
        return self.verified().summary

    @contextmanager
    def connection(self):
        database = sqlite3.connect((self.data / 'lab.sqlite').resolve().as_uri() + '?mode=ro', uri=True)
        database.row_factory = sqlite3.Row
        try:
            yield database
        finally:
            database.close()

    @contextmanager
    def conn(self):
        self.verified()
        with self.connection() as database:
            yield database

    def search(self,domain,query,limit):
        with self.conn() as c:
            return [dict(r) for r in c.execute('''SELECT id,domain,source,number,token_count FROM chunks WHERE (?='all' OR domain=?) AND instr(lower(id),lower(?))>0 ORDER BY domain,source,number LIMIT ?''',(domain,domain,query,limit))] if query else [dict(r) for r in c.execute('SELECT id,domain,source,number,token_count FROM chunks WHERE (?=\'all\' OR domain=?) ORDER BY domain,source,number LIMIT ?',(domain,domain,limit))]
    def chunk(self,cid):
        with self.conn() as c:
            row=c.execute('SELECT * FROM chunks WHERE id=?',(cid,)).fetchone()
            if not row:raise HTTPException(404,'Passage introuvable')
            data=dict(row);text=data['text'];data['units']=[{**dict(r),'text':text[r['start_char']:r['end_char']]} for r in c.execute('SELECT * FROM units WHERE chunk_id=? ORDER BY start_char',(cid,))]
            data['mentions']=[dict(r) for r in c.execute('SELECT m.entity,m.unit,m.start_char,m.end_char,m.type,n.label FROM mentions m JOIN nodes n ON n.id=m.entity WHERE chunk_id=? ORDER BY m.start_char,m.end_char',(cid,))]
            data['claims']=[]
            for r in c.execute('''SELECT a.*,s.label AS subject_label,o.label AS object_label, au.verdict,au.justification FROM claims a JOIN nodes s ON s.id=a.subject JOIN nodes o ON o.id=a.object LEFT JOIN audit au ON au.claim_id=a.id WHERE a.chunk_id=? ORDER BY a.start_char,a.id''',(cid,)):
                item=dict(r);item['flags']=json.loads(item['flags']);data['claims'].append(item)
            return data
    def audit(self,domain,verdict,limit,offset):
        with self.conn() as c:
            return [dict(r) for r in c.execute('''SELECT a.sample_id,a.verdict,a.justification,c.id,c.chunk_id,c.predicate,c.evidence,c.active,c.flags,s.label AS subject,o.label AS object,s.domain FROM audit a JOIN claims c ON a.claim_id=c.id JOIN nodes s ON c.subject=s.id JOIN nodes o ON c.object=o.id WHERE (?='all' OR s.domain=?) AND (?='all' OR a.verdict=?) ORDER BY a.sample_id LIMIT ? OFFSET ?''',(domain,domain,verdict,verdict,limit,offset))]
    def pilot(self):
        # Only local explicitly generated candidates, never incorporated in frozen graph comparison.
        p=self.data/'pilot'/'manifest.json'
        if not p.is_file():return {'status':'not_run','processed':0,'candidates':0,'target':200}
        try:
            v=json.loads(p.read_text(encoding='utf-8'));return {k:v[k] for k in ['status','processed','candidates','target','failed','model','sample_sha256']}
        except (OSError,KeyError,ValueError,TypeError):return {'status':'invalid_manifest','processed':0,'candidates':0,'target':200}

def install_graph_lab(app,*,data_path=DATA):
    lab=Lab(data_path)
    from .enriched_web import install_enriched
    install_enriched(app, data_path=Path(data_path).parent / "graph_lab_spacy_v1", lab=lab)
    @app.get('/graph-lab',include_in_schema=False)
    def page():
        template = (WEB / 'index.html').read_text(encoding='utf-8')
        return page_response(template.replace('<!-- studio:lab-sections -->', section_links('Comparaison des graphes', LAB_SECTIONS)), 'lab')
    @app.get('/graph-lab.js',include_in_schema=False)
    def js():return FileResponse(WEB/'lab.js',media_type='application/javascript')
    @app.get('/graph-lab.css',include_in_schema=False)
    def css():return FileResponse(WEB/'lab.css',media_type='text/css')
    @app.get('/api/graph-lab/summary')
    def summary():return lab.summary()
    @app.get('/api/graph-lab/chunks')
    def chunks(domain:Domain='all',q:str=Query('',max_length=100),limit:int=Query(50,ge=1,le=100)):return lab.search(domain,q,limit)
    @app.get('/api/graph-lab/chunk/{cid}')
    def chunk(cid:str):return lab.chunk(cid)
    @app.get('/api/graph-lab/audit')
    def audit(domain:Domain='all',verdict:Literal['all','S','A','I','U']='all',limit:int=Query(25,ge=1,le=100),offset:int=Query(0,ge=0,le=300)):return lab.audit(domain,verdict,limit,offset)
    @app.get('/api/graph-lab/pilot')
    def pilot():return lab.pilot()
    @app.get('/api/graph-lab/results.csv')
    def csv_results():
        rows=lab.summary()['retrieval'];buf=io.StringIO();w=csv.DictWriter(buf,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows);return Response(buf.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="graph_lab_retrieval.csv"'})
