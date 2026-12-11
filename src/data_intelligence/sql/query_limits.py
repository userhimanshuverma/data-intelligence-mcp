"""Resource limits and payload-size enforcement for query results."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from data_intelligence.core.exceptions import ExecutionError


@dataclass(frozen=True)
class QueryLimits:
    max_rows: int = 500
    max_payload_bytes: int = 1_048_576
    query_timeout_seconds: float = 15.0
    connect_timeout_seconds: float = 10.0


def enforce_payload_limit(rows: list[dict[str, Any]], max_payload_bytes: int) -> int:
    """Serialize rows to measure UTF-8 JSON size and reject oversized payloads."""
    encoded = json.dumps(rows, default=str, ensure_ascii=False).encode("utf-8")
    size = len(encoded)
    if size > max_payload_bytes:
        raise ExecutionError(
            f"Query result payload ({size} bytes) exceeds maximum limit ({max_payload_bytes} bytes). "
            "Add filters or a smaller LIMIT.",
            error_code="PAYLOAD_TOO_LARGE",
        )
    return size
