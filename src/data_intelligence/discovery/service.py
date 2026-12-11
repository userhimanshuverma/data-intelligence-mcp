"""Application service for metadata discovery, schema inspection, and context retrieval."""

from __future__ import annotations

from typing import Any

from data_intelligence.core.exceptions import CatalogError
from data_intelligence.core.interfaces import MetadataRepository
from data_intelligence.core.models import DatasetClassification


class DiscoveryService:
    """Provides deterministic metadata search, schema details, relationships, and KPI context."""

    def __init__(self, catalog: MetadataRepository) -> None:
        self._catalog = catalog

    def search_tables(
        self,
        query: str = "",
        *,
        database: str | None = None,
        schema_name: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        bounded_limit = max(1, min(limit, 200))
        objects = self._catalog.search_objects(
            query,
            database=database,
            schema_name=schema_name,
            limit=bounded_limit,
        )
        return {
            "status": "success",
            "query": query,
            "count": len(objects),
            "tables": [
                {
                    "database": obj.database,
                    "schema_name": obj.schema_name,
                    "name": obj.name,
                    "qualified_name": obj.qualified_name,
                    "object_type": obj.object_type.value,
                    "classification": obj.classification.value,
                    "queryable": obj.classification == DatasetClassification.APPROVED,
                    "description": obj.description,
                    "column_count": len(obj.columns),
                }
                for obj in objects
            ],
        }

    def get_table_schema(
        self,
        table_name: str,
        *,
        database: str | None = None,
        schema_name: str | None = None,
    ) -> dict[str, Any]:
        try:
            obj = self._catalog.get_object(
                table_name,
                database=database,
                schema_name=schema_name,
            )
        except CatalogError as exc:
            return exc.to_dict()
        if obj is None:
            return {
                "status": "error",
                "error_code": "OBJECT_NOT_FOUND",
                "error": f"Object '{table_name}' was not found in the metadata catalog.",
            }
        return {
            "status": "success",
            "database": obj.database,
            "schema_name": obj.schema_name,
            "name": obj.name,
            "qualified_name": obj.qualified_name,
            "object_type": obj.object_type.value,
            "classification": obj.classification.value,
            "queryable": obj.classification == DatasetClassification.APPROVED,
            "description": obj.description,
            "business_definition": obj.business_definition,
            "columns": [col.model_dump() for col in obj.columns],
        }

    def get_table_relationships(
        self,
        table_name: str,
        *,
        database: str | None = None,
        schema_name: str | None = None,
    ) -> dict[str, Any]:
        rels = self._catalog.get_relationships(
            table_name,
            database=database,
            schema_name=schema_name,
        )
        return {
            "status": "success",
            "table_name": table_name,
            "count": len(rels),
            "relationships": [r.model_dump() for r in rels],
        }

    def search_metrics(self, query: str = "", *, limit: int = 20) -> dict[str, Any]:
        bounded_limit = max(1, min(limit, 100))
        metrics = self._catalog.search_metrics(query, limit=bounded_limit)
        return {
            "status": "success",
            "query": query,
            "count": len(metrics),
            "metrics": [m.model_dump() for m in metrics],
        }

    def retrieve_database_context(
        self,
        question: str,
        *,
        database: str | None = None,
        max_tables: int = 6,
        max_metrics: int = 5,
    ) -> dict[str, Any]:
        objects = self._catalog.search_objects(question, database=database, limit=max_tables)
        if not objects:
            objects = self._catalog.list_objects(database=database)[:max_tables]

        metrics = self._catalog.search_metrics(question, limit=max_metrics)
        relationships = []
        seen_rels: set[tuple[str, str, str, str]] = set()
        for obj in objects:
            for rel in self._catalog.get_relationships(
                obj.name, database=obj.database, schema_name=obj.schema_name
            ):
                key = (rel.source_table, rel.source_column, rel.target_table, rel.target_column)
                if key not in seen_rels:
                    seen_rels.add(key)
                    relationships.append(rel.model_dump())

        return {
            "status": "success",
            "question": question,
            "relevant_objects": [
                {
                    "qualified_name": obj.qualified_name,
                    "object_type": obj.object_type.value,
                    "classification": obj.classification.value,
                    "queryable": obj.classification == DatasetClassification.APPROVED,
                    "description": obj.description,
                    "business_definition": obj.business_definition,
                    "columns": [c.name for c in obj.columns],
                }
                for obj in objects
            ],
            "relevant_metrics": [m.model_dump() for m in metrics],
            "relationships": relationships,
        }
