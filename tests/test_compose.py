"""The Docker setup keeps the project's rules: local-only ports, read-only raw PDFs."""

from typing import Any

import yaml

from tests.conftest import PROJECT_ROOT


def _compose() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((PROJECT_ROOT / "compose.yaml").read_text("utf-8"))
    return data


def test_services_and_images() -> None:
    services = _compose()["services"]
    assert set(services) == {"qdrant", "api", "web"}
    assert services["api"]["build"]["dockerfile"] == "docker/api.Dockerfile"
    assert services["web"]["build"] == "./web"
    assert services["qdrant"]["image"].startswith("qdrant/qdrant:v")  # pinned, never latest


def test_ports_are_bound_to_localhost_only() -> None:
    for name, service in _compose()["services"].items():
        for port in service.get("ports", []):
            assert port.startswith("127.0.0.1:"), f"{name} exposes {port} beyond this machine"


def test_raw_pdfs_are_mounted_read_only() -> None:
    volumes = _compose()["services"]["api"]["volumes"]
    assert "./data/raw:/app/data/raw:ro" in volumes
    assert ".:/app" in volumes  # run.json records the host checkout's commit


def test_web_reaches_the_api_by_service_name_after_it_is_healthy() -> None:
    services = _compose()["services"]
    assert services["web"]["environment"]["ARAG_API_URL"] == "http://api:8000"
    assert services["web"]["depends_on"]["api"]["condition"] == "service_healthy"
    assert "--host" in services["api"]["command"] and "0.0.0.0" in services["api"]["command"]
