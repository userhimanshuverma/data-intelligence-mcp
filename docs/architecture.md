# Architecture Overview

`data_intelligence` separates responsibilities into focused layers:

- **`core/`**: Pydantic domain models (`DatabaseObject`, `MetricDefinition`, `PolicyRule`, `QueryResult`, `AuditEvent`), protocol interfaces, typed exceptions, and adapter registry.
- **`metadata/`**: `SQLiteMetadataRepository` for storing and querying objects, columns, relationships, and KPI definitions, plus `sample_ecommerce.py` for the local synthetic demo.
- **`discovery/`**: `DiscoveryService` providing deterministic keyword/metadata ranking, schema inspection, relationship resolution, and bundled context retrieval.
- **`governance/`**: `PolicyAuthorizer` enforcing default-deny access control across database, schema, table, and view scopes.
- **`sql/`**: `SQLValidator` (SQLGlot AST parser), `QueryLimits` (row/payload/timeout caps), and `QueryExecutor` (pipeline orchestrator).
- **`adapters/`**: Dialect-specific read-only adapters (`SQLiteAdapter`, `PostgreSQLAdapter`, `SQLServerAdapter`).
- **`audit/`**: `StructuredAuditLogger` emitting JSON audit events with literal-redacted SHA-256 query fingerprints.
- **`mcp/` & `cli/`**: Thin `FastMCP` tool bindings and standalone JSON-RPC Streamable HTTP CLI client.
