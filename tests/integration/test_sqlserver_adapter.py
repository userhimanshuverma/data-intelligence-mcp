"""Live integration tests for SQLServerAdapter (skipped unless DI_TEST_SQLSERVER_HOST is set)."""

from __future__ import annotations

import os

import pytest

from data_intelligence.adapters.sqlserver import SQLServerAdapter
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

SQLSERVER_HOST = os.getenv("DI_TEST_SQLSERVER_HOST", "").strip()
SQLSERVER_DB = os.getenv("DI_TEST_SQLSERVER_DATABASE", "").strip()
SQLSERVER_USER = os.getenv("DI_TEST_SQLSERVER_USER", "").strip()
SQLSERVER_PASSWORD = os.getenv("DI_TEST_SQLSERVER_PASSWORD", "").strip()

try:
    import pymssql  # type: ignore[import-not-found]  # noqa: F401

    HAS_PYMSSQL = True
except ImportError:
    HAS_PYMSSQL = False

pytestmark = pytest.mark.skipif(
    not (SQLSERVER_HOST and SQLSERVER_DB and SQLSERVER_USER and SQLSERVER_PASSWORD and HAS_PYMSSQL),
    reason="Live SQL Server integration tests require DI_TEST_SQLSERVER_* env vars and pymssql installed.",
)


def test_sqlserver_adapter_readonly_limits_and_locking_rejection(tmp_path: os.PathLike[str]) -> None:
    adapter = SQLServerAdapter(
        host=SQLSERVER_HOST,
        database=SQLSERVER_DB,
        user=SQLSERVER_USER,
        password=SQLSERVER_PASSWORD,
        database_id="tsql_test",
        connect_timeout_seconds=5.0,
    )
    try:
        cols, rows, truncated = adapter.execute_readonly(
            "SELECT TOP 5 1 AS ok",
            max_rows=5,
            timeout_seconds=5.0,
        )
        assert cols == ["ok"]
        assert rows[0]["ok"] == 1
        assert truncated is False

        # Error normalization on invalid SQL Server syntax
        with pytest.raises(ExecutionError):
            adapter.execute_readonly("SELECT * FROM dbo.definitely_missing_table_xyz")

        cat = SQLiteMetadataRepository(f"{tmp_path}/tsql_cat.db", read_only=False)
        cat.init_schema()
        cat.upsert_object(
            DatabaseObject(
                database="tsql_test",
                schema_name="dbo",
                name="orders",
                object_type=ObjectType.TABLE,
                classification=DatasetClassification.APPROVED,
            )
        )
        executor = QueryExecutor(
            adapter=adapter,
            validator=SQLValidator(dialect="tsql", require_schema_qualification=True, default_schema="dbo"),
            authorizer=PolicyAuthorizer(
                catalog=cat,
                rules=[PolicyRule(effect=PolicyEffect.ALLOW, database="tsql_test", schema_name="dbo", object_name="*")],
                default_schema="dbo",
            ),
            audit_logger=StructuredAuditLogger(),
            limits=QueryLimits(max_rows=10, max_payload_bytes=32768, query_timeout_seconds=5.0),
        )
        with pytest.raises(SQLValidationError) as lock_exc:
            executor.execute("SELECT * FROM dbo.orders WITH (UPDLOCK)")
        assert lock_exc.value.error_code == "FORBIDDEN_LOCK_HINT"

        with pytest.raises(SQLValidationError):
            executor.execute("DELETE FROM dbo.orders")
    finally:
        adapter.close()
