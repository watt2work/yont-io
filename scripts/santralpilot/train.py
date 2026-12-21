"""Offline Unsloth text LoRA. Train only the assistant's tool call or final answer."""

import argparse
import hashlib
import json
import os
import random
import time
from importlib.metadata import version
from pathlib import Path

for flag in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE", "UNSLOTH_DISABLE_STATISTICS"):
    os.environ[flag] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"

from unsloth import FastLanguageModel  # noqa: E402, I001 - install Unsloth patches before torch
import torch  # noqa: E402
from safetensors.torch import load_file  # noqa: E402


def digest(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("data", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--steps", type=int, default=20)
    parser.add_argument("--four-bit", action="store_true")
    args = parser.parse_args()
    if args.out.exists() or args.steps < 1:
        raise ValueError("Choose a new output directory and positive step count")
    base = args.base.resolve()
    source = json.loads((base / "source-manifest.json").read_text())
    if not any(name.endswith(".safetensors") for name in source["files"]):
        raise ValueError("Verified safetensors weights are required for training")
    for name, expected in source["files"].items():
        file = base / name
        if file.stat().st_size != expected["bytes"] or digest(file) != expected["sha256"]:
            raise ValueError("Model file changed since the pinned publisher check: " + name)
    data_sha = digest(args.data)
    dataset = json.loads((args.data.parent / "dataset.json").read_text())
    if data_sha != dataset["files"].get(args.data.name) or args.data.name != "train.jsonl":
        raise ValueError("Expected the frozen train partition")
    rows = [json.loads(line) for line in args.data.read_text().splitlines()]
    random.seed(3407)
    torch.manual_seed(3407)
    model, processor = FastLanguageModel.from_pretrained(
        model_name=str(base),
        max_seq_length=2048,
        dtype=torch.bfloat16,
        load_in_4bit=args.four_bit,
        load_in_16bit=not args.four_bit,
        full_finetuning=False,
        trust_remote_code=False,
        local_files_only=True,
    )
    tokenizer = getattr(processor, "tokenizer", processor)
    model = FastLanguageModel.get_peft_model(
        model,
        r=16,
        lora_alpha=32,
        lora_dropout=0,
        bias="none",
        target_modules=r".*\.layers\.\d+\.(?:self_attn\.(?:q_proj|k_proj|v_proj|o_proj)|mlp\.(?:up_proj|gate_proj|down_proj))$",
        use_gradient_checkpointing="unsloth",
        random_state=3407,
        max_seq_length=2048,
    )
    model.train()

    def tokens(messages, tools, prompt):
        rendered = tokenizer.apply_chat_template(
            messages, tools=tools, tokenize=False, add_generation_prompt=prompt, enable_thinking=False
        )
        return tokenizer.encode(rendered, add_special_tokens=False)

    examples = []
    for row in rows:
        for turn in (2, 4):
            prompt = tokens(row["messages"][:turn], row["tools"], True)
            full = tokens(row["messages"][: turn + 1], row["tools"], False)
            cut = next(
                (i for i, (a, b) in enumerate(zip(prompt, full, strict=False)) if a != b),
                min(len(prompt), len(full)),
            )
            if cut < len(prompt) - 24 or not 0 < len(full) - cut or len(full) > 2048:
                raise ValueError(
                    f"Unexpected chat template boundary for {row['id']}: {cut}/{len(prompt)}/{len(full)}"
                )
            examples.append((full, [-100] * cut + full[cut:]))
    random.Random(3407).shuffle(examples)
    params = [p for p in model.parameters() if p.requires_grad]
    before = {
        name: weight.detach().clone().cpu()
        for name, weight in model.named_parameters()
        if weight.requires_grad
    }
    optimizer = torch.optim.AdamW(params, lr=1e-4)
    losses = []
    start = time.monotonic()
    for i in range(args.steps):
        ids, labels = examples[i % len(examples)]
        optimizer.zero_grad(set_to_none=True)
        x = torch.tensor([ids], device="cuda")
        with torch.autocast("cuda", dtype=torch.bfloat16):
            loss = model(
                input_ids=x,
                attention_mask=torch.ones_like(x),
                labels=torch.tensor([labels], device="cuda"),
                use_cache=False,
            ).loss
        if not torch.isfinite(loss):
            raise RuntimeError("Nonfinite training loss")
        loss.backward()
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        optimizer.step()
        losses.append(float(loss.detach()))
        print(f"step {i + 1}/{args.steps} loss={losses[-1]:.4f}", flush=True)
    changed = sum(
        not torch.equal(before[name], weight.detach().cpu())
        for name, weight in model.named_parameters()
        if weight.requires_grad
    )
    if not changed:
        raise RuntimeError("No adapter tensor changed")
    args.out.mkdir(parents=True)
    model.save_pretrained(str(args.out), safe_serialization=True)
    tokenizer.save_pretrained(str(args.out))
    weights = args.out / "adapter_model.safetensors"
    saved = load_file(str(weights), device="cpu")
    from peft import get_peft_model_state_dict

    expected = get_peft_model_state_dict(model)
    if saved.keys() != expected.keys() or any(
        not torch.equal(v, expected[k].detach().cpu()) for k, v in saved.items()
    ):
        raise RuntimeError("Saved adapter differs from trained tensors")
    receipt = {
        "source": source["publisher"],
        "base_revision": source["revision"],
        "data_sha256": data_sha,
        "adapter_sha256": digest(weights),
        "changed_tensors": changed,
        "restored_tensors": len(saved),
        "steps": args.steps,
        "loss": losses,
        "max_length": 2048,
        "microbatch": 1,
        "rank": 16,
        "alpha": 32,
        "peak_vram_bytes": torch.cuda.max_memory_allocated(),
        "seconds": time.monotonic() - start,
        "versions": {p: version(p) for p in ["torch", "unsloth", "peft", "transformers"]},
        "source_kind": dataset["source"],
        "human_reviews": dataset["human_reviews"],
    }
    (args.out / "run.json").write_text(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    main()
