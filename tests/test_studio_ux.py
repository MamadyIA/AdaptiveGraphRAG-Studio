"""Regression coverage for navigation, offline assets and G5 publication."""
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
import pytest

from dashboard_app.server import create_app
from eval_app.server import create_app as create_eval
from live_app.server import create_app as create_live
from rag_engine.resources import ResourceStore

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def store():
    return ResourceStore(os.environ["STUDIO_RESOURCES"])


@pytest.fixture(scope="module")
def scientific(store):
    with TestClient(create_app(store=store, testing=True)) as client:
        yield client


class StudioMarkup(HTMLParser):
    def __init__(self, markup):
        super().__init__()
        self.links = {}
        self.assets = set()
        self.ids = set()
        self.active = []
        self.feed(markup)

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if "id" in data:
            self.ids.add(data["id"])
        if tag == "a" and "data-destination" in data:
            self.links[data["data-destination"]] = data["href"]
            if data.get("aria-current") == "page":
                self.active.append(data["data-destination"])
        if tag == "script" and "src" in data:
            self.assets.add(data["src"])
        if tag == "link" and data.get("rel") == "stylesheet":
            self.assets.add(data["href"])


def test_shared_navigation_and_local_assets(scientific):
    home = StudioMarkup(scientific.get("/").text)
    assert home.active == ["overview"]
    assert {"playground", "explorer", "topology", "report", "g5", "audit", "live-guide"} <= home.links.keys()
    assets = {"/studio/data.js"}
    for key, href in home.links.items():
        parsed = urlsplit(href)
        assert not parsed.netloc and parsed.path.startswith("/")
        response = scientific.get(href)
        assert response.status_code == 200, (key, href)
        markup = StudioMarkup(response.text)
        assert markup.links == home.links
        if parsed.fragment:
            assert parsed.fragment in markup.ids
        else:
            assert markup.active == [key]
        assets.update(markup.assets)
    for href in assets:
        assert href.startswith("/") and not href.startswith("//")
        response = scientific.get(href)
        assert response.status_code == 200, href
        assert response.headers["x-content-type-options"] == "nosniff"
    assert scientific.get("/openapi.json").status_code == 200


def test_catalog_and_frozen_degrees(scientific):
    assert scientific.get("/api/studio/catalog").json() == {
        "documents": 21, "domains": 2, "graphs_present": 6, "graphs_expected": 6,
    }
    path = "/api/network-analysis/degrees"
    result = scientific.get(path, params={"layer": "mentions", "domain": "medical"}).json()
    assert result["points"][0]["degree"] == 1 and result["points"][0]["ccdf"] == 1
    assert scientific.get(path, params={"layer": "unknown"}).status_code == 422


def test_g5_aggregates_match_published_data_and_g1_control(scientific, store):
    public = scientific.get("/api/graph-lab/g5/summary")
    assert public.status_code == 200
    frozen = json.loads((ROOT / "data/graph_lab_spacy_v1/summary.json").read_text(encoding="utf-8"))
    data = public.json()
    assert data["retrieval"] == frozen["retrieval"]
    assert data["new_relations"] == frozen["new_relations"]
    assert not any(uid in public.text for uid in store.reserved_uids)
    assert not {"uid", "mapping", "selected", "private"} & set(data)
    reference = scientific.get("/api/graph-lab/summary").json()["retrieval"]
    for row in data["retrieval"]:
        if row["variant"] == "G1":
            matched = next(item for item in reference
                           if (item["variant"], item["domain"], item["label"]) == ("G1", row["domain"], row["label"]))
            assert all(matched[key] == pytest.approx(row[key]) for key in ("overlap", "source_hit", "mrr"))


def test_g5_relation_filters_and_pagination(scientific):
    first = scientific.get("/graph-lab-spacy", params={"domain": "medical", "sort": "predicate"})
    second = scientific.get("/graph-lab-spacy", params={"domain": "medical", "sort": "predicate", "page": 2})
    assert first.status_code == second.status_code == 200
    assert first.text.count("<blockquote>") == second.text.count("<blockquote>") == 25
    assert re.findall(r"<blockquote>(.*?)</blockquote>", first.text) != re.findall(r"<blockquote>(.*?)</blockquote>", second.text)
    for text in (first.text, second.text):
        assert "domaine=medical" in text and "domaine=novel" not in text
        assert "Relation candidate" in text
    empty = scientific.get("/graph-lab-spacy", params={"q": "<script>zzz</script>"})
    assert "Aucune relation" in empty.text and "&lt;script&gt;zzz&lt;/script&gt;" in empty.text
    assert scientific.get("/graph-lab-spacy", params={"page": 0}).status_code == 422


def test_service_isolation(store, scientific, tmp_path):
    isolated = ("/studio/shell.js", "/graph-lab-spacy", "/api/graph-lab/g5/summary", "/studio/diagnostic",
                "/api/graph-lab/export/retrieval.csv", "/api/graph-lab/export/topology.csv", "/api/dashboard/home")
    with TestClient(create_eval(store=store, db_path=tmp_path / "eval.sqlite", testing=True)) as evaluator:
        for path in isolated:
            assert evaluator.get(path).status_code == 404
    with TestClient(create_live(testing=True)) as live:
        assert live.get("/studio/shell.js").status_code == 200
        for path in isolated[1:]:
            assert live.get(path).status_code == 404
        assert set(StudioMarkup(live.get("/").text).links) == {"live", "docs"}
    for path in ("/api/cases/next", "/api/export/json", "/api/live/ready", "/graph-lab/g5/retrieval_private.json"):
        assert scientific.get(path).status_code == 404


@pytest.mark.parametrize('parameters', [{}, {'domain':'medical', 'label':'fact_retrieval'}])
def test_home_uses_frozen_scope_without_bootstrap(scientific, parameters, monkeypatch):
    from dashboard_app import analytics

    archived = scientific.get('/api/dashboard/scope', params=parameters).json()
    def bootstrap_forbidden(*args, **kwargs):
        pytest.fail('The overview does not need bootstrap intervals')
    monkeypatch.setattr(analytics.np.random, 'default_rng', bootstrap_forbidden)
    response = scientific.get('/api/dashboard/home', params=parameters)
    assert response.status_code == 200
    home = response.json()
    assert home['scope'] == archived['scope'] and home['systems'] == archived['systems']
    assert home['catalog']['documents'] == 21
    assert home['classification'] == scientific.get('/api/dashboard/overview').json()['classification']


def test_exports_are_aggregate_only(scientific, store):
    for name in ('retrieval.csv','topology.csv'):
        response = scientific.get('/api/graph-lab/export/' + name)
        assert response.status_code == 200
        assert not any(key in response.text for key in store.reserved_uids)
        assert not set(response.text.splitlines()[0].split(',')) & {
            'uid','qid','chunk_id','question','reference_answer','mapping','selected','evidence',
        }
