"""M18: base model vs LoRA adapter on the SAME held-out examples.

  python eval/adapter_eval.py            # both models, all held-out examples
  python eval/adapter_eval.py --limit 10 # quick check

Same prompt, same decoding (greedy), same validation as the live system:
proposals go through agri.core.observation.validate (grounding, units, ranges)
before scoring with the field-match rule in eval/scoring.py.
Writes eval/adapter_comparison.csv and eval/results/adapter_predictions.jsonl.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import torch  # noqa: E402

from agri import config  # noqa: E402
from agri.core.observation import Observation, ValidationError, validate  # noqa: E402
from agri.llm.prompts import extraction_messages  # noqa: E402
from agri.storage import db  # noqa: E402
from agri.tools.llm_extractor.core import _parse  # noqa: E402
from agri.tools.location_resolver.core import LocationResolver  # noqa: E402
from eval.scoring import match, prf  # noqa: E402
from training.examples import build  # noqa: E402


def load_models():
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    settings = config.settings()["extractor"]
    tokenizer = AutoTokenizer.from_pretrained(settings["hf_base_model"])
    base = AutoModelForCausalLM.from_pretrained(settings["hf_base_model"], dtype=torch.float16, device_map={"": 0})
    from agri.tools.llm_extractor.core import adapter_location
    model = PeftModel.from_pretrained(base, adapter_location())
    model.eval()
    return tokenizer, model


def generate_batch(tokenizer, model, batch_messages, use_adapter: bool, max_new_tokens: int) -> list[str]:
    """Greedy decoding for several prompts at once (left padding); same output as one-by-one decoding."""
    prompts = [tokenizer.apply_chat_template(m, tokenize=False, add_generation_prompt=True) for m in batch_messages]
    tokenizer.padding_side = "left"
    inputs = tokenizer(prompts, return_tensors="pt", padding=True).to(model.device)
    kwargs = dict(max_new_tokens=max_new_tokens, do_sample=False, pad_token_id=tokenizer.pad_token_id)
    with torch.no_grad():
        if use_adapter:
            out = model.generate(**inputs, **kwargs)
        else:
            with model.disable_adapter():
                out = model.generate(**inputs, **kwargs)
    return [tokenizer.decode(row[inputs["input_ids"].shape[1]:], skip_special_tokens=True) for row in out]


def validated(example, items) -> tuple[list[dict], int]:
    """Keep proposals that pass the live validation rules; return (kept, rejected_count)."""
    kept, rejected = [], 0
    for item in items:
        obs = Observation(source_id=example["source_id"], variable=str(item.get("variable", "")),
                          value_raw=str(item.get("value", "")), unit_raw=str(item.get("unit", "")),
                          locator=example["locator"], quote=str(item.get("quote", "")),
                          crop=str(item.get("crop", "missing")), variety=str(item.get("variety", "missing")),
                          location_raw=str(item.get("location", "missing")), period_raw=str(item.get("period", "missing")))
        try:
            validate(obs, example["text"])
            kept.append(item)
        except ValidationError:
            rejected += 1
    return kept, rejected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--max-new-tokens", type=int, default=1024)
    args = parser.parse_args()
    settings = config.settings()["extractor"]
    examples = build("heldout")
    train_hashes = {e["sha256"] for e in build("train")}
    overlap = len({e["sha256"] for e in examples} & train_hashes)
    if args.limit:
        examples = examples[: args.limit]
    resolver = LocationResolver(db.connect(None, read_only=True))
    resolve = lambda name: resolver.resolve(name or "missing")["location_id"]  # noqa: E731
    tokenizer, model = load_models()

    rows, out_path = [], ROOT / "eval" / "results" / "adapter_predictions.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    totals = {}
    batch_size = args.batch
    with out_path.open("w", encoding="utf-8") as handle:
        for start in range(0, len(examples), batch_size):
            batch = examples[start:start + batch_size]
            messages = [extraction_messages(config.sources()[e["source_id"]]["name"], e["locator"],
                                            e["text"][:settings["max_page_chars"]], e["context"]) for e in batch]
            for mode in ("base", "adapter"):
                started = time.perf_counter()
                outputs = generate_batch(tokenizer, model, messages, mode == "adapter", args.max_new_tokens)
                seconds = (time.perf_counter() - started) / len(batch)
                for example, raw in zip(batch, outputs):
                    proposed = _parse(raw)
                    kept, rejected = validated(example, proposed)
                    scored = match(example["items"], kept, resolve)
                    t = totals.setdefault((mode, example["group"]), {"tp": 0, "fp": 0, "fn": 0, "n": 0, "seconds": 0.0,
                                                                     "proposed": 0, "rejected": 0, "parse_fail": 0})
                    t["tp"] += scored["tp"]; t["fp"] += scored["fp"]; t["fn"] += scored["fn"]  # noqa: E702
                    t["n"] += 1; t["seconds"] += seconds; t["proposed"] += len(proposed)  # noqa: E702
                    t["rejected"] += rejected
                    t["parse_fail"] += int(bool(raw.strip()) and not proposed and '"observations"' not in raw)
                    handle.write(json.dumps({"id": example["id"], "group": example["group"], "mode": mode,
                                             "tp": scored["tp"], "fp": scored["fp"], "fn": scored["fn"],
                                             "rejected_by_validation": rejected, "seconds": round(seconds, 2),
                                             "raw_output": raw[:4000]}, ensure_ascii=False) + "\n")
            handle.flush()
            done = min(start + batch_size, len(examples))
            print(f"[{done}/{len(examples)}] " + " | ".join(
                f"{m}: tp={sum(v['tp'] for (mm, _), v in totals.items() if mm == m)} "
                f"fp={sum(v['fp'] for (mm, _), v in totals.items() if mm == m)} "
                f"fn={sum(v['fn'] for (mm, _), v in totals.items() if mm == m)}" for m in ("base", "adapter")), flush=True)

    groups = sorted({g for _, g in totals})
    for mode in ("base", "adapter"):
        for group in groups + ["all"]:
            parts = [v for (m, g), v in totals.items() if m == mode and (group == "all" or g == group)]
            agg = {k: sum(p[k] for p in parts) for k in ("tp", "fp", "fn", "n", "seconds", "proposed", "rejected", "parse_fail")}
            scores = prf(agg["tp"], agg["fp"], agg["fn"])
            rows.append({"model": f"{settings['hf_base_model']}" + (" + LoRA adapter" if mode == "adapter" else " (base)"),
                         "mode": mode, "scope": group, "n_examples": agg["n"], "tp": agg["tp"], "fp": agg["fp"],
                         "fn": agg["fn"], "precision": scores["precision"], "recall": scores["recall"], "f1": scores["f1"],
                         "rejected_by_validation": agg["rejected"], "unparseable_outputs": agg["parse_fail"],
                         "seconds_per_example": round(agg["seconds"] / max(agg["n"], 1), 2),
                         "train_heldout_file_overlap": overlap})
    with (ROOT / "eval" / "adapter_comparison.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        if row["scope"] == "all":
            print(f"{row['mode']:8} F1={row['f1'] or 0:.3f} P={row['precision'] or 0:.3f} R={row['recall'] or 0:.3f} "
                  f"n={row['n_examples']} {row['seconds_per_example']}s/example overlap={overlap}")


if __name__ == "__main__":
    main()
