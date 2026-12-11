"""Security tests for SQL validation, policy authorization, resource limits, and audit."""

from __future__ import annotations

import pytest

from data_intelligence.audit.logger import StructuredAuditLogger
from data_intelligence.core.exceptions import (
    AuthorizationError,
    ExecutionError,
    SQLValidationError,
)
from data_intelligence.core.models import PolicyEffect, PolicyRule
from data_intelligence.discovery.service import DiscoveryService
from data_intelligence.governance.authorization import PolicyAuthorizer
from data_intelligence.metadata.catalog import SQLiteMetadataRepository
from data_intelligence.sql.executor import QueryExecutor
from data_intelligence.sql.query_limits import enforce_payload_limit
from data_intelligence.sql.validator import SQLValidator


@pytest.mark.parametrize(
    ("bad_sql", "expected_code"),
    [
        ("", "EMPTY_SQL"),
        (
            "INSERT INTO orders VALUES (9999, 1, '2026-01-01', '2026-01', 'completed', 10.0)",
            "FORBIDDEN_STATEMENT",
        ),
        ("UPDATE orders SET total_amount = 0", "FORBIDDEN_STATEMENT"),
        ("DELETE FROM orders WHERE order_id = 1001", "FORBIDDEN_STATEMENT"),
        ("DROP TABLE orders", "FORBIDDEN_STATEMENT"),
        ("ALTER TABLE orders ADD COLUMN hacked TEXT", "FORBIDDEN_STATEMENT"),
        ("CREATE TABLE evil (id INT)", "FORBIDDEN_STATEMENT"),
        ("SELECT 1; DROP TABLE orders", "MULTIPLE_STATEMENTS"),
        ("SELECT * INTO tmp_orders FROM orders", "FORBIDDEN_INTO"),
        ("SELECT load_extension('evil.so')", "FORBIDDEN_FUNCTION"),
        ("SELECT name FROM sqlite_master", "FORBIDDEN_SYSTEM_OBJECT"),
        ('SELECT * FROM "sqlite_master"', "FORBIDDEN_SYSTEM_OBJECT"),
        ("SELECT * FROM information_schema.tables", "FORBIDDEN_SYSTEM_OBJECT"),
        ("-- comment\nDELETE FROM orders", "FORBIDDEN_STATEMENT"),
        ("/* c */ SELECT 1; DROP TABLE orders", "MULTIPLE_STATEMENTS"),
        ('SELECT * FROM pragma_table_info("orders")', "FORBIDDEN_FUNCTION"),
        ("SELECT * FROM orders FOR UPDATE", "FORBIDDEN_LOCK"),
        ("SELECT randomblob(1000000)", "FORBIDDEN_FUNCTION"),
        ("WITH x AS (DELETE FROM orders RETURNING *) SELECT * FROM x", "FORBIDDEN_STATEMENT"),
    ],
)
def test_sql_validator_rejects_dangerous_queries(bad_sql: str, expected_code: str) -> None:
    validator = SQLValidator(dialect="sqlite")
    with pytest.raises(SQLValidationError) as exc_info:
        validator.validate(bad_sql)
    assert exc_info.value.error_code == expected_code


def test_sql_validator_allows_cte_and_enforces_schema_qualification() -> None:
    validator = SQLValidator(
        dialect="sqlite", require_schema_qualification=True, default_schema="main"
    )
    with pytest.raises(SQLValidationError) as exc_info:
        validator.validate("SELECT * FROM orders")
    assert exc_info.value.error_code == "SCHEMA_REQUIRED"

    validated = validator.validate(
        "WITH monthly AS (SELECT order_month, total_amount FROM main.orders) "
        "SELECT order_month, SUM(total_amount) AS rev FROM monthly GROUP BY order_month"
    )
    assert len(validated.tables) == 1
    assert validated.tables[0].table_name == "orders"


def test_authorization_enforces_default_deny_and_discovery_only(
    demo_runtime: tuple[DiscoveryService, QueryExecutor, StructuredAuditLogger],
) -> None:
    _, executor, audit = demo_runtime

    # discovery_only table ('inventory') must be denied for SQL execution
    with pytest.raises(AuthorizationError):
        executor.execute("SELECT * FROM inventory")

    # Unknown table must be denied
    with pytest.raises(AuthorizationError):
        executor.execute("SELECT * FROM nonexistent_table")

    # Audit logger recorded both denied attempts
    assert len(audit.events) == 2
    assert all(ev.status == "error" and ev.authorization_outcome == "denied" for ev in audit.events)


def test_join_and_union_authorize_every_referenced_table(
    demo_runtime: tuple[DiscoveryService, QueryExecutor, StructuredAuditLogger],
) -> None:
    _, executor, _ = demo_runtime

    # JOIN referencing an approved table + discovery_only table must be denied
    with pytest.raises(AuthorizationError):
        executor.execute(
            "SELECT p.product_name, i.quantity_on_hand "
            "FROM products p JOIN inventory i ON p.product_id = i.product_id"
        )

    # UNION referencing an approved table + discovery_only table must be denied
    with pytest.raises(AuthorizationError):
        executor.execute(
            "SELECT product_id FROM products UNION ALL SELECT product_id FROM inventory"
        )


def test_explicit_deny_overrides_allow(demo_paths: tuple[object, object]) -> None:
    _, catalog_path = demo_paths
    catalog = SQLiteMetadataRepository(str(catalog_path), read_only=True)
    authorizer = PolicyAuthorizer(
        catalog=catalog,
        rules=[
            PolicyRule(
                effect=PolicyEffect.ALLOW,
                database="ecommerce_demo",
                schema_name="main",
                object_name="*",
            ),
            PolicyRule(
                effect=PolicyEffect.DENY,
                database="ecommerce_demo",
                schema_name="main",
                object_name="payments",
            ),
        ],
    )
    validator = SQLValidator(dialect="sqlite")
    validated = validator.validate("SELECT * FROM payments")
    with pytest.raises(AuthorizationError):
        authorizer.authorize_tables(database="ecommerce_demo", tables=validated.tables)


def test_resource_limits_enforced(
    demo_runtime: tuple[DiscoveryService, QueryExecutor, StructuredAuditLogger],
) -> None:
    _, executor, _ = demo_runtime
    res = executor.execute("SELECT order_item_id, line_total FROM order_items", limit=3)
    assert res.row_count == 3
    assert res.truncated is True

    with pytest.raises(ExecutionError) as exc_info:
        enforce_payload_limit([{"payload": "x" * 2048}], max_payload_bytes=512)
    assert exc_info.value.error_code == "PAYLOAD_TOO_LARGE"


@pytest.mark.parametrize(
    "bad_tsql",
    [
        "SELECT * FROM dbo.orders WITH (UPDLOCK)",
        "SELECT * FROM dbo.orders WITH (XLOCK)",
        "SELECT * FROM dbo.orders WITH (HOLDLOCK)",
        "SELECT * FROM dbo.orders WITH (TABLOCKX)",
        "SELECT * FROM dbo.orders WITH (ROWLOCK)",
        "SELECT * FROM dbo.orders WITH (READPAST)",
        "SELECT * FROM dbo.orders WITH (NOLOCK, UPDLOCK)",
        "WITH cte AS (SELECT * FROM dbo.orders WITH (HOLDLOCK)) SELECT * FROM cte",
    ],
)
def test_tsql_locking_hints_rejected(bad_tsql: str) -> None:
    validator = SQLValidator(dialect="tsql", require_schema_qualification=True, default_schema="dbo")
    with pytest.raises(SQLValidationError) as exc_info:
        validator.validate(bad_tsql)
    assert exc_info.value.error_code == "FORBIDDEN_LOCK_HINT"


def test_tsql_ordinary_and_nolock_select_accepted() -> None:
    validator = SQLValidator(dialect="tsql", require_schema_qualification=True, default_schema="dbo")
    res1 = validator.validate("SELECT TOP 10 order_id, total_amount FROM dbo.orders WHERE status = 'completed'")
    assert len(res1.tables) == 1
    res2 = validator.validate("SELECT order_id FROM dbo.orders WITH (NOLOCK)")
    assert res2.tables[0].table_name == "orders"
