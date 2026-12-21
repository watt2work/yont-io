"""Offline serving and an explicit opt-in importer for the pinned GGUF inventory."""

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from urllib import error, request

from .config import settings

CATALOG_PATH = Path(__file__).resolve().parents[2] / "models/catalog.json"


def catalog():
    return json.loads(CATALOG_PATH.read_text())


def model(task):
    return next(item for item in catalog() if item["task"] == task)


def demo_code_model():
    manifest = CATALOG_PATH.parents[1] / "releases/continuity-pilot.json"
    return next(entry for entry in json.loads(manifest.read_text())["models"] if entry["task"] == "code")


def check_file(path, entry):
    if not path.is_file() or path.stat().st_size != entry["bytes"]:
        raise ValueError("Missing or incomplete GGUF: " + entry["filename"])
    with path.open("rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
    if actual != entry["sha256"]:
        raise ValueError("GGUF checksum mismatch: " + entry["filename"])


def fetch(entry, root):
    root.mkdir(exist_ok=True, parents=True)
    path = root / entry["filename"]
    if path.exists():
        check_file(path, entry)
        return path
    if shutil.disk_usage(root).free < entry["bytes"] + 400_000_000:
        raise RuntimeError("Insufficient space for this exact model.")
    with tempfile.NamedTemporaryFile(dir=root, prefix=".gguf-", delete=False) as f:
        tmp = Path(f.name)
    try:
        subprocess.run(
            [
                "curl",
                "--fail",
                "--location",
                "--retry",
                "3",
                "--silent",
                "--show-error",
                "--output",
                str(tmp),
                entry["download"],
            ],
            check=True,
        )
        check_file(tmp, entry)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    return path


def server_args(entry, root, port, runner="llama-server", *, context_size=2048):
    path = root / entry["filename"]
    check_file(path, entry)
    cmd = [
        runner,
        "--model",
        str(path),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--alias",
        entry["id"],
        "--ctx-size",
        str(context_size),
        "--parallel",
        "1",
        "--threads",
        str(min(8, os.cpu_count() or 2)),
        "--gpu-layers",
        "0",
        "--no-webui",
    ]
    if entry["task"] == "embed":
        cmd.extend(["--embedding", "--pooling", "last"])
    elif entry["task"] == "generate":
        cmd.extend(["--reasoning", "off"])
    return cmd


def call(base, route, body=None, timeout=240):
    msg = None if body is None else json.dumps(body).encode()
    req = request.Request(base + route, data=msg, headers={"Content-Type": "application/json"})
    with request.urlopen(req, timeout=timeout) as result:
        return json.load(result)


def normalized(values, dimensions):
    if dimensions not in {768, 1024} or len(values) != 1024:
        raise ValueError("Unexpected embedding dimension.")
    v = values[:dimensions]
    size = math.sqrt(sum(x * x for x in v))
    if not math.isfinite(size) or size == 0:
        raise ValueError("Invalid embedding.")
    return [x / size for x in v]


def probe(entry, root, port, runner, report):
    start = time.monotonic()
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen(server_args(entry, root, port, runner), stdout=log, stderr=log)
        base = f"http://127.0.0.1:{port}"
        try:
            for _ in range(300):
                if proc.poll() is not None:
                    log.seek(0)
                    raise RuntimeError(
                        "llama-server startup failed: " + log.read()[-1800:].decode(errors="replace")
                    )
                try:
                    if call(base, "/health", timeout=2).get("status") == "ok":
                        break
                except (OSError, error.HTTPError):
                    pass
                time.sleep(1)
            else:
                raise TimeoutError("Model server startup")
            version = subprocess.run([runner, "--version"], capture_output=True, text=True, check=True)
            runner_version = (version.stdout + " " + version.stderr).strip().splitlines()
            evidence = {
                "runner_version": runner_version,
                "execution": "CPU",
                "id": entry["id"],
                "revision": entry["revision"],
                "sha256": entry["sha256"],
                "task": entry["task"],
                "startup_seconds": round(time.monotonic() - start, 3),
            }
            if entry["task"] == "embed":
                docs = [
                    "Jeneratör yatağında sıcaklık artışı ve titreşim incelemesi.",
                    "Cafeteria lunch options and seasonal recipes.",
                    "Instruct: Retrieve the maintenance note about generator bearing heat.\nQuery: bearing temperature",
                ]
                out = call(
                    base, "/v1/embeddings", {"model": entry["id"], "input": docs, "encoding_format": "float"}
                )
                vectors = [d["embedding"] for d in out["data"]]
                scores = {}
                for dim in (1024, 768):
                    a, b, q = (normalized(v, dim) for v in vectors)
                    scores[str(dim)] = [
                        round(sum(x * y for x, y in zip(d, q, strict=True)), 5) for d in (a, b)
                    ]
                    if scores[str(dim)][0] <= scores[str(dim)][1]:
                        raise AssertionError("Relevant source did not rank ahead of unrelated text.")
                evidence["relevance_scores"] = scores
            else:
                import ast
                import re

                prompts = (
                    [
                        "Sadece şu kanıtı kullanarak tek cümle yaz: GEN-1 aktif gücü 48 MW. Sonuna [GEN-1] yaz.",
                        "Report in one sentence the active power in evidence [GEN-1], 48 MW. Cite [GEN-1].",
                    ]
                    if entry["task"] == "generate"
                    else [
                        "Write only a Python function kw_to_mw(value) that returns value divided by 1000. No examples."
                    ]
                )
                answers = []
                for prompt in prompts:
                    out = call(
                        base,
                        "/v1/chat/completions",
                        {
                            "model": entry["id"],
                            "messages": [{"role": "user", "content": prompt}],
                            "temperature": 0,
                            "max_tokens": 180,
                        },
                    )
                    answer = out["choices"][0]["message"]["content"]
                    if entry["task"] == "generate":
                        if not re.search(r"48\s*MW", answer, re.I) or "GEN-1" not in answer:
                            raise AssertionError("Source-backed value missing from model answer: " + answer)
                    else:
                        blocks = re.findall(r"```(?:python)?\s*(.*?)```", answer, re.S)
                        tree = ast.parse((blocks[0] if blocks else answer).strip())
                        fn = next(
                            (
                                n
                                for n in ast.walk(tree)
                                if isinstance(n, ast.FunctionDef) and n.name == "kw_to_mw"
                            ),
                            None,
                        )
                        if not fn or not any(
                            isinstance(n, ast.Return)
                            and isinstance(n.value, ast.BinOp)
                            and isinstance(n.value.op, ast.Div)
                            and isinstance(n.value.right, ast.Constant)
                            and n.value.right.value == 1000
                            for n in ast.walk(fn)
                        ):
                            raise AssertionError("Expected unit conversion function.")
                    answers.append(answer)
                evidence["answers"] = answers
            evidence["elapsed_seconds"] = round(time.monotonic() - start, 3)
            if report:
                Path(report).write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n")
            print(json.dumps(evidence, ensure_ascii=False))
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def main():
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("operation", choices=("import", "check", "serve", "probe"))
    cmd.add_argument("task", choices=("generate", "code", "embed"))
    cmd.add_argument("--root", type=Path, default=settings.model_root)
    cmd.add_argument("--port", type=int, default=58091)
    cmd.add_argument("--runner", default="llama-server")
    cmd.add_argument("--report")
    opts = cmd.parse_args()
    entry = model(opts.task)
    if opts.operation == "import":
        print(fetch(entry, opts.root))
    elif opts.operation == "check":
        check_file(opts.root / entry["filename"], entry)
    elif opts.operation == "serve":
        args = server_args(entry, opts.root, opts.port, opts.runner)
        os.execvp(args[0], args)
    else:
        probe(entry, opts.root, opts.port, opts.runner, opts.report)


if __name__ == "__main__":
    main()
