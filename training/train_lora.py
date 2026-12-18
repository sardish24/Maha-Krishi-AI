"""LoRA fine-tuning of the extraction model (Qwen2.5-1.5B-Instruct, Apache-2.0).

  python training/train_lora.py            # trains, saves adapters/qwen2.5-1.5b-agri-lora
  python training/train_lora.py --epochs 1 # quicker run

Base model in bf16 (about 3 GB, fits a 6 GB laptop GPU), LoRA rank 16 on all
linear layers, loss only on the answer tokens. --quantize-4bit trains QLoRA
instead (bitsandbytes NF4); on our Windows machine its 4-bit kernel crashed
with 'CUDA illegal memory access', so bf16 LoRA is the default. Refuses to train if any training file
hash also appears in the held-out set. Writes training/results/train_summary.json.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import torch  # noqa: E402
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training  # noqa: E402
from transformers import (AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, Trainer,  # noqa: E402
                          TrainingArguments)

from agri import config  # noqa: E402
from agri.llm.prompts import extraction_messages, extraction_target  # noqa: E402
from training.examples import build  # noqa: E402


def encode(tokenizer, example, max_len, max_chars):
    source = config.sources()[example["source_id"]]["name"]
    messages = extraction_messages(source, example["locator"], example["text"][:max_chars], example["context"])
    prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    target = extraction_target(example["items"]) + tokenizer.eos_token
    prompt_ids = tokenizer(prompt, add_special_tokens=False)["input_ids"]
    target_ids = tokenizer(target, add_special_tokens=False)["input_ids"]
    ids = (prompt_ids + target_ids)[:max_len]
    labels = ([-100] * len(prompt_ids) + target_ids)[:max_len]
    return {"input_ids": ids, "labels": labels, "truncated": len(prompt_ids) + len(target_ids) > max_len}


class AnswerOnlyLossTrainer(Trainer):
    """Same loss as usual, but vocabulary logits are computed only at answer positions.

    Computing logits for every prompt token (151k-word vocabulary) needs ~1.8 GB for a
    3k-token example and ran a 6 GB GPU out of memory; prompt positions carry no loss anyway.
    """

    def compute_loss(self, model, inputs, return_outputs=False, **kwargs):
        labels = inputs["labels"]
        causal_lm = model.get_base_model()
        hidden = causal_lm.model(input_ids=inputs["input_ids"], attention_mask=inputs["attention_mask"]).last_hidden_state
        targets = labels[:, 1:]
        mask = targets != -100
        logits = causal_lm.lm_head(hidden[:, :-1][mask]).float()
        loss = torch.nn.functional.cross_entropy(logits, targets[mask])
        return (loss, None) if return_outputs else loss


class Collator:
    def __init__(self, pad_id):
        self.pad_id = pad_id

    def __call__(self, batch):
        width = max(len(b["input_ids"]) for b in batch)
        ids = [b["input_ids"] + [self.pad_id] * (width - len(b["input_ids"])) for b in batch]
        labels = [b["labels"] + [-100] * (width - len(b["labels"])) for b in batch]
        mask = [[1] * len(b["input_ids"]) + [0] * (width - len(b["input_ids"])) for b in batch]
        return {"input_ids": torch.tensor(ids), "labels": torch.tensor(labels), "attention_mask": torch.tensor(mask)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--epochs", type=float, default=3)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--rank", type=int, default=16)
    parser.add_argument("--max-len", type=int, default=2048)
    parser.add_argument("--quantize-4bit", action="store_true", help="QLoRA (bitsandbytes 4-bit base)")
    args = parser.parse_args()
    settings = config.settings()["extractor"]
    base, out_dir = settings["hf_base_model"], ROOT / settings["adapter_path"]

    train, heldout = build("train"), build("heldout")
    overlap = {e["sha256"] for e in train} & {e["sha256"] for e in heldout}
    if overlap:
        raise SystemExit(f"Refusing to train: {len(overlap)} held-out file(s) in the training set")

    tokenizer = AutoTokenizer.from_pretrained(base)
    encoded = [encode(tokenizer, e, args.max_len, settings["max_page_chars"]) for e in train]
    dropped = sum(e["truncated"] for e in encoded)
    encoded = [e for e in encoded if not e["truncated"]]  # never train on cut-off answers
    print(f"{len(encoded)} training examples ({dropped} dropped as too long), "
          f"max {max(len(e['input_ids']) for e in encoded)} tokens")

    if args.quantize_4bit:
        quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                                   bnb_4bit_compute_dtype=torch.bfloat16)
        model = AutoModelForCausalLM.from_pretrained(base, quantization_config=quant, device_map={"": 0},
                                                     dtype=torch.bfloat16)
        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
    else:
        model = AutoModelForCausalLM.from_pretrained(base, device_map={"": 0}, dtype=torch.bfloat16)
        model.gradient_checkpointing_enable()
        model.enable_input_require_grads()
    lora = LoraConfig(r=args.rank, lora_alpha=2 * args.rank, lora_dropout=0.05, bias="none", task_type="CAUSAL_LM",
                      target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])
    model = get_peft_model(model, lora)
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())
    print(f"trainable parameters: {trainable:,} of {total:,} ({100 * trainable / total:.2f}%)")

    training_args = TrainingArguments(
        output_dir=str(ROOT / "training" / "checkpoints"), num_train_epochs=args.epochs,
        per_device_train_batch_size=1, gradient_accumulation_steps=8, learning_rate=args.lr,
        lr_scheduler_type="cosine", warmup_steps=3, logging_steps=5, save_strategy="no",
        bf16=True, optim="paged_adamw_8bit" if args.quantize_4bit else "adamw_torch", report_to=[], seed=42,
        gradient_checkpointing=True)
    trainer = AnswerOnlyLossTrainer(model=model, args=training_args, train_dataset=[
        {"input_ids": e["input_ids"], "labels": e["labels"]} for e in encoded], data_collator=Collator(tokenizer.pad_token_id))
    started = time.time()
    trainer.train()
    minutes = round((time.time() - started) / 60, 1)
    out_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(out_dir)
    tokenizer.save_pretrained(out_dir)

    summary = {"base_model": base, "base_license": "Apache-2.0", "method": "QLoRA (4-bit NF4 base)" if args.quantize_4bit else "LoRA (bf16 base)",
               "lora": {"rank": args.rank, "alpha": 2 * args.rank, "dropout": 0.05, "targets": lora.target_modules and sorted(lora.target_modules)},
               "epochs": args.epochs, "learning_rate": args.lr, "effective_batch": 8, "max_len": args.max_len,
               "train_examples": len(encoded), "dropped_too_long": dropped, "train_values": sum(len(e["items"]) for e in train),
               "train_groups": {g: sum(1 for e in train if e["group"] == g) for g in sorted({e["group"] for e in train})},
               "train_files": sorted({(e["file"], e["sha256"]) for e in train}),
               "heldout_file_overlap": 0, "trainable_parameters": trainable, "minutes": minutes,
               "gpu": torch.cuda.get_device_name(0),
               "loss_log": [{"step": h["step"], "loss": h["loss"]} for h in trainer.state.log_history if "loss" in h]}
    results = ROOT / "training" / "results"
    results.mkdir(parents=True, exist_ok=True)
    (results / "train_summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(f"Adapter saved to {out_dir} after {minutes} min; final loss {summary['loss_log'][-1]['loss'] if summary['loss_log'] else 'n/a'}")


if __name__ == "__main__":
    main()
