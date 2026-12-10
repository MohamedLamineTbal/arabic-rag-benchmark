import pytest

from arag.app.logic import SearchService
from arag.config import Config
from arag.ingest.pipeline import passages_path
from arag.passages import write_passages
from tests.retrievers.helpers import FakeEncoder, FakeScorer, corpus


def test_build_app(tmp_config: Config) -> None:
    gr = pytest.importorskip("gradio")
    from arag.app.ui import build_app

    write_passages(corpus(), passages_path(tmp_config))
    app = build_app(SearchService(tmp_config, encoder=FakeEncoder(), scorer=FakeScorer()))
    assert isinstance(app, gr.Blocks)


def test_build_app_needs_app_section(tmp_config: Config) -> None:
    pytest.importorskip("gradio")
    from arag.app.ui import build_app

    write_passages(corpus(), passages_path(tmp_config))
    cfg = tmp_config.model_copy(update={"app": None})
    with pytest.raises(ValueError, match="app"):
        build_app(SearchService(cfg, encoder=FakeEncoder(), scorer=FakeScorer()))
