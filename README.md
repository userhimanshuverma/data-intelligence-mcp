# Data Intelligence MCP

An open-source, governed, metadata-driven data intelligence layer that enables AI assistants to discover schemas, apply documented business metrics, and run validated read-only SQL queries through the Model Context Protocol (MCP).

---

## 1. The Problem

Connecting an LLM directly to a database with a raw `run_sql(query)` tool creates severe operational and security risks:

- AI assistants hallucinate table names, join keys, and business metric formulas.
- Ad-hoc schema introspection against live production databases causes unnecessary load and lock contention.
- Unrestricted SQL execution risks data mutation, multi-statement injection, system-table enumeration, and unbounded result sets.

## 2. Why Basic Text-to-SQL Is Insufficient

Basic Text-to-SQL translates a prompt directly into SQL without an explicit governance or semantic layer. Enterprise analytics requires:

1. **Governed metadata discovery** decoupled from live query execution.
2. **Documented KPI definitions** (grain, numerator, denominator, required filters) so every client computes metrics consistently.
3. **Defense-in-depth query controls** (AST validation, default-deny authorization, row/payload limits, and structured audit logging).

## 3. What the Project Provides

- **Metadata Catalog (`SQLiteMetadataRepository`)**: Stores databases, schemas, tables, views, columns, primary/foreign keys, relationships, dataset classifications (`approved`, `discovery_only`, `restricted`), and business metric definitions.
- **Deterministic Discovery & Context Retrieval (`DiscoveryService`)**: Keyword/metadata search over tables, columns, relationships, and KPIs without touching live databases.
- **Dialect-Aware SQL AST Validator (`SQLValidator`)**: Uses `sqlglot` to allow only single read-only `SELECT` / set-operation queries (including CTEs) and reject DML, DDL, multi-statements, `SELECT ... INTO`, dangerous functions, and system catalogs.
- **Default-Deny Policy Authorization (`PolicyAuthorizer`)**: Enforces explicit `ALLOW` / `DENY` rules across database, schema, table, and view levels, while blocking `restricted` and unapproved `discovery_only` datasets from SQL execution.
- **Controlled Execution & Audit (`QueryExecutor`, `StructuredAuditLogger`)**: Enforces query/connect timeouts, `max_rows`, and `max_payload_bytes`, and records structured JSON audit events with literal-redacted SHA-256 query fingerprints.
- **Database Adapters**: Read-only `SQLiteAdapter` (built-in) plus optional `PostgreSQLAdapter` (`psycopg`) and `SQLServerAdapter` (`pymssql`).
- **FastMCP Server & Standalone CLI**: Exposes 6 MCP tools over Streamable HTTP or STDIO, paired with a standalone JSON CLI client (`di-mcp-cli`).

## 4. Architecture

```mermaid
flowchart TD
    User["User / Analyst"] --> Agent["AI Assistant / MCP Client / CLI"]
    Agent -->|"1. retrieve_database_context / search_*"| MCP["FastMCP Server (data_intelligence.mcp)"]
    MCP --> Discovery["DiscoveryService"]
    Discovery <-->|"Read-only SQLite"| Catalog[("Metadata Catalog & KPI Registry")]
    Agent -->|"2. execute_sql(sql)"| MCP
    MCP --> Exec["QueryExecutor"]
    Exec --> Val["1. SQLValidator (sqlglot AST)"]
    Val --> Auth["2. PolicyAuthorizer (default-deny)"]
    Auth --> Adapter["3. DatabaseAdapter (SQLite / PostgreSQL / SQL Server)"]
    Adapter --> Limits["4. Row, Timeout & Payload Limits"]
    Limits --> Audit["5. StructuredAuditLogger (SHA-256 fingerprint)"]
```

Additional technical documentation:
- [docs/architecture.md](./docs/architecture.md)
- [docs/security-model.md](./docs/security-model.md)
- [examples/sample_questions.md](./examples/sample_questions.md)

## 5. Security Model

Every `execute_sql` call passes through four sequential gates:

1. **AST Validation (`sqlglot`)**: Rejects empty SQL, syntax errors, multiple statements, DML/DDL/commands, `SELECT ... INTO`, cross-database three-part identifiers, forbidden functions (e.g., `load_extension`, `xp_cmdshell`, `pg_read_file`), and system tables/schemas (`sqlite_master`, `information_schema`, `pg_catalog`, `sys`).
2. **Policy Authorization (`PolicyAuthorizer`)**: Default-deny. Explicit `DENY` rules always override `ALLOW`. Discovering a table in metadata never grants query execution rights (`restricted` is hidden and denied; `discovery_only` is visible for context but denied unless explicitly permitted by an object-specific allow rule).
3. **Resource Limits (`QueryLimits`)**: Enforces `query_timeout_seconds`, `connect_timeout_seconds`, `max_rows`, and UTF-8 JSON `max_payload_bytes`.
4. **Audit Logging (`StructuredAuditLogger`)**: Logs every successful and rejected attempt (`request_id`, `timestamp`, `database`, `status`, `query_fingerprint`, `duration_ms`, `row_count`, `error_category`, `error_code`, `authorization_outcome`).

## 6. Supported Databases

| Backend | Dialect (`sqlglot`) | Status | Notes |
|---|---|---|---|
| **SQLite** | `sqlite` | **Implemented & Tested** | Built-in (`?mode=ro`, `PRAGMA query_only = ON`, progress-handler timeout). Used for the synthetic e-commerce demo. |
| **PostgreSQL** | `postgres` | **Implemented (Optional Extra)** | Requires `pip install "data-intelligence-mcp[postgres]"` (`psycopg`). Sets `conn.read_only = True` and `statement_timeout`. Not integration-tested against a live PostgreSQL server in this repo. |
| **SQL Server** | `tsql` | **Implemented (Optional Extra)** | Requires `pip install "data-intelligence-mcp[sqlserver]"` (`pymssql`). Not integration-tested against a live SQL Server instance in this repo. |

## 7. Installation

Requires **Python 3.11+**.

```bash
git clone https://github.com/userhimanshuverma/data-intelligence-mcp.git
cd data-intelligence-mcp
uv sync --extra dev
```

Or with `pip`:

```bash
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

## 8. Configuration

Copy `.env.example` to `.env` (never commit `.env`) and adjust as needed. All settings use the `DI_` prefix:

| Variable | Default | Description |
|---|---|---|
| `DI_SERVER_HOST` / `DI_SERVER_PORT` | `127.0.0.1` / `8080` | MCP Streamable HTTP bind address |
| `DI_TRANSPORT` | `streamable-http` | `streamable-http` or `stdio` |
| `DI_DB_BACKEND` / `DI_DB_ID` | `sqlite` / `ecommerce_demo` | Active database backend (`sqlite`, `postgresql`, `sqlserver`) |
| `DI_SQLITE_PATH` | `./examples/sample_data/ecommerce_demo.db` | SQLite database path |
| `DI_CATALOG_PATH` | `./examples/sample_data/metadata_catalog.db` | Metadata catalog SQLite path |
| `DI_REQUIRE_SCHEMA_QUALIFICATION` | `false` | Require `schema.table` in SQL queries |
| `DI_MAX_ROWS` / `DI_MAX_PAYLOAD_BYTES` | `500` / `1048576` | Row and JSON payload caps |
| `DI_QUERY_TIMEOUT_SECONDS` | `15` | Query execution timeout |
| `DI_MCP_SERVER_URL` | `http://127.0.0.1:8080/mcp` | CLI target URL |

## 9. Starting the Server

First generate the synthetic e-commerce demonstration database and metadata catalog:

```bash
uv run python scripts/generate_sample_catalog.py
```

Then start the MCP server:

```bash
uv run python -m data_intelligence.main
# or: uv run di-mcp-server
```

## 10. Connecting an MCP Client

Point any Streamable HTTP MCP client at `http://127.0.0.1:8080/mcp`, or run with `DI_TRANSPORT=stdio` for STDIO clients. Exposed tools:

1. `retrieve_database_context` — retrieve ranked objects, documented metrics, and relationships for a question.
2. `search_tables` — keyword search across cataloged tables and views.
3. `get_table_schema` — inspect columns, types, keys, descriptions, and query eligibility.
4. `get_table_relationships` — inspect documented join paths.
5. `search_metrics` — search KPI definitions (grain, numerator, denominator, required filters).
6. `execute_sql` — validate, authorize, and execute a single read-only SQL `SELECT` query.

## 11. Using the CLI

The CLI writes pure JSON to `stdout` and diagnostics to `stderr`:

```bash
uv run di-mcp-cli --list-tools
uv run di-mcp-cli --schema execute_sql
uv run di-mcp-cli --call retrieve_database_context --args '{"question": "What is our monthly revenue?"}'
uv run di-mcp-cli --call execute_sql --args '{"sql": "SELECT order_month, gross_revenue FROM vw_monthly_sales_summary ORDER BY order_month"}'
```

## 12. Running Sample Analytical Questions

See [examples/sample_questions.md](./examples/sample_questions.md) for synthetic e-commerce questions, expected KPIs (`Monthly Revenue`, `Average Order Value`, `Customer Retention Rate`, `Product Return Rate`, `Repeat Purchase Rate`), and example SQL queries.

## 13. Running Tests

```bash
uv run ruff check src tests scripts
uv run mypy src
uv run pytest -v
```

## 14. Implementation Status & Current Limitations

| Capability | Status | Notes |
|---|---|---|
| SQLite adapter & synthetic demo | **Implemented and tested** | Read-only URI (`?mode=ro`), `PRAGMA query_only = ON`, progress-handler timeout, concurrent query tests |
| SQLGlot AST validator | **Implemented and tested** | Rejects DML/DDL, multi-statements, `INTO`, `FOR UPDATE`, T-SQL locking hints (`UPDLOCK`/`XLOCK`/`HOLDLOCK`/`TABLOCKX`/`ROWLOCK`/`READPAST`), `pragma_*`, system objects |
| Default-deny policy authorizer & audit | **Implemented and tested** | Database/schema/table/view rules, `discovery_only` & `restricted` enforcement, SHA-256 query fingerprints |
| FastMCP server & CLI (`di-mcp-cli`) | **Implemented and tested** | 6 tools over Streamable HTTP / STDIO; CLI exits `1` on tool errors |
| `PostgreSQLAdapter` & `SQLServerAdapter` | **Implemented, not live-tested** | Executable integration tests exist in `tests/integration/test_*_adapter.py` (skipped unless live env vars & drivers are supplied) |
| Built-in OAuth/JWT auth on `/mcp` | **Not implemented** | `/mcp` is unauthenticated by default; bind to `127.0.0.1` locally or deploy behind an authenticating TLS reverse proxy |
| Vector embeddings / FTS5 search | **Not implemented** | Deterministic keyword ranking only |

- **Not production-ready:** Do not deploy to shared/multi-tenant or production environments without external authentication/TLS termination and live integration testing against your target PostgreSQL or SQL Server instance.

## 15. Future Roadmap

- Optional embedding-based semantic ranking behind the `MetadataRepository` interface.
- Live integration test suites using ephemeral PostgreSQL and SQL Server containers.
- Built-in OAuth 2.0 / OIDC bearer-token validation middleware for remote MCP deployments.
- Persistent audit log sinks (JSONL / OpenTelemetry).

## Engineering Principle

AI should not bypass the boundaries of a data platform. It should operate within them.

Discoverability without governance is a risk. Intelligence without observability is difficult to trust.

— Himanshu Verma
