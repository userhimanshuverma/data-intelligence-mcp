"""Integration tests for SQLite execution, FastMCP tools, and CLI client."""

from __future__ import annotations

import json
from typing import Any

import pytest

from data_intelligence.audit.logger import StructuredAuditLogger
from data_intelligence.cli import main as cli_main
from data_intelligence.discovery.service import DiscoveryService
from data_intelligence.mcp.server import create_mcp_server
from data_intelligence.sql.executor import QueryExecutor


@pytest.mark.asyncio
async def test_mcp_server_tools_and_end_to_end_workflow(
    demo_runtime: tuple[DiscoveryService, QueryExecutor, StructuredAuditLogger],
) -> None:
    discovery, executor, audit = demo_runtime
    mcp = create_mcp_server(discovery=discovery, executor=executor)

    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    assert tool_names == {
        "retrieve_database_context",
        "search_tables",
        "get_table_schema",
        "get_table_relationships",
        "search_metrics",
        "execute_sql",
    }

    # 1. Context retrieval for analytical question
    _, ctx_payload = await mcp.call_tool(
        "retrieve_database_context",
        {"question": "What is our monthly revenue?"},
    )
    assert ctx_payload["status"] == "success"
    assert any(m["name"] == "Monthly Revenue" for m in ctx_payload["relevant_metrics"])

    # 2. Execute validated read-only SQL against approved view
    _, sql_payload = await mcp.call_tool(
        "execute_sql",
        {
            "sql": "SELECT order_month, gross_revenue FROM vw_monthly_sales_summary ORDER BY order_month"
        },
    )
    assert sql_payload["status"] == "success"
    assert sql_payload["row_count"] == 4
    assert sql_payload["rows"][0]["order_month"] == "2025-10"

    # 3. Rejected SQL returns structured error envelope (never crashes server)
    _, err_payload = await mcp.call_tool(
        "execute_sql",
        {"sql": "DELETE FROM orders"},
    )
    assert err_payload["status"] == "error"
    assert err_payload["error_code"] == "FORBIDDEN_STATEMENT"
    assert len(audit.events) == 2


def test_cli_list_tools_and_call_with_mocked_transport(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    class _FakeResp:
        def __init__(self, payload: dict[str, Any]) -> None:
            self.status_code = 200
            self.headers = {"mcp-session-id": "sess-123"}
            self.text = json.dumps(payload)

    def _fake_post(url: str, json: dict[str, Any], **kwargs: Any) -> _FakeResp:
        method = json["method"]
        if method == "initialize":
            return _FakeResp(
                {"jsonrpc": "2.0", "id": json["id"], "result": {"serverInfo": {"name": "di"}}}
            )
        if method == "notifications/initialized":
            return _FakeResp({})
        if method == "tools/list":
            return _FakeResp(
                {
                    "jsonrpc": "2.0",
                    "id": json["id"],
                    "result": {"tools": [{"name": "search_metrics", "description": "Search KPIs"}]},
                }
            )
        if method == "tools/call":
            return _FakeResp(
                {
                    "jsonrpc": "2.0",
                    "id": json["id"],
                    "result": {"structuredContent": {"status": "success", "count": 5}},
                }
            )
        raise AssertionError(f"Unexpected method: {method}")

    monkeypatch.setattr(cli_main.httpx, "post", _fake_post)

    exit_code = cli_main.main(["--url", "http://localhost:8080/mcp", "--list-tools"])
    assert exit_code == 0
    listed = json.loads(capsys.readouterr().out)
    assert "search_metrics" in listed

    exit_code = cli_main.main(
        [
            "--url",
            "http://localhost:8080/mcp",
            "--call",
            "search_metrics",
            "--args",
            '{"query":"revenue"}',
        ]
    )
    assert exit_code == 0
    called = json.loads(capsys.readouterr().out)
    assert called["count"] == 5


def test_concurrent_sqlite_queries_and_schema_inspection(demo_paths: tuple[object, object]) -> None:
    from concurrent.futures import ThreadPoolExecutor

    from data_intelligence.adapters.sqlite import SQLiteAdapter

    db_path, _ = demo_paths
    adapter = SQLiteAdapter(str(db_path), database_id="ecommerce_demo")
    inspected = adapter.inspect_objects()
    assert len(inspected) >= 8

    def _run_one(_: int) -> int:
        _, rows, _ = adapter.execute_readonly("SELECT COUNT(*) AS c FROM orders")
        return int(rows[0]["c"])

    with ThreadPoolExecutor(max_workers=4) as pool:
        counts = list(pool.map(_run_one, range(8)))
    assert counts == [10] * 8


def test_cli_exits_nonzero_on_tool_error(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    class _ErrResp:
        status_code = 200
        headers: dict[str, str] = {}

        def __init__(self, payload: dict[str, Any]) -> None:
            self.text = json.dumps(payload)

    def _fake_post(url: str, json: dict[str, Any], **kwargs: Any) -> _ErrResp:
        method = json["method"]
        if method == "initialize":
            return _ErrResp({"jsonrpc": "2.0", "id": json["id"], "result": {"serverInfo": {"name": "di"}}})
        if method == "notifications/initialized":
            return _ErrResp({})
        if method == "tools/call":
            return _ErrResp(
                {
                    "jsonrpc": "2.0",
                    "id": json["id"],
                    "result": {
                        "structuredContent": {
                            "status": "error",
                            "error_code": "FORBIDDEN_STATEMENT",
                            "error": "Statement type 'Delete' is forbidden",
                        }
                    },
                }
            )
        raise AssertionError(f"Unexpected method: {method}")

    monkeypatch.setattr(cli_main.httpx, "post", _fake_post)
    exit_code = cli_main.main(
        ["--url", "http://localhost:8080/mcp", "--call", "execute_sql", "--args", '{"sql":"DELETE FROM orders"}']
    )
    assert exit_code == 1
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "error"
    assert out["error_code"] == "FORBIDDEN_STATEMENT"
