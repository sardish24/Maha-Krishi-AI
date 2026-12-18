"""The evaluation harness end to end on one synthetic case, and the Hugging Face backend with fake libraries."""
import csv
import hashlib
import json
import sys
import types

import yaml

from agri import config
from agri.agents import query_agent
from agri.orchestrator.supervisor import ingest
from agri.tools.llm_extractor import core as extractor
from eval import run_eval


def test_run_eval_end_to_end(tmp_path, monkeypatch, inputs, capsys):
    raw = inputs["weather"].read_bytes()
    (tmp_path / "synthetic_weather.json").write_bytes(raw)
    cases_dir, results = tmp_path / "eval" / "cases", tmp_path / "eval" / "results"
    cases_dir.mkdir(parents=True)
    reference = {"variable": "rainfall", "location": "missing", "period": "2024-07-01", "value": "10.0", "unit": "mm"}
    (cases_dir / "web_api_cases.json").write_text(json.dumps([{
        "case_id": "W1", "agent": "web_api_agent", "source_group": "g", "source_id": "SY01",
        "input": "synthetic_weather.json", "sha256": hashlib.sha256(raw).hexdigest(),
        "scope": {"period": "2024-07-01"}, "references": [reference]}]), encoding="utf-8")
    (cases_dir / "spatial_cases.json").write_text(json.dumps([
        {"case_id": "S1", "agent": "spatial_agent", "source_group": "s", "input": "Old Alpha",
         "references": [{"lgd_code": 9001, "level": "district"}]},
        {"case_id": "S2", "agent": "spatial_agent", "source_group": "s", "input": "Nowhere",
         "references": [{"lgd_code": 9002, "level": "district"}]}]), encoding="utf-8")
    production = tmp_path / "production.sqlite"
    monkeypatch.setenv("AGRI_SANDBOX", str(tmp_path / "sandbox"))
    assert ingest(str(inputs["weather"]), source_id="SY01", db_path=production, logs_dir=tmp_path / "logs",
                  context={"location": "Synthetic Alpha"})["status"] == "complete"
    (tmp_path / "eval" / "adapter_comparison.csv").write_text(
        "mode,scope,f1,n_examples,train_heldout_file_overlap\nadapter,all,0.5,2,0\nbase,all,0.25,2,0\n", encoding="utf-8")
    monkeypatch.setitem(config.settings()["paths"], "database", str(production))
    monkeypatch.setattr(run_eval, "ROOT", tmp_path)
    monkeypatch.setattr(run_eval, "CASES", cases_dir)
    monkeypatch.setattr(run_eval, "RESULTS", results)
    monkeypatch.setattr(sys, "argv", ["run_eval.py", "--skip-llm"])
    run_eval.main()
    metrics = {(r["metric_id"], r["scope"]): r["value"]
               for r in csv.DictReader((tmp_path / "eval" / "phase3_metrics.csv").open(encoding="utf-8"))}
    assert metrics[("M3", "spatial_agent")] and metrics[("M18", "adapter")] == "0.25"
    assert metrics[("M4", "end_to_end")] == "1.0" and metrics[("M16", "end_to_end")] == "0.0"
    summary = json.loads((results / "summary.json").read_text(encoding="utf-8"))
    assert summary["cases"] == 3 and summary["error_categories"]["wrong or unresolved location"] >= 1

    # --queries-only rewrites just the query rows.
    (tmp_path / "db").mkdir()
    (tmp_path / "db" / "sample_queries.yaml").write_text(yaml.safe_dump(
        {"queries": [{"id": "Q1", "type": "t", "question": "?", "answer_must_contain": [10]}]}), encoding="utf-8")
    monkeypatch.setattr(query_agent, "ask", lambda question, db_path=None: {
        "status": "complete", "answer": "10 mm", "elapsed_seconds": 0.1, "trajectory": ["tool:run_sql"], "trace_file": "t"})
    monkeypatch.setattr(sys, "argv", ["run_eval.py", "--queries-only"])
    run_eval.main()
    assert "queries: 1/1" in capsys.readouterr().out


def test_run_eval_without_cases(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AGRI_SANDBOX", str(tmp_path))
    monkeypatch.setattr(run_eval, "CASES", tmp_path)
    monkeypatch.setattr(run_eval, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(sys, "argv", ["run_eval.py"])
    assert run_eval.main() is None and "TODO(data)" in capsys.readouterr().out


class Tensor(dict):
    def to(self, device):
        return self


def test_hugging_face_backend_loads_once_and_merges_the_adapter(monkeypatch):
    loads = []

    class Model:
        device = "cpu"
        eval = lambda self: None
        generate = lambda self, **kw: [[0, 0, 7]]
        merge_and_unload = lambda self: self

    class Tokenizer:
        eos_token_id = 0
        apply_chat_template = lambda self, messages, **kw: "prompt"
        __call__ = lambda self, prompt, return_tensors: Tensor(input_ids=types.SimpleNamespace(shape=(1, 2)))
        decode = lambda self, ids, skip_special_tokens: f"out{list(ids)}"

    class NoGrad:
        __enter__ = lambda self: None
        __exit__ = lambda self, *a: False

    torch = types.ModuleType("torch")
    torch.cuda, torch.float16, torch.float32 = types.SimpleNamespace(is_available=lambda: False), 16, 32
    torch.no_grad = NoGrad
    transformers = types.ModuleType("transformers")
    transformers.AutoTokenizer = types.SimpleNamespace(from_pretrained=lambda name: Tokenizer())
    transformers.AutoModelForCausalLM = types.SimpleNamespace(
        from_pretrained=lambda name, **kw: (loads.append(name), Model())[1])
    peft = types.ModuleType("peft")
    peft.PeftModel = types.SimpleNamespace(from_pretrained=lambda model, path: model)
    for name, module in (("torch", torch), ("transformers", transformers), ("peft", peft)):
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(extractor, "_HF_CACHE", {})
    monkeypatch.setattr(extractor, "adapter_location", lambda: "adapter")
    model = config.settings()["extractor"]["hf_base_model"].split("/")[-1]
    assert extractor.generate([], backend="hf") == ("out[7]", f"llm:{model}+adapter")
    extractor.generate([], backend="hf")
    assert extractor.generate([], backend="hf", adapter=False)[1] == f"llm:{model}" and len(loads) == 2
