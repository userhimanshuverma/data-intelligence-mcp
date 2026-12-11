"""Standalone JSON-RPC Streamable HTTP CLI client for Data Intelligence MCP."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

import httpx


def _log(message: str) -> None:
    print(message, file=sys.stderr)


class MCPHttpClient:
    """Minimal Streamable HTTP JSON-RPC 2.0 client for MCP servers."""

    def __init__(
        self,
        url: str | None = None,
        *,
        token: str | None = None,
        timeout: float | None = None,
    ) -> None:
        self.url = (url or os.getenv("DI_MCP_SERVER_URL") or "http://127.0.0.1:8080/mcp").strip()
        self.token = (
            token if token is not None else os.getenv("DI_MCP_AUTH_TOKEN", "")
        ).strip() or None
        raw_timeout = (
            timeout if timeout is not None else float(os.getenv("DI_MCP_TIMEOUT_SECONDS", "30"))
        )
        self.timeout = max(1.0, raw_timeout)
        self._req_id = 0
        self._session_id: str | None = None
        self._initialized = False

    def _post(
        self, method: str, params: dict[str, Any] | None = None, *, notify: bool = False
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if not notify:
            self._req_id += 1
            body["id"] = self._req_id
        if params is not None:
            body["params"] = params

        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if self._session_id:
            headers["mcp-session-id"] = self._session_id

        resp = httpx.post(self.url, json=body, headers=headers, timeout=self.timeout)
        if "mcp-session-id" in resp.headers:
            self._session_id = resp.headers["mcp-session-id"]
        if resp.status_code == 202 or not resp.text.strip():
            return {}
        if resp.status_code != 200:
            raise RuntimeError(f"{method} failed with HTTP {resp.status_code}: {resp.text[:250]}")

        return self._parse_response(resp.text)

    def _parse_response(self, text: str) -> dict[str, Any]:
        stripped = text.strip()
        sse_frames: list[dict[str, Any]] = []
        for line in stripped.splitlines():
            if line.startswith("data:"):
                payload = line[5:].strip()
                if payload and payload != "[DONE]":
                    try:
                        frame = json.loads(payload)
                        if isinstance(frame, dict):
                            sse_frames.append(frame)
                    except json.JSONDecodeError:
                        continue
        if sse_frames:
            return sse_frames[-1]
        parsed = json.loads(stripped)
        if not isinstance(parsed, dict):
            raise RuntimeError(f"Expected JSON object response, got {type(parsed).__name__}")
        return parsed

    def ensure_initialized(self) -> None:
        if self._initialized:
            return
        res = self._post(
            "initialize",
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "data-intelligence-cli", "version": "0.1.0"},
            },
        )
        if "error" in res:
            raise RuntimeError(f"MCP initialize failed: {res['error']}")
        try:
            self._post("notifications/initialized", None, notify=True)
        except Exception as exc:
            _log(f"[cli] notifications/initialized skipped: {exc}")
        self._initialized = True

    def list_tools(self) -> list[dict[str, Any]]:
        self.ensure_initialized()
        res = self._post("tools/list", {})
        if "error" in res:
            raise RuntimeError(f"tools/list failed: {res['error']}")
        tools = res.get("result", {}).get("tools", [])
        _log(f"[cli] {len(tools)} tools discovered")
        return list(tools)

    def get_tool(self, name: str) -> dict[str, Any] | None:
        return next((t for t in self.list_tools() if t.get("name") == name), None)

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        self.ensure_initialized()
        _log(f"[cli] calling {name}")
        res = self._post("tools/call", {"name": name, "arguments": arguments or {}})
        if "error" in res:
            raise RuntimeError(f"tools/call failed: {res['error']}")
        result = res.get("result", {})
        if isinstance(result, dict):
            if result.get("structuredContent") is not None:
                return result["structuredContent"]
            for item in result.get("content", []):
                if isinstance(item, dict) and "text" in item:
                    try:
                        return json.loads(item["text"])
                    except json.JSONDecodeError:
                        return item["text"]
        return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CLI client for Data Intelligence MCP.")
    parser.add_argument("--url", help="MCP server Streamable HTTP URL")
    parser.add_argument("--token", help="Optional Bearer token")
    parser.add_argument("--timeout", type=float, help="HTTP request timeout in seconds")

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    group.add_argument("--schema", metavar="TOOL", help="Print input schema for one tool")
    group.add_argument("--call", metavar="TOOL", help="Invoke a tool with --args JSON")
    parser.add_argument("--args", default="{}", help="JSON object of tool arguments")

    args = parser.parse_args(argv)
    client = MCPHttpClient(url=args.url, token=args.token, timeout=args.timeout)

    try:
        if args.list_tools:
            tools = {t["name"]: (t.get("description") or "").strip() for t in client.list_tools()}
            print(json.dumps(tools, indent=2))
            return 0

        if args.schema:
            tool = client.get_tool(args.schema)
            if tool is None:
                print(json.dumps({"status": "error", "error": f"Unknown tool: {args.schema}"}))
                return 1
            print(
                json.dumps(
                    {
                        "name": tool["name"],
                        "description": (tool.get("description") or "").strip(),
                        "inputSchema": tool.get("inputSchema", {}),
                    },
                    indent=2,
                )
            )
            return 0

        parsed_args = json.loads(args.args)
        if not isinstance(parsed_args, dict):
            raise ValueError("--args must decode to a JSON object.")
        output = client.call_tool(args.call, parsed_args)
        print(json.dumps(output, indent=2))
        if isinstance(output, dict) and output.get("status") == "error":
            return 1
        return 0
    except Exception as exc:
        _log(f"[error] {exc}")
        print(json.dumps({"status": "error", "error": str(exc)}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
