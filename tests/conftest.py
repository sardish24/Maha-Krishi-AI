"""Shared fixtures. Every input is SYNTHETIC; tests never use the network or an LLM."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

# Must be set before any agri module reads the profile.
os.environ["AGRI_STATE_PROFILE"] = str(Path(__file__).parent / "fixtures" / "synthetic_state_profile.yaml")
os.environ.pop("AGRI_UI_LANG", None)

from agri.llm import client  # noqa: E402
from agri.orchestrator.supervisor import ingest  # noqa: E402
from agri.tools.llm_extractor import core as extractor  # noqa: E402
from tests.fixtures import make_synthetic  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def sandbox(tmp_path_factory):
    """Redirect downloads, manifest, logs and backups away from the real project files."""
    folder = tmp_path_factory.mktemp("sandbox")
    os.environ["AGRI_SANDBOX"] = str(folder)
    yield folder
    os.environ.pop("AGRI_SANDBOX", None)


@pytest.fixture(scope="session")
def inputs(tmp_path_factory) -> dict[str, Path]:
    return make_synthetic.build(tmp_path_factory.mktemp("inputs"))


class FakeReply:
    def __init__(self, content):
        self.content = content


class FakeMapper:
    """Stands in for the Ollama column-mapping model."""

    def invoke(self, messages):
        return FakeReply(json.dumps({"header_row": 1, "location_column": "A", "period_column": "B",
                                     "values": [{"column": "C", "variable": "net_area_sown", "unit": "ha"}]}))


def fake_generate(messages, backend=None, adapter=None):
    """Stands in for the extraction model: quotes real lines of the page it was given."""
    text = messages[1]["content"]
    items = []
    for line in text.splitlines():
        if "125 ha" in line:
            items.append({"location": "Synthetic Alpha", "period": "2023-24", "variable": "net_area_sown",
                          "value": "125", "unit": "ha", "quote": line})
        if "640 mm" in line:
            items.append({"location": "Synthetic Beta", "period": "2023-24", "variable": "rainfall",
                          "value": "999", "unit": "mm", "quote": line})      # invented number: must be rejected
    return json.dumps({"observations": items}), "llm:fake"


@pytest.fixture(scope="session")
def fake_llm():
    patch = pytest.MonkeyPatch()
    patch.setattr(client, "chat_model", lambda **kwargs: FakeMapper())
    patch.setattr(extractor, "generate", fake_generate)
    yield
    patch.undo()


@pytest.fixture(scope="session")
def built_db(tmp_path_factory, inputs, fake_llm):
    """A database built from the synthetic inputs through every agent."""
    folder = tmp_path_factory.mktemp("built")
    db_path, logs = folder / "test.sqlite", folder / "logs"
    plan = {"weather": "SY01", "xlsx": "EXT", "csv": "EXT", "english_pdf": "SY03"}
    results = {key: ingest(str(inputs[key]), source_id=sid, db_path=db_path, logs_dir=logs,
                           context={"location": "Synthetic Alpha"} if key == "weather" else None)
               for key, sid in plan.items()}
    return {"db": db_path, "logs": logs, "results": results, "inputs": inputs}
