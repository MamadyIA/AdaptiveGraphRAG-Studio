"""Bounded, read-only views of the qualified Graph Lab variants."""

from collections import defaultdict, deque
from contextlib import contextmanager
from typing import Literal

from fastapi import HTTPException, Query

from graph_lab_app.protocol import BITS
from graph_lab_app.routes import Domain

Variant = Literal['G0', 'G1', 'G2', 'G3', 'G4', 'G5']
NodeKind = Literal['all', 'entity', 'chunk', 'unit', 'claim']
Relation = Literal['all', 'mention', 'syntax', 'unit_in', 'unit_mention',
                   'claim_subject', 'claim_object', 'claim_evidence']
NODE_FIELDS = 'id, label, kind, domain, source'
# Both are actual entities in well-connected, document-scoped neighborhoods.
DEFAULT_SEEDS = {'medical': 917, 'novel': 121770}


def slots(values):
    return ','.join('?' for _ in values)


@contextmanager
def open_graph(lab, enriched, comparison, *variants):
    if 'G5' in variants:
        comparison.verified()
    else:
        lab.verified()
    with lab.connection() as database:
        if 'G5' in variants:
            uri = (enriched.folder / 'graph.sqlite').resolve().as_uri() + '?mode=ro'
            database.execute('ATTACH DATABASE ? AS g5', (uri,))
        yield database


class NetworkView:
    def __init__(self, database, variant):
        self.db = database
        self.variant = variant
        self.mask = BITS['G1' if variant == 'G5' else variant]

    def nodes(self, ids):
        result = {}
        for start in range(0, len(ids), 400):
            batch = ids[start:start + 400]
            result.update((row['id'], dict(row)) for row in self.db.execute(f'''
                SELECT {NODE_FIELDS} FROM nodes
                WHERE id IN ({slots(batch)}) AND mask & ? != 0 AND kind != 'document'
            ''', (*batch, self.mask)))
        return result

    def seed(self, domain, source, requested):
        for point in (requested, DEFAULT_SEEDS.get(domain, DEFAULT_SEEDS['medical'])):
            if point is None:
                continue
            node = self.nodes([point]).get(point)
            if node and (domain == 'all' or node['domain'] == domain) and (not source or node['source'] == source):
                return node
        row = self.db.execute(f'''
            SELECT {NODE_FIELDS} FROM nodes
            WHERE kind='chunk' AND mask & ? != 0 AND (?='all' OR domain=?) AND (?='' OR source=?)
            ORDER BY id LIMIT 1
        ''', (self.mask, domain, domain, source, source)).fetchone()
        if row is None:
            raise HTTPException(404, 'Aucun point de départ dans ce périmètre.')
        return dict(row)

    def links(self, ids, relation='all', *, induced=False):
        if not ids:
            return set()
        marks = slots(ids)
        operator = 'AND' if induced else 'OR'
        kinds = "kind='mention'" if self.variant == 'G5' else "kind!='containment'"
        # Separate incident queries let SQLite use the existing indexes on both endpoints.
        if induced:
            query = f'''
                SELECT u,v,kind FROM links WHERE u IN ({marks}) AND v IN ({marks})
                  AND mask & ? != 0 AND {kinds} AND (?='all' OR kind=?)
            '''
            base = self.db.execute(query, (*ids, *ids, self.mask, relation, relation))
        else:
            query = f'''
                SELECT u,v,kind FROM links WHERE u IN ({marks}) AND mask & ? != 0 AND {kinds} AND (?='all' OR kind=?)
                UNION ALL
                SELECT u,v,kind FROM links WHERE v IN ({marks}) AND mask & ? != 0 AND {kinds} AND (?='all' OR kind=?)
            '''
            base = self.db.execute(query, (*ids, self.mask, relation, relation, *ids, self.mask, relation, relation))
        edges = {tuple(row) for row in base}
        if self.variant == 'G5' and relation in ('all', 'syntax'):
            edges.update(tuple(row) for row in self.db.execute(f'''
                SELECT min(subject,object),max(subject,object),'syntax' FROM g5.relations
                WHERE subject!=object AND (subject IN ({marks}) {operator} object IN ({marks}))
            ''', (*ids, *ids)))
        return edges

    def around(self, ids, relation, seen):
        neighbors = {node for u, v, _ in self.links(ids, relation) for node in (u, v)} - seen
        return self.nodes(sorted(neighbors)).values()

    def sample(self, center, limit, depth, kind, relation):
        start = center['id']
        first = self.around([start], relation, {start})
        desired_first = [node for node in first if kind in ('all', node['kind'])]
        capacity = limit - 1
        if depth == 1:
            selected_first = balanced(desired_first, capacity)
            second = []
        else:
            selected_first = balanced(desired_first, capacity // 2)
            # A type filter can hide intermediaries without expanding beyond two hops.
            frontier = selected_first if kind == 'all' else balanced(first, capacity)
            seen = {start, *(node['id'] for node in first)}
            candidates = self.around([node['id'] for node in frontier], relation, seen)
            second = balanced([node for node in candidates if kind in ('all', node['kind'])],
                              capacity - len(selected_first))
            if len(selected_first) + len(second) < capacity:
                selected_first = balanced(desired_first, capacity - len(second))
        nodes = [dict(center, level=0), *[dict(node, level=1) for node in selected_first],
                 *[dict(node, level=2) for node in second]]
        return nodes, self.links([node['id'] for node in nodes], relation, induced=True)

    def search(self, query, domain, source):
        return [dict(row) for row in self.db.execute(f'''
            SELECT {NODE_FIELDS} FROM (
                SELECT n.id,n.label,n.kind,n.domain,n.source,
                       lower(n.label)=lower(?) AS exact
                FROM nodes n LEFT JOIN chunks c ON c.node=n.id
                WHERE n.kind IN ('entity','chunk') AND n.mask & ? != 0
                  AND (?='all' OR n.domain=?) AND (?='' OR n.source=?)
                  AND (instr(lower(n.label),lower(?))>0 OR instr(lower(c.text),lower(?))>0)
            )
            ORDER BY exact DESC, kind='entity' DESC, length(label), id LIMIT 30
        ''', (query, self.mask, domain, domain, source, source, query, query))]

    def degree(self, node):
        return len({v if u == node else u for u, v, _ in self.links([node])})

    def excerpts(self, query, params):
        return [{'passage': row['chunk_id'], 'start': row['start_char'], 'end': row['end_char'],
                 'text': row['text'][row['start_char']:row['end_char']]}
                for row in self.db.execute(query, params)]

    def node_proof(self, node):
        kind, node_id = node['kind'], node['id']
        if kind == 'chunk':
            row = self.db.execute('SELECT id, text FROM chunks WHERE node=?', (node_id,)).fetchone()
            return [{'passage': row['id'], 'text': row['text']}] if row else []
        if kind == 'unit':
            return self.excerpts('''SELECT chunk_id,u.start_char,u.end_char,c.text FROM units u
                JOIN chunks c ON c.id=u.chunk_id WHERE u.id=?''', (node_id,))
        if kind == 'claim':
            return self.claims('node=?', (node_id,))
        return self.mentions('m.entity=?', (node_id,))

    def mentions(self, condition, params):
        return self.excerpts(f'''
            SELECT m.chunk_id,m.start_char,m.end_char,c.text FROM mentions m
            JOIN chunks c ON c.id=m.chunk_id WHERE {condition} ORDER BY m.chunk_id,m.start_char LIMIT 3
        ''', params)

    def claims(self, condition, params):
        return [dict(row) for row in self.db.execute(f'''
            SELECT chunk_id AS passage,start_char AS start,end_char AS end,evidence AS text,predicate
            FROM claims WHERE {condition} ORDER BY id LIMIT 3
        ''', params)]

    def edge_proof(self, u, v, kind, nodes):
        if kind == 'syntax':
            if self.variant == 'G5':
                return [dict(row) for row in self.db.execute('''
                    SELECT chunk_id AS passage,start_char AS start,end_char AS end,evidence AS text,
                           predicate,rule FROM g5.relations
                    WHERE (subject=? AND object=?) OR (subject=? AND object=?) ORDER BY id LIMIT 3
                ''', (u, v, v, u))]
            active = ' AND active=1' if self.variant in ('G2', 'G3', 'G4') else ''
            return self.claims('((subject=? AND object=?) OR (subject=? AND object=?))' + active, (u, v, v, u))
        if kind == 'mention':
            return self.mentions('m.entity=? AND c.node=?', (u, v))
        if kind == 'unit_mention':
            return self.mentions('m.entity=? AND m.unit=?', (u, v))
        return self.node_proof(next(node for node in nodes.values() if node['kind'] in ('unit', 'claim')
                                    and (kind == 'unit_in' or node['kind'] == 'claim')))


def balanced(nodes, limit):
    """Retain stable IDs and represent each node type before filling the quota."""
    groups = defaultdict(deque)
    for node in sorted(nodes, key=lambda item: item['id']):
        groups[node['kind']].append(node)
    selected = []
    while groups and len(selected) < limit:
        for kind in tuple(groups):
            selected.append(groups[kind].popleft())
            if not groups[kind]:
                del groups[kind]
            if len(selected) == limit:
                break
    return selected


def edge_payload(edges):
    return [dict(u=u, v=v, kind=kind) for u, v, kind in sorted(edges)]


def compare_samples(current, previous, center, limit, depth, kind, relation, nodes, edges):
    old_nodes, old_edges = previous.sample(center, limit, depth, kind, relation)
    current_ids = {node['id'] for node in nodes}
    old_ids = {node['id'] for node in old_nodes}
    # Compare membership in the variants, independently of the display quota.
    added_nodes = current_ids - previous.nodes(sorted(current_ids)).keys()
    absent_in_current = old_ids - current.nodes(sorted(old_ids)).keys()
    added_edges = edges - previous.links(sorted(current_ids), relation, induced=True)
    removed_edges = old_edges - current.links(sorted(old_ids), relation, induced=True)
    edge_endpoints = {node for u, v, _ in removed_edges for node in (u, v)}
    removed_ids = absent_in_current | (edge_endpoints - current_ids)
    return {
        'from': previous.variant, 'added_nodes': sorted(added_nodes), 'added_edges': edge_payload(added_edges),
        'removed_edges': edge_payload(removed_edges),
        'previous_nodes': [dict(node, removed=node['id'] in absent_in_current)
                           for node in old_nodes if node['id'] in removed_ids],
    }


def install_network_view(app, lab, enriched, comparison):
    @app.get('/api/overview/subgraph')
    def subgraph(graph: Variant = 'G5', domain: Domain = 'all', source: str = Query('', max_length=80),
                 seed: int | None = Query(None, ge=0), limit: int = 50,
                 depth: int = Query(2, ge=1, le=2), kind: NodeKind = 'all', relation: Relation = 'all',
                 compare: Variant | None = None):
        if limit not in (25, 50, 100, 200):
            raise HTTPException(422, 'Choisissez une limite de 25, 50, 100 ou 200 nœuds.')
        with open_graph(lab, enriched, comparison, graph, compare) as database:
            view = NetworkView(database, graph)
            center = view.seed(domain, source, seed)
            nodes, edges = view.sample(center, limit, depth, kind, relation)
            previous = NetworkView(database, compare) if compare and compare != graph else None
            difference = None
            if previous and center['id'] in previous.nodes([center['id']]):
                difference = compare_samples(view, previous, center, limit, depth, kind, relation, nodes, edges)
            documents = [dict(row) for row in database.execute(
                'SELECT DISTINCT domain,source FROM chunks ORDER BY domain,source')]
            return {'variant': graph, 'center': dict(center, degree=view.degree(center['id'])),
                    'nodes': nodes, 'edges': edge_payload(edges), 'documents': documents, 'changes': difference}

    @app.get('/api/overview/subgraph/search')
    def search(q: str = Query(min_length=1, max_length=120), graph: Variant = 'G5',
               domain: Domain = 'all', source: str = Query('', max_length=80)):
        query = q.strip()
        if not query:
            return []
        with open_graph(lab, enriched, comparison, graph) as database:
            return NetworkView(database, graph).search(query, domain, source)

    @app.get('/api/overview/subgraph/node')
    def node(id: int = Query(ge=0), graph: Variant = 'G5'):
        with open_graph(lab, enriched, comparison, graph) as database:
            view = NetworkView(database, graph)
            selected = view.nodes([id]).get(id)
            if selected is None:
                raise HTTPException(404, 'Nœud indisponible dans cette variante.')
            return dict(selected, degree=view.degree(id), proof=view.node_proof(selected))

    @app.get('/api/overview/subgraph/edge')
    def edge(u: int = Query(ge=0), v: int = Query(ge=0), kind: Relation = 'mention', graph: Variant = 'G5'):
        with open_graph(lab, enriched, comparison, graph) as database:
            view = NetworkView(database, graph)
            if (u, v, kind) not in view.links([u, v], kind, induced=True):
                raise HTTPException(404, 'Relation indisponible dans cette variante.')
            nodes = view.nodes([u, v])
            return {'kind': kind, 'endpoints': [dict(node, degree=view.degree(node['id'])) for node in nodes.values()],
                    'proof': view.edge_proof(u, v, kind, nodes)}
