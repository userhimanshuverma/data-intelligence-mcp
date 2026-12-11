"""FastMCP server exposing governed discovery, context, metric, and SQL tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from data_intelligence.core.exceptions import DataIntelligenceError
from data_intelligence.discovery.service import DiscoveryService
from data_intelligence.sql.executor import QueryExecutor


def create_mcp_server(
    *,
    discovery: DiscoveryService,
    executor: QueryExecutor,
    host: str = "127.0.0.1",
    port: int = 8080,
) -> FastMCP:
    """Create and configure a FastMCP server backed by core application services."""
    mcp = FastMCP(
        name="data-intelligence-mcp",
        host=host,
        port=port,
        stateless_http=True,
    )

    @mcp.tool()
    def retrieve_database_context(
        question: str,
        database: str | None = None,
        max_tables: int = 6,
        max_metrics: int = 5,
    ) -> dict[str, Any]:
        """Retrieve relevant tables, KPI definitions, and join paths for a natural-language question."""
        return discovery.retrieve_database_context(
            question,
            database=database,
            max_tables=max_tables,
            max_metrics=max_metrics,
        )

    @mcp.tool()
    def search_tables(
        query: str = "",
        database: str | None = None,
        schema_name: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        """Search tables and views in the metadata catalog by keyword."""
        return discovery.search_tables(
            query,
            database=database,
            schema_name=schema_name,
            limit=limit,
        )

    @mcp.tool()
    def get_table_schema(
        table_name: str,
        database: str | None = None,
        schema_name: str | None = None,
    ) -> dict[str, Any]:
        """Inspect columns, types, keys, descriptions, and governance classification for a table or view."""
        return discovery.get_table_schema(
            table_name,
            database=database,
            schema_name=schema_name,
        )

    @mcp.tool()
    def get_table_relationships(
        table_name: str,
        database: str | None = None,
        schema_name: str | None = None,
    ) -> dict[str, Any]:
        """Retrieve documented foreign-key and analytical join relationships for a table."""
        return discovery.get_table_relationships(
            table_name,
            database=database,
            schema_name=schema_name,
        )

    @mcp.tool()
    def search_metrics(query: str = "", limit: int = 20) -> dict[str, Any]:
        """Search documented business KPI and metric definitions."""
        return discovery.search_metrics(query, limit=limit)

    @mcp.tool()
    def execute_sql(sql: str, limit: int | None = None) -> dict[str, Any]:
        """Validate, authorize, and execute a single read-only SQL SELECT query."""
        try:
            result = executor.execute(sql, limit=limit)
            return result.model_dump()
        except DataIntelligenceError as exc:
            return exc.to_dict()

    return mcp
