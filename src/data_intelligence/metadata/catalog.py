"""SQLite-backed metadata catalog repository."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from data_intelligence.core.exceptions import CatalogError
from data_intelligence.core.models import (
    ColumnMetadata,
    DatabaseObject,
    DatasetClassification,
    MetricDefinition,
    ObjectType,
    Relationship,
)


class SQLiteMetadataRepository:
    """Stores and queries database objects, columns, relationships, and metrics in SQLite."""

    def __init__(self, db_path: str | Path, *, read_only: bool = True) -> None:
        self.db_path = Path(db_path)
        self.read_only = read_only

    def _connect(self, *, write: bool = False) -> sqlite3.Connection:
        if write:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.db_path)
        else:
            if not self.db_path.exists():
                raise CatalogError(
                    f"Metadata catalog not found at '{self.db_path}'. "
                    "Run scripts/generate_sample_catalog.py or point DI_CATALOG_PATH to a catalog.",
                    error_code="CATALOG_NOT_FOUND",
                )
            if self.read_only:
                uri = f"file:{self.db_path.resolve().as_posix()}?mode=ro"
                conn = sqlite3.connect(uri, uri=True)
            else:
                conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def init_schema(self) -> None:
        """Create catalog tables if they do not exist."""
        with self._connect(write=True) as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS objects (
                    database TEXT NOT NULL,
                    schema_name TEXT NOT NULL,
                    name TEXT NOT NULL,
                    object_type TEXT NOT NULL,
                    classification TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    business_definition TEXT NOT NULL DEFAULT '',
                    tags_json TEXT NOT NULL DEFAULT '[]',
                    PRIMARY KEY (database, schema_name, name)
                );

                CREATE TABLE IF NOT EXISTS columns (
                    database TEXT NOT NULL,
                    schema_name TEXT NOT NULL,
                    object_name TEXT NOT NULL,
                    name TEXT NOT NULL,
                    data_type TEXT NOT NULL,
                    nullable INTEGER NOT NULL DEFAULT 1,
                    is_primary_key INTEGER NOT NULL DEFAULT 0,
                    is_foreign_key INTEGER NOT NULL DEFAULT 0,
                    description TEXT NOT NULL DEFAULT '',
                    business_definition TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (database, schema_name, object_name, name),
                    FOREIGN KEY (database, schema_name, object_name)
                        REFERENCES objects (database, schema_name, name)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS relationships (
                    database TEXT NOT NULL,
                    source_schema TEXT NOT NULL,
                    source_table TEXT NOT NULL,
                    source_column TEXT NOT NULL,
                    target_schema TEXT NOT NULL,
                    target_table TEXT NOT NULL,
                    target_column TEXT NOT NULL,
                    cardinality TEXT NOT NULL DEFAULT 'many_to_one',
                    description TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (
                        database, source_schema, source_table, source_column,
                        target_schema, target_table, target_column
                    )
                );

                CREATE TABLE IF NOT EXISTS metrics (
                    name TEXT PRIMARY KEY,
                    description TEXT NOT NULL,
                    business_meaning TEXT NOT NULL,
                    calculation_rule TEXT NOT NULL,
                    numerator TEXT NOT NULL DEFAULT '',
                    denominator TEXT NOT NULL DEFAULT '',
                    source_objects_json TEXT NOT NULL DEFAULT '[]',
                    required_filters_json TEXT NOT NULL DEFAULT '[]',
                    aggregation_rule TEXT NOT NULL DEFAULT '',
                    time_grain TEXT NOT NULL DEFAULT '',
                    dimensions_json TEXT NOT NULL DEFAULT '[]',
                    owner TEXT NOT NULL DEFAULT '',
                    provenance TEXT NOT NULL DEFAULT 'documented'
                );
                """
            )

    def upsert_object(self, obj: DatabaseObject) -> None:
        """Insert or replace a database object and its columns."""
        with self._connect(write=True) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO objects (
                    database, schema_name, name, object_type, classification,
                    description, business_definition, tags_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    obj.database,
                    obj.schema_name,
                    obj.name,
                    obj.object_type.value,
                    obj.classification.value,
                    obj.description,
                    obj.business_definition,
                    json.dumps(obj.tags),
                ),
            )
            conn.execute(
                "DELETE FROM columns WHERE database = ? AND schema_name = ? AND object_name = ?",
                (obj.database, obj.schema_name, obj.name),
            )
            for col in obj.columns:
                conn.execute(
                    """
                    INSERT INTO columns (
                        database, schema_name, object_name, name, data_type,
                        nullable, is_primary_key, is_foreign_key, description, business_definition
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        obj.database,
                        obj.schema_name,
                        obj.name,
                        col.name,
                        col.data_type,
                        int(col.nullable),
                        int(col.is_primary_key),
                        int(col.is_foreign_key),
                        col.description,
                        col.business_definition,
                    ),
                )

    def upsert_relationship(self, rel: Relationship) -> None:
        """Insert or replace a relationship definition."""
        with self._connect(write=True) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO relationships (
                    database, source_schema, source_table, source_column,
                    target_schema, target_table, target_column, cardinality, description
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rel.database,
                    rel.source_schema,
                    rel.source_table,
                    rel.source_column,
                    rel.target_schema,
                    rel.target_table,
                    rel.target_column,
                    rel.cardinality,
                    rel.description,
                ),
            )

    def upsert_metric(self, metric: MetricDefinition) -> None:
        """Insert or replace a business metric definition."""
        with self._connect(write=True) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO metrics (
                    name, description, business_meaning, calculation_rule,
                    numerator, denominator, source_objects_json, required_filters_json,
                    aggregation_rule, time_grain, dimensions_json, owner, provenance
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    metric.name,
                    metric.description,
                    metric.business_meaning,
                    metric.calculation_rule,
                    metric.numerator,
                    metric.denominator,
                    json.dumps(metric.source_objects),
                    json.dumps(metric.required_filters),
                    metric.aggregation_rule,
                    metric.time_grain,
                    json.dumps(metric.dimensions),
                    metric.owner,
                    metric.provenance,
                ),
            )

    def _hydrate_object(self, conn: sqlite3.Connection, row: sqlite3.Row) -> DatabaseObject:
        col_rows = conn.execute(
            """
            SELECT name, data_type, nullable, is_primary_key, is_foreign_key,
                   description, business_definition
            FROM columns
            WHERE database = ? AND schema_name = ? AND object_name = ?
            ORDER BY rowid
            """,
            (row["database"], row["schema_name"], row["name"]),
        ).fetchall()
        columns = [
            ColumnMetadata(
                name=c["name"],
                data_type=c["data_type"],
                nullable=bool(c["nullable"]),
                is_primary_key=bool(c["is_primary_key"]),
                is_foreign_key=bool(c["is_foreign_key"]),
                description=c["description"],
                business_definition=c["business_definition"],
            )
            for c in col_rows
        ]
        return DatabaseObject(
            database=row["database"],
            schema_name=row["schema_name"],
            name=row["name"],
            object_type=ObjectType(row["object_type"]),
            classification=DatasetClassification(row["classification"]),
            description=row["description"],
            business_definition=row["business_definition"],
            tags=json.loads(row["tags_json"]),
            columns=columns,
        )

    def list_objects(
        self,
        *,
        database: str | None = None,
        schema_name: str | None = None,
        include_restricted: bool = False,
    ) -> list[DatabaseObject]:
        clauses: list[str] = []
        params: list[str] = []
        if database:
            clauses.append("LOWER(database) = LOWER(?)")
            params.append(database)
        if schema_name:
            clauses.append("LOWER(schema_name) = LOWER(?)")
            params.append(schema_name)
        if not include_restricted:
            clauses.append("classification != ?")
            params.append(DatasetClassification.RESTRICTED.value)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM objects {where_sql} ORDER BY database, schema_name, name",  # noqa: S608
                params,
            ).fetchall()
            return [self._hydrate_object(conn, r) for r in rows]

    def search_objects(
        self,
        query: str,
        *,
        database: str | None = None,
        schema_name: str | None = None,
        limit: int = 20,
    ) -> list[DatabaseObject]:
        candidates = self.list_objects(database=database, schema_name=schema_name)
        tokens = [t.lower() for t in query.split() if t.strip()]
        if not tokens:
            return candidates[:limit]

        scored: list[tuple[int, DatabaseObject]] = []
        for obj in candidates:
            haystack = " ".join(
                [
                    obj.name,
                    obj.description,
                    obj.business_definition,
                    " ".join(obj.tags),
                    " ".join(f"{c.name} {c.description}" for c in obj.columns),
                ]
            ).lower()
            score = sum(3 if tok in obj.name.lower() else 1 for tok in tokens if tok in haystack)
            if score > 0:
                scored.append((score, obj))
        scored.sort(key=lambda item: (-item[0], item[1].name))
        return [obj for _, obj in scored[:limit]]

    def get_object(
        self,
        object_name: str,
        *,
        database: str | None = None,
        schema_name: str | None = None,
    ) -> DatabaseObject | None:
        target_schema = schema_name
        target_name = object_name
        if "." in object_name and target_schema is None:
            target_schema, target_name = object_name.split(".", 1)

        clauses = ["LOWER(name) = LOWER(?)"]
        params: list[str] = [target_name]
        if database:
            clauses.append("LOWER(database) = LOWER(?)")
            params.append(database)
        if target_schema:
            clauses.append("LOWER(schema_name) = LOWER(?)")
            params.append(target_schema)

        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM objects WHERE {' AND '.join(clauses)}",  # noqa: S608
                params,
            ).fetchall()
            if not rows:
                return None
            if len(rows) > 1:
                matches = ", ".join(f"{r['schema_name']}.{r['name']}" for r in rows)
                raise CatalogError(
                    f"Ambiguous object '{object_name}' matched multiple schemas ({matches}). Specify schema_name.",
                    error_code="AMBIGUOUS_OBJECT",
                )
            return self._hydrate_object(conn, rows[0])

    def get_relationships(
        self,
        object_name: str,
        *,
        database: str | None = None,
        schema_name: str | None = None,
    ) -> list[Relationship]:
        target_schema = schema_name
        target_name = object_name
        if "." in object_name and target_schema is None:
            target_schema, target_name = object_name.split(".", 1)

        clauses = ["(LOWER(source_table) = LOWER(?) OR LOWER(target_table) = LOWER(?))"]
        params: list[str] = [target_name, target_name]
        if database:
            clauses.append("LOWER(database) = LOWER(?)")
            params.append(database)
        if target_schema:
            clauses.append("(LOWER(source_schema) = LOWER(?) OR LOWER(target_schema) = LOWER(?))")
            params.extend([target_schema, target_schema])

        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM relationships WHERE {' AND '.join(clauses)}",  # noqa: S608
                params,
            ).fetchall()
            return [
                Relationship(
                    database=r["database"],
                    source_schema=r["source_schema"],
                    source_table=r["source_table"],
                    source_column=r["source_column"],
                    target_schema=r["target_schema"],
                    target_table=r["target_table"],
                    target_column=r["target_column"],
                    cardinality=r["cardinality"],
                    description=r["description"],
                )
                for r in rows
            ]

    def search_metrics(self, query: str = "", *, limit: int = 20) -> list[MetricDefinition]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM metrics ORDER BY name").fetchall()
        metrics = [
            MetricDefinition(
                name=r["name"],
                description=r["description"],
                business_meaning=r["business_meaning"],
                calculation_rule=r["calculation_rule"],
                numerator=r["numerator"],
                denominator=r["denominator"],
                source_objects=json.loads(r["source_objects_json"]),
                required_filters=json.loads(r["required_filters_json"]),
                aggregation_rule=r["aggregation_rule"],
                time_grain=r["time_grain"],
                dimensions=json.loads(r["dimensions_json"]),
                owner=r["owner"],
                provenance=r["provenance"],
            )
            for r in rows
        ]
        tokens = [t.lower() for t in query.split() if t.strip()]
        if not tokens:
            return metrics[:limit]
        matched = [
            m
            for m in metrics
            if any(
                tok in f"{m.name} {m.description} {m.business_meaning}".lower() for tok in tokens
            )
        ]
        return matched[:limit]
