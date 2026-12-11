"""Read-only SQLite adapter for local demonstrations and embedded datasets."""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from data_intelligence.adapters.base import rows_to_dicts
from data_intelligence.core.exceptions import AdapterError, ExecutionError
from data_intelligence.core.models import (
    ColumnMetadata,
    DatabaseObject,
    DatasetClassification,
    ObjectType,
)


class SQLiteAdapter:
    """Executes read-only queries and inspects schemas against a SQLite database."""

    def __init__(self, db_path: str | Path, *, database_id: str = "sqlite_db") -> None:
        self._db_path = Path(db_path)
        self._database_id = database_id

    @property
    def dialect(self) -> str:
        return "sqlite"

    @property
    def database_id(self) -> str:
        return self._database_id

    def _connect(self) -> sqlite3.Connection:
        if not self._db_path.exists():
            raise AdapterError(
                f"SQLite database not found at '{self._db_path}'.",
                error_code="DATABASE_NOT_FOUND",
            )
        uri = f"file:{self._db_path.resolve().as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        conn.execute("PRAGMA query_only = ON")
        return conn

    def execute_readonly(
        self,
        sql: str,
        *,
        params: Sequence[Any] | dict[str, Any] | None = None,
        max_rows: int = 500,
        timeout_seconds: float = 15.0,
    ) -> tuple[list[str], list[dict[str, Any]], bool]:
        deadline = time.monotonic() + timeout_seconds

        def _progress() -> int:
            return 1 if time.monotonic() > deadline else 0

        try:
            with self._connect() as conn:
                conn.set_progress_handler(_progress, 10000)
                cursor = conn.cursor()
                if params is not None:
                    cursor.execute(sql, params)
                else:
                    cursor.execute(sql)
                columns = [desc[0] for desc in (cursor.description or [])]
                raw_rows = cursor.fetchmany(max_rows + 1)
                dict_rows, truncated = rows_to_dicts(columns, raw_rows, max_rows)
                return columns, dict_rows, truncated
        except sqlite3.OperationalError as exc:
            if "interrupted" in str(exc).lower():
                raise ExecutionError(
                    f"Query exceeded timeout of {timeout_seconds:g}s.",
                    error_code="QUERY_TIMEOUT",
                ) from exc
            raise ExecutionError(
                f"SQLite execution error: {exc}", error_code="SQL_EXECUTION_ERROR"
            ) from exc
        except sqlite3.Error as exc:
            raise ExecutionError(
                f"SQLite execution error: {exc}", error_code="SQL_EXECUTION_ERROR"
            ) from exc

    def inspect_objects(self) -> list[DatabaseObject]:
        objects: list[DatabaseObject] = []
        with self._connect() as conn:
            entries = conn.execute(
                """
                SELECT name, type FROM sqlite_master
                WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%'
                ORDER BY type, name
                """
            ).fetchall()
            for name, obj_type_str in entries:
                safe_name = name.replace('"', '""')
                fk_cols = {
                    row[3]
                    for row in conn.execute(f'PRAGMA foreign_key_list("{safe_name}")').fetchall()
                }
                col_rows = conn.execute(f'PRAGMA table_info("{safe_name}")').fetchall()
                columns = [
                    ColumnMetadata(
                        name=col[1],
                        data_type=col[2] or "TEXT",
                        nullable=not bool(col[3]),
                        is_primary_key=bool(col[5]),
                        is_foreign_key=col[1] in fk_cols,
                    )
                    for col in col_rows
                ]
                objects.append(
                    DatabaseObject(
                        database=self._database_id,
                        schema_name="main",
                        name=name,
                        object_type=ObjectType(obj_type_str),
                        classification=DatasetClassification.DISCOVERY_ONLY,
                        columns=columns,
                    )
                )
        return objects

    def close(self) -> None:
        return None
