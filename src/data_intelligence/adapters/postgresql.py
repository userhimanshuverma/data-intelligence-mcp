"""Read-only PostgreSQL adapter (requires optional 'postgres' extra)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from data_intelligence.adapters.base import rows_to_dicts
from data_intelligence.core.exceptions import AdapterError, ExecutionError
from data_intelligence.core.models import (
    ColumnMetadata,
    DatabaseObject,
    DatasetClassification,
    ObjectType,
)


class PostgreSQLAdapter:
    """Executes read-only queries against PostgreSQL via psycopg."""

    def __init__(
        self,
        dsn: str,
        *,
        database_id: str = "postgres_db",
        connect_timeout_seconds: float = 10.0,
    ) -> None:
        if not dsn:
            raise AdapterError("PostgreSQL DSN is required.", error_code="MISSING_CONFIGURATION")
        self._dsn = dsn
        self._database_id = database_id
        self._connect_timeout = int(connect_timeout_seconds)

    @property
    def dialect(self) -> str:
        return "postgres"

    @property
    def database_id(self) -> str:
        return self._database_id

    def _connect(self) -> Any:
        try:
            import psycopg  # type: ignore[import-not-found]
        except ImportError as exc:
            raise AdapterError(
                "PostgreSQL adapter requires 'psycopg'. Install with: pip install 'data-intelligence-mcp[postgres]'",
                error_code="MISSING_DRIVER",
            ) from exc
        conn = psycopg.connect(self._dsn, connect_timeout=self._connect_timeout)
        conn.read_only = True
        return conn

    def execute_readonly(
        self,
        sql: str,
        *,
        params: Sequence[Any] | dict[str, Any] | None = None,
        max_rows: int = 500,
        timeout_seconds: float = 15.0,
    ) -> tuple[list[str], list[dict[str, Any]], bool]:
        timeout_ms = max(1000, int(timeout_seconds * 1000))
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(f"SET LOCAL statement_timeout = {timeout_ms}")
                    cur.execute(sql, params or None)
                    columns = [desc[0] for desc in (cur.description or [])]
                    raw_rows = cur.fetchmany(max_rows + 1)
                    dict_rows, truncated = rows_to_dicts(columns, raw_rows, max_rows)
                    return columns, dict_rows, truncated
        except AdapterError:
            raise
        except Exception as exc:
            raise ExecutionError(
                f"PostgreSQL execution failed: {type(exc).__name__}: {exc}",
                error_code="SQL_EXECUTION_ERROR",
            ) from exc

    def inspect_objects(self) -> list[DatabaseObject]:
        sql = """
        SELECT table_schema, table_name, table_type, column_name, data_type, is_nullable
        FROM information_schema.columns
        JOIN information_schema.tables USING (table_schema, table_name)
        WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
        ORDER BY table_schema, table_name, ordinal_position
        """
        _, rows, _ = self.execute_readonly(sql, max_rows=5000)
        grouped: dict[tuple[str, str, str], list[ColumnMetadata]] = {}
        for row in rows:
            key = (row["table_schema"], row["table_name"], row["table_type"])
            grouped.setdefault(key, []).append(
                ColumnMetadata(
                    name=row["column_name"],
                    data_type=row["data_type"],
                    nullable=row["is_nullable"] == "YES",
                )
            )
        return [
            DatabaseObject(
                database=self._database_id,
                schema_name=schema_name,
                name=name,
                object_type=ObjectType.VIEW if "VIEW" in t_type.upper() else ObjectType.TABLE,
                classification=DatasetClassification.DISCOVERY_ONLY,
                columns=cols,
            )
            for (schema_name, name, t_type), cols in grouped.items()
        ]

    def close(self) -> None:
        return None
