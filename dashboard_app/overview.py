"""Scientific presentation, backed by the Studio's qualified read-only resources."""

from contextlib import closing
from pathlib import Path
import sqlite3
from typing import Literal

from fastapi import HTTPException, Query, Request
from fastapi.responses import FileResponse

from demo_d3.routes import demo_markup
from graph_lab_app.comparison import Comparison
from graph_lab_app.enriched_web import EnrichedGraph
from graph_lab_app.protocol import BITS
from graph_lab_app.routes import DATA, Lab
from rag_engine.config import BASE, GRAPH_RETRIEVAL_CONFIG
from studio_ui.d3_flow import architecture_gallery, diagram
from studio_ui.shell import page_response
from .network_view import install_network_view

HERE = Path(__file__).resolve().parent
WEB = HERE / 'web'
GRAPHS = Literal['G0', 'G1', 'G2', 'G3', 'G4', 'G5']


def connection(path):
    database = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
    database.row_factory = sqlite3.Row
    return closing(database)


def neighbor_rows(database, center, mask, g5):
    mention_only = "AND kind='mention'" if g5 else ''
    sql = f'''
        WITH incident AS (
            SELECT v AS neighbor, kind FROM links WHERE u = ? AND mask & ? != 0 {mention_only}
            UNION ALL
            SELECT u AS neighbor, kind FROM links WHERE v = ? AND mask & ? != 0 {mention_only}
        )
        , grouped AS (
            SELECT DISTINCT n.id,n.label,n.kind,n.source,i.kind AS edge,c.id AS passage
            FROM incident i JOIN nodes n ON n.id = i.neighbor LEFT JOIN chunks c ON c.node = n.id
        ), ranked AS (
            SELECT *, row_number() OVER (PARTITION BY kind ORDER BY id,edge) AS position FROM grouped
        )
        SELECT id,label,kind,source,edge,passage FROM ranked
        WHERE position<=8 ORDER BY kind='chunk' DESC,position,id
    '''
    return [dict(row) for row in database.execute(sql, (center, mask, center, mask))]


def neighborhood(database, center, mask, enriched=None):
    selected = database.execute("SELECT id,label,kind,source FROM nodes WHERE id = ? AND kind='entity' AND mask & ? != 0",
                                (center, mask)).fetchone()
    if selected is None:
        raise HTTPException(404, 'Entité indisponible dans cette variante.')
    neighbors = neighbor_rows(database, center, mask, enriched is not None)
    mention_filter = "AND kind='mention'" if enriched is not None else ''
    degree_neighbors = {
        item[0] for item in database.execute(f'''
            SELECT v FROM links WHERE u=? AND mask & ? != 0 {mention_filter}
            UNION SELECT u FROM links WHERE v=? AND mask & ? != 0 {mention_filter}
        ''', (center, mask, center, mask))
    }
    if enriched is not None:
        with connection(enriched.folder / 'graph.sqlite') as db:
            degree_neighbors.update(item[0] for item in db.execute('''
                SELECT object FROM relations WHERE subject=? AND subject!=object
                UNION SELECT subject FROM relations WHERE object=? AND subject!=object
            ''', (center, center)))
            proofs = [dict(r) for r in db.execute('''
                SELECT CASE WHEN subject=? THEN object ELSE subject END AS target,
                       chunk_id,predicate,evidence,start_char,end_char
                FROM relations WHERE (subject=? OR object=?) AND subject!=object ORDER BY id LIMIT 18
            ''', (center, center, center))]
        for proof in proofs:
            entity = database.execute('SELECT id,label,kind,source FROM nodes WHERE id=?', (proof['target'],)).fetchone()
            if entity:
                neighbors.append({**dict(entity), 'edge': 'syntax', 'passage': proof['chunk_id'], 'proof': proof})
    else:
        for item in neighbors:
            if item['edge'] != 'syntax':
                continue
            proof = database.execute('''
                SELECT chunk_id,predicate,evidence,start_char,end_char FROM claims
                WHERE ((subject=? AND object=?) OR (subject=? AND object=?))
                  AND (? NOT IN (4,8,16) OR active = 1) ORDER BY id LIMIT 1
            ''', (center, item['id'], item['id'], center, mask)).fetchone()
            if proof:
                item.update(passage=proof['chunk_id'], proof=dict(proof))
        for item in neighbors:
            if item['kind'] == 'claim':
                proof = database.execute('SELECT chunk_id,predicate,evidence,start_char,end_char FROM claims WHERE node=?',
                                         (item['id'],)).fetchone()
                if proof:
                    item.update(passage=proof['chunk_id'], proof=dict(proof))
            elif item['kind'] == 'unit':
                row = database.execute('SELECT u.chunk_id,u.start_char,u.end_char,c.text FROM units u JOIN chunks c ON c.id=u.chunk_id WHERE u.id=?',
                                       (item['id'],)).fetchone()
                if row:
                    item.update(passage=row['chunk_id'], proof={'evidence': row['text'][row['start_char']:row['end_char']]})
    return {'center': {**dict(selected), 'degree': len(degree_neighbors - {center})}, 'neighbors': neighbors}


def install_overview(app):
    lab = Lab(DATA)
    enriched = EnrichedGraph(DATA.parent / 'graph_lab_spacy_v1')
    comparison = Comparison(lab, enriched)
    install_network_view(app, lab, enriched, comparison)

    @app.get('/overview', include_in_schema=False)
    def page():
        template = (WEB / 'overview.html').read_text(encoding='utf-8')
        return page_response(template.replace('<!-- overview:hero-flow -->', diagram(compact=True))
                             .replace('<!-- overview:flow -->', architecture_gallery())
                             .replace('<!-- overview:demo -->', demo_markup()), 'overview')

    @app.get('/overview.css', include_in_schema=False)
    def css():
        return FileResponse(WEB / 'overview.css', media_type='text/css')

    @app.get('/overview.js', include_in_schema=False)
    def javascript():
        return FileResponse(WEB / 'overview.js', media_type='application/javascript')

    @app.get('/overview-network.js', include_in_schema=False)
    def network_javascript():
        return FileResponse(WEB / 'overview-network.js', media_type='application/javascript')

    @app.get('/overview-results.js', include_in_schema=False)
    def results_javascript():
        return FileResponse(WEB / 'overview-results.js', media_type='application/javascript')

    @app.get('/api/overview/method')
    def method(request: Request):
        store = request.app.state.store
        return {
            'corpus': {key: store.graph_stats[key] for key in ('chunks', 'entities')},
            'classification': store.summaries['classification_validation'],
            'confusion': None,
            'parameters': {key: BASE[key] for key in ('chunk_size', 'chunk_overlap', 'candidate_k', 'top_k')},
            'ppr': GRAPH_RETRIEVAL_CONFIG,
        }

    @app.get('/api/overview/graphs')
    def graphs():
        base = lab.summary()
        try:
            _, g5 = comparison.verified()
            extra = [row for row in g5.summary['topology'] if row['variant'] == 'G5']
        except HTTPException:
            extra = []
        return {'topology': base['topology'] + extra, 'g5_available': bool(extra)}

    @app.get('/api/overview/neighbors')
    def neighbors(graph: GRAPHS = 'G5', q: str = Query('', max_length=120), entity: int | None = Query(None, ge=1),
                  domain: Literal['novel', 'medical', 'all'] = 'all'):
        if graph == 'G5':
            comparison.verified()
        mask = BITS['G1' if graph == 'G5' else graph]
        with lab.conn() as database:
            if entity is not None:
                return neighborhood(database, entity, mask, enriched if graph == 'G5' else None)
            query = q.strip()
            if not query:
                return {'entities': []}
            return {'entities': [dict(row) for row in database.execute('''
                SELECT id,label,source,domain FROM nodes WHERE kind='entity' AND mask & ? != 0
                  AND (?='all' OR domain=?) AND instr(lower(label),lower(?))>0
                ORDER BY lower(label)!=lower(?), length(label), id LIMIT 18
            ''', (mask, domain, domain, query, query))]}
