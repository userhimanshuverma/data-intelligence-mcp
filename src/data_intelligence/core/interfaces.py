"""Abstract protocol interfaces for database adapters, metadata catalogs, and auditing."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol

from data_intelligence.core.models import (
    AuditEvent,
    DatabaseObject,
    MetricDefinition,
    Relationship,
)


class DatabaseAdapter(Protocol):
    """Dialect- and driver-agnostic read-only database adapter."""

    @property
    def dialect(self) -> str:
        """SQLGlot dialect name (e.g. 'sqlite', 'postgres', 'tsql')."""
        ...

    @property
    def database_id(self) -> str:
        """Logical database identifier."""
        ...

    def execute_readonly(
        self,
        sql: str,
        *,
        params: Sequence[Any] | dict[str, Any] | None = None,
        max_rows: int = 500,
        timeout_seconds: float = 15.0,
    ) -> tuple[list[str], list[dict[str, Any]], bool]:
        """Execute a validated read-only query and return (columns, rows, truncated)."""
        ...

    def inspect_objects(self) -> list[DatabaseObject]:
        """Inspect live tables and views for catalog ingestion."""
        ...

    def close(self) -> None:
        """Release underlying connections."""
        ...


class MetadataRepository(Protocol):
    """Read/query interface for the metadata catalog and metric registry."""

    def list_objects(
        self,
        *,
        database: str | None = None,
        schema_name: str | None = None,
        include_restricted: bool = False,
    ) -> list[DatabaseObject]: ...

    def search_objects(
        self,
        query: str,
        *,
        database: str | None = None,
        schema_name: str | None = None,
        limit: int = 20,
    ) -> list[DatabaseObject]: ...

    def get_object(
        self,
        object_name: str,
        *,
        database: str | None = None,
        schema_name: str | None = None,
    ) -> DatabaseObject | None: ...

    def get_relationships(
        self,
        object_name: str,
        *,
        database: str | None = None,
        schema_name: str | None = None,
    ) -> list[Relationship]: ...

    def search_metrics(self, query: str = "", *, limit: int = 20) -> list[MetricDefinition]: ...


class AuditLoggerProtocol(Protocol):
    """Structured audit event sink."""

    def record(self, event: AuditEvent) -> None: ...
