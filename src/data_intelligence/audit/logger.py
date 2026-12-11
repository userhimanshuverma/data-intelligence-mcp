"""Structured JSON audit logger with literal-masked SQL fingerprinting."""

from __future__ import annotations

import hashlib
import logging

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

from data_intelligence.core.models import AuditEvent


def fingerprint_sql(sql: str, *, dialect: str = "sqlite") -> str:
    """Return a stable SHA-256 fingerprint of SQL structure with literals redacted."""
    normalized = sql.strip()
    try:
        tree = sqlglot.parse_one(normalized, read=dialect)
        for literal in tree.find_all(exp.Literal):
            literal.replace(exp.Placeholder())
        canonical = tree.sql(dialect=dialect)
    except ParseError:
        canonical = " ".join(normalized.split())
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


class StructuredAuditLogger:
    """Records structured AuditEvent instances in memory and to Python logging."""

    def __init__(self, logger_name: str = "data_intelligence.audit") -> None:
        self._logger = logging.getLogger(logger_name)
        self._events: list[AuditEvent] = []

    def record(self, event: AuditEvent) -> None:
        self._events.append(event)
        self._logger.info("AUDIT %s", event.model_dump_json())

    @property
    def events(self) -> list[AuditEvent]:
        return list(self._events)
