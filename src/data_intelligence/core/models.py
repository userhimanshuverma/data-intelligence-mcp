"""Core Pydantic domain models shared across metadata, governance, SQL, and MCP layers."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class ObjectType(StrEnum):
    TABLE = "table"
    VIEW = "view"


class DatasetClassification(StrEnum):
    APPROVED = "approved"
    DISCOVERY_ONLY = "discovery_only"
    RESTRICTED = "restricted"


class PolicyEffect(StrEnum):
    ALLOW = "allow"
    DENY = "deny"


class ColumnMetadata(BaseModel):
    name: str
    data_type: str
    nullable: bool = True
    is_primary_key: bool = False
    is_foreign_key: bool = False
    description: str = ""
    business_definition: str = ""


class DatabaseObject(BaseModel):
    database: str
    schema_name: str = "main"
    name: str
    object_type: ObjectType = ObjectType.TABLE
    classification: DatasetClassification = DatasetClassification.DISCOVERY_ONLY
    description: str = ""
    business_definition: str = ""
    tags: list[str] = Field(default_factory=list)
    columns: list[ColumnMetadata] = Field(default_factory=list)

    @property
    def qualified_name(self) -> str:
        return f"{self.schema_name}.{self.name}"


class Relationship(BaseModel):
    database: str
    source_schema: str
    source_table: str
    source_column: str
    target_schema: str
    target_table: str
    target_column: str
    cardinality: str = "many_to_one"
    description: str = ""


class MetricDefinition(BaseModel):
    name: str
    description: str
    business_meaning: str
    calculation_rule: str
    numerator: str = ""
    denominator: str = ""
    source_objects: list[str] = Field(default_factory=list)
    required_filters: list[str] = Field(default_factory=list)
    aggregation_rule: str = ""
    time_grain: str = ""
    dimensions: list[str] = Field(default_factory=list)
    owner: str = ""
    provenance: str = "documented"


class PolicyRule(BaseModel):
    effect: PolicyEffect
    database: str = "*"
    schema_name: str = "*"
    object_name: str = "*"
    object_type: str = "*"
    reason: str = ""


class AccessDecision(BaseModel):
    allowed: bool
    reason: str
    matched_rule: PolicyRule | None = None
    denied_targets: list[str] = Field(default_factory=list)


class QueryResult(BaseModel):
    status: str = "success"
    database: str
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool = False
    duration_ms: float


class AuditEvent(BaseModel):
    request_id: str
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    database: str
    status: str
    query_fingerprint: str
    duration_ms: float
    row_count: int = 0
    error_category: str | None = None
    error_code: str | None = None
    authorization_outcome: str = "unknown"
