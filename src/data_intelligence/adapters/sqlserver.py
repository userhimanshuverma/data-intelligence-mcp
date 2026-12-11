"""Read-only Microsoft SQL Server adapter (requires optional 'sqlserver' extra)."""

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


class SQLServerAdapter:
    """Executes read-only T-SQL queries against SQL Server via pymssql."""

    def __init__(
        self,
        *,
        host: str,
        port: int = 1433,
        database: str,
        user: str,
        password: str,
        database_id: str | None = None,
        connect_timeout_seconds: float = 10.0,
    ) -> None:
        if not host or not database or not user or not password:
            raise AdapterError(
                "SQL Server host, database, user, and password are required.",
                error_code="MISSING_CONFIGURATION",
            )
        self._host = host
        self._port = port
        self._database = database
        self._user = user
        self._password = password
        self._database_id = database_id or database
        self._connect_timeout = int(connect_timeout_seconds)

    @property
    def dialect(self) -> str:
        return "tsql"

    @property
    def database_id(self) -> str:
        return self._database_id

    def _connect(self, *, query_timeout_seconds: float) -> Any:
        try:
            import pymssql  # type: ignore[import-not-found]
        except ImportError as exc:
            raise AdapterError(
                "SQL Server adapter requires 'pymssql'. Install with: pip install 'data-intelligence-mcp[sqlserver]'",
                error_code="MISSING_DRIVER",
            ) from exc
        return pymssql.connect(
            server=self._host,
            port=self._port,
            user=self._user,
            password=self._password,
            database=self._database,
            login_timeout=self._connect_timeout,
            timeout=max(1, int(query_timeout_seconds)),
            appname="data-intelligence-mcp",
        )

    def execute_readonly(
        self,
        sql: str,
        *,
        params: Sequence[Any] | dict[str, Any] | None = None,
        max_rows: int = 500,
        timeout_seconds: float = 15.0,
    ) -> tuple[list[str], list[dict[str, Any]], bool]:
        try:
            with self._connect(query_timeout_seconds=timeout_seconds) as conn:
                with conn.cursor() as cur:
                    if params is not None:
                        cur.execute(sql, params)
                    else:
                        cur.execute(sql)
                    columns = [desc[0] for desc in (cur.description or [])]
                    raw_rows = cur.fetchmany(max_rows + 1)
                    dict_rows, truncated = rows_to_dicts(columns, raw_rows, max_rows)
                    return columns, dict_rows, truncated
        except AdapterError:
            raise
        except Exception as exc:
            raise ExecutionError(
                f"SQL Server execution failed: {type(exc).__name__}",
                error_code="SQL_EXECUTION_ERROR",
            ) from exc

    def inspect_objects(self) -> list[DatabaseObject]:
        sql = """
        SELECT t.TABLE_SCHEMA, t.TABLE_NAME, t.TABLE_TYPE,
               c.COLUMN_NAME, c.DATA_TYPE, c.IS_NULLABLE
        FROM INFORMATION_SCHEMA.TABLES t
        JOIN INFORMATION_SCHEMA.COLUMNS c
          ON t.TABLE_SCHEMA = c.TABLE_SCHEMA AND t.TABLE_NAME = c.TABLE_NAME
        WHERE t.TABLE_SCHEMA NOT IN ('sys', 'INFORMATION_SCHEMA')
        ORDER BY t.TABLE_SCHEMA, t.TABLE_NAME, c.ORDINAL_POSITION
        """
        _, rows, _ = self.execute_readonly(sql, max_rows=5000)
        grouped: dict[tuple[str, str, str], list[ColumnMetadata]] = {}
        for row in rows:
            key = (row["TABLE_SCHEMA"], row["TABLE_NAME"], row["TABLE_TYPE"])
            grouped.setdefault(key, []).append(
                ColumnMetadata(
                    name=row["COLUMN_NAME"],
                    data_type=row["DATA_TYPE"],
                    nullable=row["IS_NULLABLE"] == "YES",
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
