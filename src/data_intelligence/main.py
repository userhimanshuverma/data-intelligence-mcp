"""Application composition root and server entrypoint."""

from __future__ import annotations

import logging

from mcp.server.fastmcp import FastMCP

from data_intelligence.adapters.postgresql import PostgreSQLAdapter
from data_intelligence.adapters.sqlite import SQLiteAdapter
from data_intelligence.adapters.sqlserver import SQLServerAdapter
from data_intelligence.audit.logger import StructuredAuditLogger
from data_intelligence.config import Settings, get_settings
from data_intelligence.core.interfaces import DatabaseAdapter
from data_intelligence.core.models import PolicyEffect, PolicyRule
from data_intelligence.discovery.service import DiscoveryService
from data_intelligence.governance.authorization import PolicyAuthorizer
from data_intelligence.mcp.server import create_mcp_server
from data_intelligence.metadata.catalog import SQLiteMetadataRepository
from data_intelligence.sql.executor import QueryExecutor
from data_intelligence.sql.query_limits import QueryLimits
from data_intelligence.sql.validator import SQLValidator


def build_adapter(settings: Settings) -> DatabaseAdapter:
    """Instantiate the configured database adapter."""
    if settings.db_backend == "sqlite":
        return SQLiteAdapter(settings.sqlite_path, database_id=settings.db_id)
    if settings.db_backend == "postgresql":
        return PostgreSQLAdapter(
            settings.postgres_dsn,
            database_id=settings.db_id,
            connect_timeout_seconds=settings.connect_timeout_seconds,
        )
    return SQLServerAdapter(
        host=settings.sqlserver_host,
        port=settings.sqlserver_port,
        database=settings.sqlserver_database,
        user=settings.sqlserver_user,
        password=settings.sqlserver_password,
        database_id=settings.db_id,
        connect_timeout_seconds=settings.connect_timeout_seconds,
    )


def build_application(settings: Settings | None = None) -> FastMCP:
    """Wire catalog, adapter, validator, authorizer, audit logger, and MCP server."""
    cfg = settings or get_settings()
    catalog = SQLiteMetadataRepository(cfg.catalog_path, read_only=True)
    adapter = build_adapter(cfg)
    validator = SQLValidator(
        dialect=adapter.dialect,
        require_schema_qualification=cfg.require_schema_qualification,
        default_schema=cfg.default_schema,
    )
    default_rules = [
        PolicyRule(
            effect=PolicyEffect.ALLOW,
            database=cfg.db_id,
            schema_name="*",
            object_name="*",
            object_type="*",
            reason="Allow approved catalog objects on configured database.",
        )
    ]
    authorizer = PolicyAuthorizer(
        catalog=catalog,
        rules=default_rules,
        default_schema=cfg.default_schema,
    )
    audit_logger = StructuredAuditLogger()
    limits = QueryLimits(
        max_rows=cfg.max_rows,
        max_payload_bytes=cfg.max_payload_bytes,
        query_timeout_seconds=cfg.query_timeout_seconds,
        connect_timeout_seconds=cfg.connect_timeout_seconds,
    )
    executor = QueryExecutor(
        adapter=adapter,
        validator=validator,
        authorizer=authorizer,
        audit_logger=audit_logger,
        limits=limits,
    )
    discovery = DiscoveryService(catalog)
    return create_mcp_server(
        discovery=discovery,
        executor=executor,
        host=cfg.server_host,
        port=cfg.server_port,
    )


def main() -> None:
    cfg = get_settings()
    logging.basicConfig(
        level=cfg.log_level.upper(),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    server = build_application(cfg)
    server.run(transport=cfg.transport)


if __name__ == "__main__":
    main()
