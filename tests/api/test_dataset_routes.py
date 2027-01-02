"""Collection and question routes through FastAPI's test client (skipped without the extra)."""

from pathlib import Path

import pytest
import yaml

pytest.importorskip("fastapi")
pytest.importorskip("httpx2")
pytest.importorskip("multipart")

from fastapi.testclient import TestClient

from arag.api.app import create_app
from tests.api.helpers import add_benchmark_documents, fake_runner, make_project
from tests.retrievers.helpers import FakeEncoder, FakeScorer
from tests.test_datasets import pdf_bytes

META = {
    "doc_id": "fix_rev",
    "title": "Reversed fixture",
    "lang": "ar",
    "type": "guide",
    "publisher": "Test",
    "source": "https://example.com/fixture.pdf",
    "license": "CC BY 4.0",
    "date": "2026-01-31",
}


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    served = make_project(tmp_path)
    add_benchmark_documents(served, "fixture_ar")
    data = yaml.safe_load(served.read_text(encoding="utf-8"))
    data["quality"]["reversed_min_matches"] = 2  # fixture pages are a few lines long
    served.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return TestClient(create_app(served, FakeEncoder(), FakeScorer(), fake_runner()))


def _upload(client: TestClient, meta: dict[str, str], pdf: str = "fixture_reversed_ar.pdf") -> int:
    files = {"file": ("anything.pdf", pdf_bytes(pdf), "application/pdf")}
    return client.post("/collections/hr/documents", data=meta, files=files).status_code


def test_create_fill_ingest_inspect(client: TestClient) -> None:
    assert client.get("/collections").json() == []
    created = client.post("/collections", json={"collection_id": "hr", "title": "HR"})
    assert created.status_code == 201
    assert (
        client.post("/collections", json={"collection_id": "hr", "title": "HR"}).status_code == 409
    )

    assert _upload(client, META) == 201
    assert _upload(client, META) == 409  # same document id
    detail = client.get("/collections/hr").json()
    (doc,) = detail["documents"]
    assert doc["file"] == "fix_rev.pdf"  # named after the id, not the uploaded name
    assert (doc["url"], doc["license"], doc["date"]) == (META["source"], "CC BY 4.0", "2026-01-31")
    assert not detail["ingested"]

    ingest = client.post("/collections/hr/ingest", json={})
    assert ingest.status_code == 200
    result = ingest.json()
    assert result["documents"][0]["flag_counts"] == {"reversed": 2}
    pages = client.get("/collections/hr/documents/fix_rev/pages").json()["pages"]
    assert all("reversed" in p["flags"] for p in pages if p["text"].strip())
    chunks = client.get("/collections/hr/passages", params={"limit": 1}).json()
    assert chunks["total"] == result["passages"] and len(chunks["passages"]) == 1
    assert "reversed" in chunks["passages"][0]["flags"]


@pytest.mark.parametrize("missing", ["source", "license", "date"])
def test_upload_requires_provenance(client: TestClient, missing: str) -> None:
    client.post("/collections", json={"collection_id": "hr", "title": "HR"})
    meta = {k: v for k, v in META.items() if k != missing}
    assert _upload(client, meta) == 422


def test_upload_refuses_non_pdf_and_unknown_collection(client: TestClient) -> None:
    files = {"file": ("x.pdf", b"not a pdf", "application/pdf")}
    assert client.post("/collections/hr/documents", data=META, files=files).status_code == 404
    client.post("/collections", json={"collection_id": "hr", "title": "HR"})
    response = client.post("/collections/hr/documents", data=META, files=files)
    assert response.status_code == 422 and "PDF" in response.json()["detail"]
    traversal = {**META, "doc_id": "../../raw/x"}
    assert _upload(client, traversal) == 422


def test_collection_questions(client: TestClient) -> None:
    client.post("/collections", json={"collection_id": "hr", "title": "HR"})
    assert client.get("/collections/hr/questions").status_code == 409  # not ingested
    _upload(client, META)
    client.post("/collections/hr/ingest", json={})
    pid = client.get("/collections/hr/passages").json()["passages"][0]["passage_id"]
    body = {"question": "سؤال", "category": "simple_ar", "relevant": [pid]}
    saved = client.post("/collections/hr/questions", json=body)
    assert saved.status_code == 201 and saved.json()["qid"] == "q001"
    refused = client.post("/collections/hr/questions", json={**body, "relevant": ["nope"]})
    assert refused.status_code == 422
    assert isinstance(refused.json()["detail"], list)
    listed = client.get("/collections/hr/questions").json()
    assert [q["qid"] for q in listed["questions"]] == ["q001"]


def test_config_questions(client: TestClient) -> None:
    listed = client.get("/configs/test/questions").json()
    assert [q["qid"] for q in listed["questions"]] == ["t1", "t2", "t3"]
    body = {"qid": "t4", "question": "q", "category": "paraphrase", "relevant": ["p2"]}
    assert client.post("/configs/test/questions", json=body).status_code == 201
    assert client.post("/configs/test/questions", json=body).status_code == 422  # repeated
    assert client.get("/configs/missing/questions").status_code == 404


def test_benchmark_documents(client: TestClient) -> None:
    (doc,) = client.get("/configs/test/documents").json()
    assert doc["doc_id"] == "fixture_ar"
    base = "/configs/test/documents/fixture_ar"
    pages = client.get(f"{base}/pages").json()
    assert pages["doc_id"] == "fixture_ar" and pages["pages"][0]["number"] == 1
    # the test passages come from other documents
    assert client.get(f"{base}/passages").json()["total"] == 0
    pdf = client.get(f"{base}/pdf")
    assert pdf.content == pdf_bytes("fixture_ar.pdf")
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["content-disposition"].startswith("inline")  # shown, not downloaded
    for part in ("pages", "passages", "pdf"):
        assert client.get(f"/configs/test/documents/nope/{part}").status_code == 404
        assert client.get(f"/configs/nope/documents/fixture_ar/{part}").status_code == 404
    assert client.get("/configs/test/documents/..%2F..%2Fx/pdf").status_code == 404


def test_no_route_edits_or_deletes(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    methods = {m for ops in paths.values() for m in ops}
    assert methods <= {"get", "post"}  # questions are appended, never changed or removed
