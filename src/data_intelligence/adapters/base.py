"""Shared helpers for database adapters."""

from __future__ import annotations

from typing import Any


def rows_to_dicts(
    columns: list[str],
    raw_rows: list[tuple[Any, ...]],
    max_rows: int,
) -> tuple[list[dict[str, Any]], bool]:
    """Convert raw cursor tuples into dictionaries while enforcing max_rows."""
    truncated = len(raw_rows) > max_rows
    sliced = raw_rows[:max_rows]
    dict_rows = [dict(zip(columns, row, strict=False)) for row in sliced]
    return dict_rows, truncated
