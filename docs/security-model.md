# Security Model

1. **No Raw SQL Passthrough**: Every query is parsed into an AST with `sqlglot` using the target adapter's dialect (`sqlite`, `postgres`, or `tsql`).
2. **Allowlist of Read-Only Roots**: Only `Select`, `Union`, `Intersect`, and `Except` AST roots are accepted; any nested mutation, `INTO`, locking read (`FOR UPDATE` / `FOR SHARE`), T-SQL locking table hints (`UPDLOCK`, `XLOCK`, `HOLDLOCK`, `TABLOCKX`, `ROWLOCK`, `READPAST`), command, pragma, or multiple statement is rejected.
3. **System Object & Function Blocking**: `sqlite_master`, `information_schema`, `pg_catalog`, `sys`, `pragma_*` table-valued functions, and dangerous/DoS functions (`load_extension`, `randomblob`, `xp_cmdshell`, `pg_read_file`, `pg_sleep`, etc.) are blocked.
4. **Default-Deny Authorization**: Queries fail closed unless an explicit `ALLOW` policy matches and no `DENY` policy applies. `discovery_only` objects cannot be queried via wildcard allow rules, and `restricted` objects are hidden and denied.
5. **Resource Caps & Auditing**: Every execution attempt—allowed or denied—is recorded by `StructuredAuditLogger`.

## MCP HTTP Transport Security Posture

- **Exposed interface:** `FastMCP(stateless_http=True)` serves Streamable HTTP on `POST/GET/DELETE /mcp` (bound to `DI_SERVER_HOST:DI_SERVER_PORT`, defaulting to `127.0.0.1:8080`).
- **Authentication status:** **Not implemented.** The server does not include OAuth 2.0 / JWT validation middleware; unauthenticated callers who can reach `/mcp` can invoke tools.
- **Network binding & reverse proxy:** Binding to `127.0.0.1` is safe for local single-user development. For any non-loopback deployment (`0.0.0.0` or shared network), you **must** place the server behind a TLS-terminating, authenticating reverse proxy (e.g., Envoy/Nginx/Ingress with OIDC) and restrict network access.
- **Authorization boundary:** MCP tool calls cannot bypass `DiscoveryService` or `QueryExecutor`—`execute_sql` always runs `SQLValidator` → `PolicyAuthorizer` → `DatabaseAdapter` → `enforce_payload_limit` → `StructuredAuditLogger`.
