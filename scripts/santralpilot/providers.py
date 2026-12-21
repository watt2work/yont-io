"""Isolated CLI inference for shareable benchmark fixtures and Codex training prompts."""

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path


def ask(provider, prompt, schema=None, timeout=120):
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="c01-provider-") as folder:
        root = Path(folder)
        if provider == "codex":
            cmd = [
                "codex",
                "exec",
                "--ignore-user-config",
                "--ephemeral",
                "--skip-git-repo-check",
                "-s",
                "read-only",
                "--disable",
                "shell_tool",
                "--disable",
                "apps",
                "--disable",
                "multi_agent",
                "-c",
                'web_search="disabled"',
                "-c",
                'approval_policy="never"',
                "-c",
                'model_reasoning_effort="low"',
                "-m",
                "gpt-6.2-astra",
                "--json",
                "-o",
                str(root / "response"),
            ]
            if schema is not None:
                (root / "schema.json").write_text(json.dumps(schema))
                cmd += ["--output-schema", str(root / "schema.json")]
            cmd.append("-")
        elif provider == "claude":
            cmd = [
                "claude",
                "-p",
                "--model",
                "claude-opus-5-5",
                "--tools",
                "",
                "--strict-mcp-config",
                "--no-chrome",
                "--no-session-persistence",
                "--setting-sources",
                "",
                "--disable-slash-commands",
                "--output-format",
                "json",
            ]
        else:
            raise ValueError("Unknown provider")
        env = {
            k: v
            for k, v in os.environ.items()
            if k in ("HOME", "PATH", "TMPDIR", "LANG", "LC_ALL", "USER", "LOGNAME", "TERM", "SSL_CERT_FILE")
        }
        if provider == "claude" and "CLAUDE_CODE_OAUTH_TOKEN" in os.environ:
            env["CLAUDE_CODE_OAUTH_TOKEN"] = os.environ["CLAUDE_CODE_OAUTH_TOKEN"]
        result = subprocess.run(
            cmd, cwd=root, input=prompt, text=True, capture_output=True, env=env, timeout=timeout
        )
        if result.returncode:
            # Keep only the provider's diagnostic; never dump CLI configuration or the prompt.
            detail = result.stderr.strip()[-300:]
            if provider == "claude" and result.stdout.strip().startswith("{"):
                detail = str(json.loads(result.stdout).get("result", detail))[:300]
            raise RuntimeError(f"{provider} exit {result.returncode}: " + detail)
        if provider == "codex":
            events = [json.loads(v) for v in result.stdout.splitlines() if v.startswith("{")]
            if any(
                v.get("item", {}).get("type") in ("command_execution", "mcp_tool_call", "web_search")
                for v in events
            ):
                raise RuntimeError("Unexpected external tool use")
            raw = (root / "response").read_text()
            usage = next((v.get("usage", {}) for v in events if v.get("type") == "turn.completed"), {})
            cost = None
        else:
            event = json.loads(result.stdout)
            if event.get("is_error"):
                raise RuntimeError(str(event.get("result", "Claude provider error"))[:250])
            raw = event["result"]
            usage = event.get("usage", {})
            cost = event.get("total_cost_usd")
        return raw, {
            "model": "gpt-6.2-astra" if provider == "codex" else "claude-opus-5-5",
            "client": subprocess.check_output([shutil.which(provider), "--version"], text=True).strip(),
            "usage": usage,
            "reported_cost_usd": cost,
            "seconds": round(time.monotonic() - started, 3),
        }


def parse_json(text):
    value = text.strip()
    if value.startswith("\x60\x60\x60"):
        lines = value.splitlines()
        if lines[-1].strip() == "\x60\x60\x60":
            value = "\n".join(lines[1:-1])
    return json.loads(value)
