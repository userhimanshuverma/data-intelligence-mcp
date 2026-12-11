"""Live integration tests for PostgreSQLAdapter (skipped unless DI_TEST_POSTGRES_DSN is set)."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import pytest

from data_intelligence.adapters.postgresql import PostgreSQLAdapter
from data_intelligence.audit.logger import StructuredAuditLogger
from data_intelligence.core.exceptions import ExecutionError, SQLValidationError
from data_intelligence.core.models import (
    DatabaseObject,
    DatasetClassification,
    ObjectType,
    PolicyEffect,
    PolicyRule,
)
from data_intelligence.governance.authorization import PolicyAuthorizer
from data_intelligence.metadata.catalog import SQLiteMetadataRepository
from data_intelligence.sql.executor import QueryExecutor
from data_intelligence.sql.query_limits import QueryLimits
from data_intelligence.sql.validator import SQLValidator

POSTGRES_DSN = os.getenv("DI_TEST_POSTGRES_DSN", "").strip()

try:
    import psycopg  # type: ignore[import-not-found]  # noqa: F401

    HAS_PSYCOPG = True
except ImportError:
    HAS_PSYCOPG = False

pytestmark = pytest.mark.skipif(
    not POSTGRES_DSN or not HAS_PSYCOPG,
    reason="Live PostgreSQL integration tests require DI_TEST_POSTGRES_DSN and psycopg installed.",
)


def test_postgresql_adapter_lifecycle_readonly_limits_and_concurrency(tmp_path: os.PathLike[str]) -> None:
    adapter = PostgreSQLAdapter(POSTGRES_DSN, database_id="pg_test", connect_timeout_seconds=5.0)
    try:
        cols, rows, truncated = adapter.execute_readonly(
            "SELECT table_schema, table_name FROM information_schema.tables WHERE table_schema = %s",
            params=("public",),
            max_rows=5,
            timeout_seconds=5.0,
        )
        assert "table_name" in cols
        assert len(rows) <= 5
        assert isinstance(truncated, bool)

        # Database-level read-only transaction enforcement
        with pytest.raises(ExecutionError):
            adapter.execute_readonly("CREATE TEMP TABLE should_fail (id INT)")

        # Statement timeout enforcement
        with pytest.raises(ExecutionError):
            adapter.execute_readonly("SELECT pg_sleep(3)", timeout_seconds=1.0)

        # Concurrent queries
        def _ping(_: int) -> int:
            _, r, _ = adapter.execute_readonly("SELECT 1 AS ok")
            return int(r[0]["ok"])

        with ThreadPoolExecutor(max_workers=4) as pool:
            assert list(pool.map(_ping, range(4))) == [1, 1, 1, 1]

        # Full pipeline (validator + authorizer + executor)
        cat = SQLiteMetadataRepository(f"{tmp_path}/pg_cat.db", read_only=False)
        cat.init_schema()
        cat.upsert_object(
            DatabaseObject(
                database="pg_test",
                schema_name="public",
                name="demo_orders",
                object_type=ObjectType.TABLE,
                classification=DatasetClassification.APPROVED,
            )
        )
        executor = QueryExecutor(
            adapter=adapter,
            validator=SQLValidator(dialect="postgres", require_schema_qualification=True, default_schema="public"),
            authorizer=PolicyAuthorizer(
                catalog=cat,
                rules=[
                    PolicyRule(
                        effect=PolicyEffect.ALLOW,
                        database="pg_test",
                        schema_name="public",
                        object_name="*",
                    )
                ],
                default_schema="public",
            ),
            audit_logger=StructuredAuditLogger(),
            limits=QueryLimits(max_rows=10, max_payload_bytes=32768, query_timeout_seconds=5.0),
        )
        with pytest.raises(SQLValidationError):
            executor.execute("DELETE FROM public.demo_orders")
    finally:
        adapter.close()
