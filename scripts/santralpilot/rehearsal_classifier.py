"""One-shot SSH worker. Only the training machine imports PyTorch. No disk writes."""
import hashlib
import json
import math
import subprocess
import sys


def features(kind, values):
    a, b, c = values
    if kind == "well":
        return [1, a / 5, b / 10, c / 12]
    if kind == "basin":
        return [1, int(a == 0), int(a == 1), int(a == 2), b, c / 60]
    if kind == "route":
        return [1, int(a > 0), a / 4, int(b > 0), b / 3, c]
    raise ValueError("Unknown case")


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def train(kind, rows):
    import torch

    # All data fitting happens on the training GPU. No CPU/browser fallback.
    device = torch.device("cuda:0")
    x = torch.tensor([features(kind, row[:-1]) for row in rows], device=device, dtype=torch.float32)
    y = torch.tensor([row[-1] for row in rows], device=device, dtype=torch.long)
    classes = 4 if kind == "basin" else 3
    w = torch.zeros((classes, x.shape[1]), device=device, requires_grad=True)
    steps = 160
    losses = []
    for step in range(steps + 1):
        loss = torch.nn.functional.cross_entropy(x @ w.T, y)
        if step % 10 == 0:
            losses.append(loss.item())
        if step < steps:
            loss.backward()
            with torch.no_grad():
                w.add_(w.grad, alpha=-0.8)
                w.grad = None
    model = json.dumps({"kind": kind, "rows": len(rows), "weights": w.detach().cpu().tolist()},
                       allow_nan=False, separators=(",", ":"))
    receipt = {"model": model, "sha256": digest(model), "loss": losses, "steps": steps, "device": "CUDA"}
    # Short training runs can fall between browser polls. Capture a separate
    # device-wide sample while this job still has its CUDA context.
    try:
        stats = subprocess.check_output(
            ["nvidia-smi", "--id=0", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader,nounits"],
            timeout=3,
        ).decode()
        gpu, mib = map(int, stats.split(","))
        receipt["atFit"] = {"gpu": gpu, "vram": mib * 2**20}
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return receipt


def infer(kind, model, sha256, observations):
    # Check the exact received bytes before decoding. Never unpickle an artifact.
    if digest(model) != sha256:
        raise ValueError("Model digest mismatch")
    loaded = json.loads(model)
    if loaded["kind"] != kind:
        raise ValueError("Different case")
    weights = loaded["weights"]

    def predict(values):
        x = features(kind, values)
        if any(len(row) != len(x) for row in weights):
            raise ValueError("Invalid model dimensions")
        # Softmax and the logits have the same argmax. inference-mac uses Python 3.9.
        logits = [math.fsum(value * row[i] for i, value in enumerate(x)) for row in weights]
        return max(range(len(logits)), key=logits.__getitem__)

    return {"sha256": digest(model), "choice": predict(observations[0]), "alternative": predict(observations[1])}


if __name__ == "__main__":
    job = json.load(sys.stdin)
    if job["operation"] == "train":
        result = train(job["kind"], job["rows"])
    elif job["operation"] == "infer":
        result = infer(job["kind"], job["model"], job["sha256"], job["observations"])
    else:
        raise ValueError("Unknown operation")
    print(json.dumps(result, allow_nan=False))
