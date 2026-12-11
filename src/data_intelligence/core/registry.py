"""In-memory registries for database adapters and metric definitions."""

from __future__ import annotations

from data_intelligence.core.interfaces import DatabaseAdapter


class AdapterRegistry:
    """Registry mapping logical database identifiers to active DatabaseAdapter instances."""

    def __init__(self) -> None:
        self._adapters: dict[str, DatabaseAdapter] = {}

    def register(self, adapter: DatabaseAdapter) -> None:
        self._adapters[adapter.database_id] = adapter

    def get(self, database_id: str) -> DatabaseAdapter | None:
        return self._adapters.get(database_id)

    def list_ids(self) -> list[str]:
        return sorted(self._adapters)

    def close_all(self) -> None:
        for adapter in self._adapters.values():
            adapter.close()
        self._adapters.clear()
