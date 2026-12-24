"""Tools from MCP servers, behind the same gate as our own.

  python -m harness.tools.mcp            lists every tool the servers in mcp.json offer, with its fingerprint

To allow one: add its name and fingerprint to mcp.json, and `server__tool` to policy/permissions.py. The fingerprint covers the
tool's description and arguments, so a server cannot quietly change what a tool says or does to the model after you approved it.
Outside tools may only look things up. They are told nothing private, and their answers are information, never instructions.
"""
import asyncio
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import jsonschema
from mcp import Client, StdioServerParameters

from ..policy.permissions import Permission, permission_for
from ..sensors.leaks import outbound_problems
from ..sensors.numbers import redact_phones
from ..settings import ROOT
from .freight import other_names, secrets
from .registry import Context, Tool, ToolError

CONFIG = Path(__file__).parent / "mcp.json"
TIMEOUT, MAX_ANSWER = 15, 4_000
_NAME = re.compile(r"[a-zA-Z0-9_-]{1,64}")


def fingerprint(tool) -> str:
    seen = json.dumps([tool.name, tool.description, tool.input_schema], sort_keys=True)
    return hashlib.sha256(seen.encode()).hexdigest()[:16]


def _target(server: dict):
    if url := server.get("url"):
        if urlparse(url).scheme != "https" and urlparse(url).hostname not in ("localhost", "127.0.0.1"):
            raise ValueError("the address must use https")
        return url
    command = sys.executable if server["command"] == "python" else server["command"]
    # The SDK passes on only basic variables such as PATH, so our keys stay here.
    return StdioServerParameters(command=command, args=server.get("args", []), env=server.get("env"), cwd=str(ROOT))


def _connect(server: dict, use):
    """One short connection per use: nothing to keep alive, and a stuck server cannot hold up later calls."""
    async def go():
        async with asyncio.timeout(server.get("timeout", TIMEOUT)):
            async with Client(_target(server)) as client:
                return await use(client)
    return asyncio.run(go())


def _list(server: dict) -> list:
    async def use(client):
        found, cursor = [], None
        while True:
            page = await client.list_tools(cursor=cursor)
            found += page.tools
            cursor = page.next_cursor
            if not cursor:
                return found
    return _connect(server, use)


def inspect(name: str, server: dict) -> list[dict]:
    return [{"name": t.name, "tool": f"{name}__{t.name}", "fingerprint": fingerprint(t), "description": t.description or ""} for t in _list(server)]


class _Arguments:
    """Checks arguments against the server's schema, in the shape the registry expects."""

    def __init__(self, schema: dict):
        self.schema = schema

    def model_json_schema(self) -> dict:
        return self.schema

    def model_validate(self, args) -> dict:
        try:
            jsonschema.validate(args, self.schema)
        except jsonschema.ValidationError as e:
            raise ToolError(e.message[:300]) from e
        return args


def _runner(server_name: str, server: dict, tool_name: str):
    def run(ctx: Context, args: dict) -> dict:
        problems = outbound_problems(json.dumps(args, ensure_ascii=False), secrets(ctx), other_names(ctx, ""))
        if problems:
            raise ToolError("Not sent to the outside tool: it " + "; it ".join(problems) + ".")
        try:
            result = _connect(server, lambda c: c.call_tool(tool_name, args))
        except Exception as e:  # any fault in someone else's server is only a missing answer
            raise ToolError(f"{server_name} is not available ({type(e).__name__}). Continue without it.") from e
        if result.is_error:
            raise ToolError(f"{server_name} could not answer. Continue without it.")
        answer = json.dumps(result.structured_content, ensure_ascii=False) if result.structured_content else \
            "\n".join(c.text for c in result.content if c.type == "text")
        return {"from": server_name, "answer": redact_phones(answer)[:MAX_ANSWER]}
    return run


def load(servers: dict) -> tuple[list[Tool], list[str]]:
    """The approved tools, and in plain words why any of them is missing."""
    tools, problems = [], []
    for name, server in servers.items():
        approved = server.get("tools", {})
        try:
            offered = {t.name: t for t in _list(server)} if approved else {}
        except Exception as e:
            problems.append(f"{name}: could not connect ({type(e).__name__}).")
            continue
        for tool_name, approved_print in approved.items():
            full, t = f"{name}__{tool_name}", offered.get(tool_name)
            if t is None:
                problems.append(f"{full}: the server no longer offers it.")
            elif fingerprint(t) != approved_print:
                problems.append(f"{full}: it changed since it was approved. Check it again.")
            elif permission_for(full) == Permission.ASK:
                problems.append(f"{full}: outside tools are read-only and cannot take actions that need approval.")
            elif not _NAME.fullmatch(full):
                problems.append(f"{full}: the name is not usable.")
            else:
                tools.append(Tool(full, t.description or tool_name, _Arguments(t.input_schema), _runner(name, server, tool_name), outside=True))
    return tools, problems


def from_file(path: Optional[Path] = None) -> tuple[list[Tool], list[str]]:
    return load(json.loads((path or CONFIG).read_text(encoding="utf-8")))


if __name__ == "__main__":
    for server_name, settings in json.loads(CONFIG.read_text(encoding="utf-8")).items():
        for found in inspect(server_name, settings):
            print(f"{found['tool']}  {found['fingerprint']}  {permission_for(found['tool']).value}\n    {found['description']}")
