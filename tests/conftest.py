"""Shared pytest fixtures for isolated synthetic database and catalog testing."""

from __future__ import annotations

from pathlib import Path

import pytest

from data_intelligence.adapters.sqlite import SQLiteAdapter
from data_intelligence.audit.logger import StructuredAuditLogger
from data_intelligence.core.models import PolicyEffect, PolicyRule
from data_intelligence.discovery.service import DiscoveryService
from data_intelligence.governance.authorization import PolicyAuthorizer
from data_intelligence.metadata.catalog import SQLiteMetadataRepository
from data_intelligence.metadata.sample_ecommerce import (
    build_sample_ecommerce_db,
    build_sample_metadata_catalog,
)
from data_intelligence.sql.executor import QueryExecutor
from data_intelligence.sql.query_limits import QueryLimits
from data_intelligence.sql.validator import SQLValidator


@pytest.fixture()
def demo_paths(tmp_path: Path) -> tuple[Path, Path]:
    db_path = build_sample_ecommerce_db(tmp_path / "ecommerce_demo.db")
    catalog_path = build_sample_metadata_catalog(tmp_path / "metadata_catalog.db")
    return db_path, catalog_path


@pytest.fixture()
def demo_runtime(
    demo_paths: tuple[Path, Path],
) -> tuple[DiscoveryService, QueryExecutor, StructuredAuditLogger]:
    db_path, catalog_path = demo_paths
    catalog = SQLiteMetadataRepository(catalog_path, read_only=True)
    adapter = SQLiteAdapter(db_path, database_id="ecommerce_demo")
    validator = SQLValidator(
        dialect="sqlite", require_schema_qualification=False, default_schema="main"
    )
    authorizer = PolicyAuthorizer(
        catalog=catalog,
        rules=[
            PolicyRule(
                effect=PolicyEffect.ALLOW,
                database="ecommerce_demo",
                schema_name="main",
                object_name="*",
                object_type="*",
                reason="Allow approved demo objects.",
            )
        ],
        default_schema="main",
    )
    audit = StructuredAuditLogger()
    executor = QueryExecutor(
        adapter=adapter,
        validator=validator,
        authorizer=authorizer,
        audit_logger=audit,
        limits=QueryLimits(max_rows=50, max_payload_bytes=65_536, query_timeout_seconds=10.0),
    )
    discovery = DiscoveryService(catalog)
    return discovery, executor, audit
