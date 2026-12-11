"""Controlled SQL execution pipeline: validate -> authorize -> execute -> limit -> audit."""

from __future__ import annotations

import time
import uuid

from data_intelligence.audit.logger import fingerprint_sql
from data_intelligence.core.exceptions import DataIntelligenceError
from data_intelligence.core.interfaces import AuditLoggerProtocol, DatabaseAdapter
from data_intelligence.core.models import AuditEvent, QueryResult
from data_intelligence.governance.authorization import PolicyAuthorizer
from data_intelligence.sql.query_limits import QueryLimits, enforce_payload_limit
from data_intelligence.sql.validator import SQLValidator


class QueryExecutor:
    """Orchestrates validated, policy-authorized, resource-bounded read-only SQL execution."""

    def __init__(
        self,
        *,
        adapter: DatabaseAdapter,
        validator: SQLValidator,
        authorizer: PolicyAuthorizer,
        audit_logger: AuditLoggerProtocol,
        limits: QueryLimits | None = None,
    ) -> None:
        self._adapter = adapter
        self._validator = validator
        self._authorizer = authorizer
        self._audit = audit_logger
        self._limits = limits or QueryLimits()

    def execute(self, sql: str, *, limit: int | None = None) -> QueryResult:
        request_id = uuid.uuid4().hex[:12]
        start = time.perf_counter()
        fp = fingerprint_sql(sql, dialect=self._adapter.dialect)
        effective_max_rows = min(limit, self._limits.max_rows) if limit else self._limits.max_rows
        auth_outcome = "not_evaluated"

        try:
            validated = self._validator.validate(sql)
            self._authorizer.authorize_tables(
                database=self._adapter.database_id,
                tables=validated.tables,
            )
            auth_outcome = "allowed"

            columns, rows, truncated = self._adapter.execute_readonly(
                validated.sql,
                max_rows=effective_max_rows,
                timeout_seconds=self._limits.query_timeout_seconds,
            )
            enforce_payload_limit(rows, self._limits.max_payload_bytes)
            duration_ms = round((time.perf_counter() - start) * 1000.0, 2)

            self._audit.record(
                AuditEvent(
                    request_id=request_id,
                    database=self._adapter.database_id,
                    status="success",
                    query_fingerprint=fp,
                    duration_ms=duration_ms,
                    row_count=len(rows),
                    authorization_outcome=auth_outcome,
                )
            )
            return QueryResult(
                database=self._adapter.database_id,
                columns=columns,
                rows=rows,
                row_count=len(rows),
                truncated=truncated,
                duration_ms=duration_ms,
            )
        except DataIntelligenceError as exc:
            duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
            if exc.error_category == "AUTHORIZATION":
                auth_outcome = "denied"
            elif exc.error_category == "VALIDATION":
                auth_outcome = "rejected_validation"
            self._audit.record(
                AuditEvent(
                    request_id=request_id,
                    database=self._adapter.database_id,
                    status="error",
                    query_fingerprint=fp,
                    duration_ms=duration_ms,
                    row_count=0,
                    error_category=exc.error_category,
                    error_code=exc.error_code,
                    authorization_outcome=auth_outcome,
                )
            )
            raise
