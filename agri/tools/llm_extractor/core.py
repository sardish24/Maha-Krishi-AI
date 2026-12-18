"""LLM structured extraction: text of one source unit -> proposed observations.

Backends (configs/settings.yaml -> extractor.backend):
  ollama : the agent model served by Ollama (default)
  hf     : Hugging Face base model, optionally + LoRA adapter (used for the
           base-vs-adapter comparison and when the adapter is deployed)
The LLM only *proposes*; every proposal still has to pass the fixed-code
validation (grounding, units, ranges) in agri/core/observation.py.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from ... import config
from ...core.observation import Observation
from ...core.text import parse_number
from ...llm import client
from ...llm.prompts import extraction_messages

_HF_CACHE: dict = {}


def _parse(text: str) -> list[dict]:
    match = re.search(r"\{.*\}", text or "", re.S)
    if not match:
        return []
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []
    items = data.get("observations", []) if isinstance(data, dict) else []
    return [item for item in items if isinstance(item, dict)]


_VALUE_WITH_UNIT = re.compile(r"^\s*(-?\d[\d,]*(?:\.\d+)?)\s*([^\d\s.,].*)$")


def split_value_unit(item: dict) -> dict:
    """'62.30 lakh metric tons' -> value '62.30', unit 'lakh metric tons' (fixed code, not the model)."""
    value = str(item.get("value", ""))
    try:
        parse_number(value)
        return item          # already a plain number (or a missing marker)
    except ValueError:
        pass
    match = _VALUE_WITH_UNIT.match(value)
    if match:
        item = {**item, "value": match[1]}
        if not str(item.get("unit", "")).strip():
            item["unit"] = match[2].strip()
    return item


def _hf_model(adapter: bool):
    key = ("hf", adapter)
    if key in _HF_CACHE:
        return _HF_CACHE[key]
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    settings = config.settings()["extractor"]
    tokenizer = AutoTokenizer.from_pretrained(settings["hf_base_model"])
    model = AutoModelForCausalLM.from_pretrained(
        settings["hf_base_model"], dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
        device_map={"": 0} if torch.cuda.is_available() else None)  # whole model on the GPU (auto may offload to CPU)
    if adapter:
        from peft import PeftModel
        # Merging the LoRA weights into the base gives the same model and is ~2.5x faster to generate with.
        model = PeftModel.from_pretrained(model, adapter_location()).merge_and_unload()
    model.eval()
    _HF_CACHE[key] = (tokenizer, model)
    return tokenizer, model


def adapter_location() -> str:
    """Local adapter folder if present, otherwise the published Hugging Face repository."""
    settings = config.settings()["extractor"]
    local = config.ROOT / settings["adapter_path"]
    return str(local) if (local / "adapter_config.json").exists() else settings["adapter_repo"] or ""


def generate(messages: list[dict], backend: str | None = None, adapter: bool | None = None) -> tuple[str, str]:
    """Run the extraction model; returns (raw_text, model_label)."""
    settings = config.settings()["extractor"]
    backend = backend or settings["backend"]
    if backend == "ollama":
        model = client.chat_model(json_mode=True)
        response = model.invoke([(m["role"], m["content"]) for m in messages])
        return response.content, f"llm:{client.model_name()}"
    if backend == "hf":
        import torch
        use_adapter = bool(adapter_location()) if adapter is None else adapter
        if use_adapter and not adapter_location():
            raise ValueError("No LoRA adapter is configured (extractor.adapter_path / adapter_repo); "
                             "TODO(data): train one, or run without the adapter")
        tokenizer, model = _hf_model(use_adapter)
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(prompt, return_tensors="pt").to(model.device)
        with torch.no_grad():
            output = model.generate(**inputs, max_new_tokens=settings["max_new_tokens"], do_sample=False,
                                    pad_token_id=tokenizer.eos_token_id)
        text = tokenizer.decode(output[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)
        name = settings["hf_base_model"].split("/")[-1]
        return text, f"llm:{name}" + ("+adapter" if use_adapter else "")
    raise ValueError(f"Unknown extractor backend: {backend}")


def extract_unit(source_id: str, source_name: str, unit: dict, *, backend: str | None = None,
                 adapter: bool | None = None, context: str = "") -> tuple[list[Observation], dict]:
    """Ask the model for observations in one unit. Returns (observations, call_info)."""
    limit = config.settings()["extractor"]["max_page_chars"]
    text = unit["text"][:limit]
    started = time.perf_counter()
    raw, label = generate(extraction_messages(source_name, unit["locator"], text, context), backend, adapter)
    items = [split_value_unit(item) for item in _parse(raw)]
    observations = []
    for number, item in enumerate(items, 1):
        observations.append(Observation(
            source_id=source_id, variable=str(item.get("variable", "")).strip(),
            value_raw=str(item.get("value", "")).strip(), unit_raw=str(item.get("unit", "")).strip(),
            locator=f"{unit['locator']}/llm:{number}", unit_locator=unit["locator"],
            quote=str(item.get("quote", "")).strip(), crop=str(item.get("crop", "missing")),
            variety=str(item.get("variety", "missing")), location_raw=str(item.get("location", "missing")),
            period_raw=str(item.get("period", "missing")), page=unit.get("page"), method=label,
            qualifiers={"extraction": "llm"}))
    info = {"model": label, "proposed": len(items), "seconds": round(time.perf_counter() - started, 2),
            "unit": unit["locator"], "chars": len(text)}
    return observations, info
