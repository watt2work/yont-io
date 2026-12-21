"""MCP server for the plant viewer: lets an agent (SantralPilot, Claude, any MCP client) drive
the open 3D viewer. Standard library only; JSON-RPC 2.0 over stdio, one message per line.

    uv run --locked python -m plants.viewer.mcp --viewer http://127.0.0.1:8765

The tools are the viewer's commands (static/commands.json, run in the page by api.js), each as
`viewer_<command>`. A call goes to serve.py's relay (POST /agent/command), which hands it to the
open viewer page and returns what the page answered. Screenshots come back as MCP images.

A client config entry, e.g. for Claude Code (.mcp.json):

    {"mcpServers": {"plants-viewer": {"command": "uv", "args": ["run", "--locked", "python",
     "-m", "plants.viewer.mcp", "--viewer", "http://127.0.0.1:8765"]}}}
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

CATALOGUE = Path(__file__).resolve().parent / "static" / "commands.json"
PROTOCOL = "2025-06-18"
VERSION = "0.1.0"


def tools(catalogue: dict) -> list[dict]:
    """The commands as MCP tools with JSON schemas."""
    out = []
    for command in catalogue["commands"]:
        properties, required = {}, []
        for name, spec in command["params"].items():
            prop = {k: v for k, v in spec.items() if k != "required"}
            properties[name] = prop
            if spec.get("required"):
                required.append(name)
        schema = {"type": "object", "properties": properties, "additionalProperties": False}
        if required:
            schema["required"] = required
        out.append(
            {
                "name": "viewer_" + command["name"],
                "description": command["description"],
                "inputSchema": schema,
            }
        )
    return out


def call_viewer(base: str, command: str, args: dict, timeout: float) -> dict:
    body = json.dumps({"command": command, "args": args, "timeout": timeout}).encode()
    request = urllib.request.Request(
        base.rstrip("/") + "/agent/command", data=body, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout + 5) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:  # the relay answers errors as JSON too
        try:
            return json.loads(error.read())
        except ValueError:
            return {"ok": False, "error": f"HTTP {error.code}"}
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        return {"ok": False, "error": f"viewer server not reachable at {base}: {error}"}


def content(command: str, reply: dict) -> dict:
    """An MCP tools/call result from the relay's reply."""
    if not reply.get("ok"):
        return {"content": [{"type": "text", "text": str(reply.get("error", "failed"))}], "isError": True}
    result = reply.get("result")
    if (
        command == "screenshot"
        and isinstance(result, dict)
        and str(result.get("image", "")).startswith("data:")
    ):
        data = result["image"].split(",", 1)[1]
        meta = {k: v for k, v in result.items() if k != "image"}
        return {
            "content": [
                {"type": "image", "data": data, "mimeType": result.get("mimeType", "image/jpeg")},
                {"type": "text", "text": json.dumps(meta)},
            ]
        }
    return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}


class Server:
    def __init__(self, viewer: str, timeout: float, catalogue: dict):
        self.viewer, self.timeout = viewer, timeout
        self.tools = tools(catalogue)
        self.names = {t["name"] for t in self.tools}

    def handle(self, message: dict) -> dict | None:
        method, mid = message.get("method"), message.get("id")
        if mid is None:  # a notification (initialized, cancelled): nothing to answer
            return None
        try:
            result = self.dispatch(method, message.get("params") or {})
        except LookupError as error:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": str(error)}}
        except (TypeError, ValueError) as error:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": str(error)}}
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    def dispatch(self, method: str, params: dict) -> dict:
        if method == "initialize":
            return {
                "protocolVersion": params.get("protocolVersion") or PROTOCOL,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "plants-viewer", "version": VERSION},
                "instructions": (
                    "Drives the open 3D plant viewer. Start with viewer_state and viewer_viewpoints; "
                    "parts and branches have stable ids (viewer_parts, viewer_tree). "
                    "viewer_screenshot shows what the view looks like."
                ),
            }
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": self.tools}
        if method == "tools/call":
            name = params.get("name")
            if name not in self.names:
                raise ValueError(f"unknown tool: {name}")
            args = params.get("arguments") or {}
            if not isinstance(args, dict):
                raise ValueError("arguments must be an object")
            command = name.removeprefix("viewer_")
            return content(command, call_viewer(self.viewer, command, args, self.timeout))
        raise LookupError(f"method not found: {method}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--viewer", default="http://127.0.0.1:8765", help="serve.py base URL")
    parser.add_argument("--timeout", type=float, default=20.0, help="seconds to wait for the viewer")
    args = parser.parse_args(argv)
    server = Server(args.viewer, args.timeout, json.loads(CATALOGUE.read_text(encoding="utf-8")))
    stdin = sys.stdin.buffer if hasattr(sys.stdin, "buffer") else sys.stdin
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            if isinstance(message, list):  # a batch (older protocol versions)
                replies = [r for r in (server.handle(m) for m in message if isinstance(m, dict)) if r]
                reply = replies or None
            elif isinstance(message, dict):
                reply = server.handle(message)
            else:
                reply = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32600, "message": "invalid request"},
                }
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")  # ASCII: safe whatever the console encoding
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
