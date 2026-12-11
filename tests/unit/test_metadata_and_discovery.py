"""Unit tests for metadata catalog, models, KPI registry, and discovery service."""

from __future__ import annotations

from pathlib import Path

from data_intelligence.core.models import (
    ColumnMetadata,
    DatabaseObject,
    DatasetClassification,
    ObjectType,
)
from data_intelligence.discovery.service import DiscoveryService
from data_intelligence.metadata.catalog import SQLiteMetadataRepository


def test_catalog_upserts_and_hides_restricted(tmp_path: Path) -> None:
    repo = SQLiteMetadataRepository(tmp_path / "cat.db", read_only=False)
    repo.init_schema()
    repo.upsert_object(
        DatabaseObject(
            database="demo",
            schema_name="main",
            name="public_orders",
            object_type=ObjectType.TABLE,
            classification=DatasetClassification.APPROVED,
            columns=[ColumnMetadata(name="order_id", data_type="INTEGER", is_primary_key=True)],
        )
    )
    repo.upsert_object(
        DatabaseObject(
            database="demo",
            schema_name="main",
            name="secret_notes",
            object_type=ObjectType.TABLE,
            classification=DatasetClassification.RESTRICTED,
        )
    )

    visible = repo.list_objects(database="demo")
    assert [o.name for o in visible] == ["public_orders"]
    all_objs = repo.list_objects(database="demo", include_restricted=True)
    assert {o.name for o in all_objs} == {"public_orders", "secret_notes"}


def test_discovery_search_schema_relationships_and_metrics(
    demo_runtime: tuple[DiscoveryService, object, object],
) -> None:
    discovery, _, _ = demo_runtime

    tables_res = discovery.search_tables("revenue orders")
    assert tables_res["status"] == "success"
    names = [t["name"] for t in tables_res["tables"]]
    assert "orders" in names

    schema_res = discovery.get_table_schema("orders")
    assert schema_res["status"] == "success"
    assert schema_res["queryable"] is True
    assert any(c["name"] == "total_amount" for c in schema_res["columns"])

    inv_schema = discovery.get_table_schema("inventory")
    assert inv_schema["classification"] == "discovery_only"
    assert inv_schema["queryable"] is False

    rels = discovery.get_table_relationships("orders")
    assert rels["count"] >= 3

    metrics = discovery.search_metrics("Revenue")
    assert metrics["count"] >= 1
    assert any(m["name"] == "Monthly Revenue" for m in metrics["metrics"])

    ctx = discovery.retrieve_database_context("What is the monthly revenue and return rate?")
    assert ctx["status"] == "success"
    assert len(ctx["relevant_objects"]) >= 1
    assert len(ctx["relevant_metrics"]) >= 1
    assert len(ctx["relationships"]) >= 1


def test_multi_schema_ambiguity_reported_clearly(tmp_path: Path) -> None:
    repo = SQLiteMetadataRepository(tmp_path / "multi.db", read_only=False)
    repo.init_schema()
    for schema in ("sales", "archive"):
        repo.upsert_object(
            DatabaseObject(
                database="warehouse",
                schema_name=schema,
                name="orders",
                object_type=ObjectType.TABLE,
                classification=DatasetClassification.APPROVED,
            )
        )

    discovery = DiscoveryService(repo)
    ambiguous = discovery.get_table_schema("orders", database="warehouse")
    assert ambiguous["status"] == "error"
    assert ambiguous["error_code"] == "AMBIGUOUS_OBJECT"

    resolved = discovery.get_table_schema("orders", database="warehouse", schema_name="sales")
    assert resolved["status"] == "success"
    assert resolved["qualified_name"] == "sales.orders"
