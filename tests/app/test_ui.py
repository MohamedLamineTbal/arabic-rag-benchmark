import pytest

from arag.app.logic import SearchService
from arag.config import Config
from arag.ingest.pipeline import passages_path
from arag.passages import write_passages
from tests.retrievers.helpers import FakeEncoder, corpus


def test_build_app(tmp_config: Config) -> None:
    gr = pytest.importorskip("gradio")
    from arag.app.ui import build_app

    write_passages(corpus(), passages_path(tmp_config))
    app = build_app(SearchService(tmp_config, encoder=FakeEncoder()))
    assert isinstance(app, gr.Blocks)
