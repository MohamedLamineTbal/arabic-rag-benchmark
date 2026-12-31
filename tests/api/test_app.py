"""HTTP routes, through FastAPI's test client (skipped without the `api` extra)."""

import time
from pathlib import Path

import pytest
import yaml

pytest.importorskip("fastapi")
pytest.importorskip("httpx2")

from fastapi.testclient import TestClient

from arag.api.app import create_app
from arag.config import load_config
from tests.api.helpers import fake_runner, make_project
from tests.generate.helpers import FakeGenerator
from tests.retrievers.helpers import FakeEncoder, FakeScorer


@pytest.fixture
def served(tmp_path: Path) -> Path:
    return make_project(tmp_path)


@pytest.fixture
def client(served: Path) -> TestClient:
    return TestClient(create_app(served, FakeEncoder(), FakeScorer(), fake_runner()))


def test_server_start_loads_the_search_models(served: Path) -> None:
    with TestClient(create_app(served, FakeEncoder(), FakeScorer(), fake_runner())) as client:
        deadline = time.monotonic() + 30
        while client.get("/health").json()["search"] == "loading":
            assert time.monotonic() < deadline, "warm-up did not finish"
            time.sleep(0.05)
        assert client.get("/health").json()["search"] == "ready"


def test_warm_up_can_be_turned_off(served: Path) -> None:
    data = yaml.safe_load(served.read_text(encoding="utf-8"))
    data["api"]["warm_up"] = False
    served.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    with TestClient(create_app(served, FakeEncoder(), FakeScorer(), fake_runner())) as client:
        assert client.get("/health").json()["search"] == "idle"


def test_health_and_docs(client: TestClient) -> None:
    health = client.get("/health").json()
    assert health["status"] == "ok" and health["config"] == "test"
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert {
        "/health",
        "/configs",
        "/configs/{name}",
        "/search",
        "/ask",
        "/runs",
        "/runs/{run_id}",
        "/runs/{run_id}/queries",
        "/runs/{run_id}/failures",
        "/compare",
        "/evaluations",
        "/evaluations/{job_id}",
    } <= set(paths)


def test_write_routes(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    writes = {p for p, ops in paths.items() if set(ops) & {"post", "put", "patch", "delete"}}
    question_writes = {p for p in writes if p.endswith("/questions")}
    assert question_writes == {
        "/collections/{collection_id}/questions",
        "/configs/{name}/questions",
    }
    assert writes - question_writes == {
        "/search",
        "/ask",
        "/evaluations",
        "/collections",
        "/collections/{collection_id}/documents",
        "/collections/{collection_id}/ingest",
        "/configs",  # writes configs only (decision 019)
    }


def test_configs(client: TestClient) -> None:
    (config,) = client.get("/configs").json()
    assert config["name"] == "test" and config["served"] and config["ingested"]
    assert [s["name"] for s in config["systems"]] == ["bm25", "dense", "hybrid", "hybrid_rerank"]


def test_search(client: TestClient) -> None:
    response = client.post("/search", json={"query": "إجازة سنوية", "systems": ["dense"], "k": 2})
    assert response.status_code == 200
    hits = response.json()["results"]["dense"]
    assert len(hits) == 2
    assert set(hits[0]["passage"]) >= {"text", "page_start", "page_end", "lang", "flags"}


def test_search_and_ask_pass_the_category_on(tmp_path: Path) -> None:
    served = make_project(tmp_path, generation=True)
    app = create_app(served, FakeEncoder(), FakeScorer(), fake_runner(), FakeGenerator())
    client = TestClient(app)
    body = {"query": "annual leave days", "category": "ar_to_en"}
    assert client.post("/search", json=body).json()["searched_lang"] == "en"
    assert client.post("/ask", json=body).json()["searched_lang"] == "en"


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"query": "x", "config": "../../etc/passwd"}, 422),  # not a config name
        ({"query": "x", "config": "missing"}, 404),
        ({"query": "x", "systems": ["nope"]}, 422),
        ({"query": "x", "k": 100_000}, 422),
        ({"query": ""}, 422),
        ({"query": "x", "path": "/tmp"}, 422),  # unknown fields are refused
        ({"query": "x", "category": "nope"}, 422),
    ],
)
def test_search_errors(client: TestClient, body: dict[str, object], status: int) -> None:
    response = client.post("/search", json=body)
    assert response.status_code == status
    assert "detail" in response.json()


def test_search_unknown_config_not_ingested(tmp_path: Path) -> None:
    served = make_project(tmp_path, ingest=False)
    client = TestClient(create_app(served, FakeEncoder(), FakeScorer(), fake_runner()))
    assert client.post("/search", json={"query": "x"}).status_code == 409


def test_error_replies_hide_the_server_folders(served: Path) -> None:
    app = create_app(served, FakeEncoder(), FakeScorer(), fake_runner())
    missing = served.parent.parent / "data" / "x.jsonl"  # served is configs/test.yaml

    def fail() -> None:
        raise ValueError(f"{missing} is invalid")

    app.add_api_route("/fail", fail)
    response = TestClient(app).get("/fail")
    assert response.status_code == 422
    assert response.json() == {"detail": "data/x.jsonl is invalid"}


def test_evaluate_then_read_the_run(client: TestClient) -> None:
    started = client.post("/evaluations", json={"name": "api"})
    assert started.status_code == 202
    job_id = started.json()["job_id"]
    job = None
    for _ in range(600):
        job = client.get(f"/evaluations/{job_id}").json()
        if job["status"] != "running":
            break
        time.sleep(0.05)
    assert job is not None and job["status"] == "succeeded", job
    run_id = job["run_id"]
    assert [j["job_id"] for j in client.get("/evaluations").json()] == [job_id]

    assert [r["run_id"] for r in client.get("/runs").json()] == [run_id]
    detail = client.get(f"/runs/{run_id}").json()
    assert detail["metrics"]["n_questions"] == 3
    rows = client.get(f"/runs/{run_id}/queries", params={"system": "bm25"}).json()["rows"]
    assert [r["qid"] for r in rows] == ["t1", "t2", "t3"]
    assert "failures_md" in client.get(f"/runs/{run_id}/failures").json()
    pair = {"a": run_id, "b": run_id, "system_a": "bm25", "system_b": "dense", "metric": "recall@5"}
    compared = client.get("/compare", params=pair).json()
    assert compared["paired"] and compared["overall"]["n"] == 2
    assert client.get("/compare", params={**pair, "metric": "nope@1"}).status_code == 422
    assert client.get("/compare", params={**pair, "b": "missing"}).status_code == 404


def test_unknown_run_and_job(client: TestClient) -> None:
    assert client.get("/runs/nope").status_code == 404
    assert client.get("/runs/..%2F..%2Fetc/queries").status_code == 404
    assert client.get("/evaluations/job-9999").status_code == 404
    assert client.post("/evaluations", json={"name": "a/b"}).status_code == 422


def test_cors_allows_configured_origins_only(client: TestClient, served: Path) -> None:
    allowed = load_config(served).api.cors_origins[0]  # type: ignore[union-attr]
    ok = client.options(
        "/search", headers={"Origin": allowed, "Access-Control-Request-Method": "POST"}
    )
    assert ok.headers.get("access-control-allow-origin") == allowed
    other = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_create_app_needs_api_section(served: Path) -> None:
    data = yaml.safe_load(served.read_text(encoding="utf-8"))
    del data["api"]
    served.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ValueError, match="api"):
        create_app(served)


def test_save_a_config_from_the_lab_then_evaluate_it(client: TestClient, served: Path) -> None:
    detail = client.get("/configs/test").json()
    assert detail["baseline"] == "bm25" and detail["dense_models"][0]["key"] == "default"
    bm25 = {"name": "bm25", "retriever": "bm25"}
    raw = {"name": "bm25_raw", "retriever": "bm25", "normalization": {"alef": False}}
    draft = {"name": "lab1", "base": "test", "systems": [bm25, raw], "baseline": "bm25"}
    saved = client.post("/configs", json=draft)
    assert saved.status_code == 201, saved.json()
    assert saved.json()["info"]["systems"][1]["name"] == "bm25_raw"
    assert client.post("/configs", json=draft).status_code == 409
    assert (
        client.post("/configs", json={**draft, "name": "x", "baseline": "nope"}).status_code == 422
    )
    assert client.post("/configs", json={**draft, "name": "x", "paths": {}}).status_code == 422

    job = client.post("/evaluations", json={"config": "lab1", "name": "lab"}).json()
    for _ in range(600):
        job = client.get(f"/evaluations/{job['job_id']}").json()
        if job["status"] != "running":
            break
        time.sleep(0.05)
    assert job["status"] == "succeeded" and job["stage"] == "finished", job


def test_config_detail_unknown(client: TestClient) -> None:
    assert client.get("/configs/nope").status_code == 404


def test_ask(tmp_path: Path) -> None:
    served = make_project(tmp_path, generation=True)
    app = create_app(served, FakeEncoder(), FakeScorer(), fake_runner(), FakeGenerator())
    client = TestClient(app)
    body = client.post("/ask", json={"query": "annual leave days", "system": "bm25"}).json()
    assert body["system"] == "bm25"
    assert body["answer"]["abstained"] is False
    assert body["answer"]["claims"][0]["citations"] == ["p3"]
    assert body["answer"]["context"] == [h["passage"]["passage_id"] for h in body["passages"]]
    assert client.post("/ask", json={"query": "x", "system": "nope"}).status_code == 422
    assert client.post("/ask", json={"query": ""}).status_code == 422


def test_ask_needs_a_generation_section(client: TestClient) -> None:
    assert client.post("/ask", json={"query": "annual leave"}).status_code == 409


def test_ask_without_key_or_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    served = make_project(tmp_path, generation=True)
    client = TestClient(create_app(served, FakeEncoder(), FakeScorer()))
    response = client.post("/ask", json={"query": "annual leave days", "system": "bm25"})
    assert response.status_code == 503 and response.json()["detail"]
