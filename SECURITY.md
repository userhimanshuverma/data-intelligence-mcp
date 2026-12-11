# Security Policy

## Reporting a Vulnerability

Please do not open public issues with sensitive exploit details. Report security vulnerabilities privately to the project maintainers.

## Security Design Summary

- **Read-only SQL AST Validation (`sqlglot`)**: Only single `SELECT` / set-operation queries are permitted; DML, DDL, multiple statements, dangerous functions, and system catalogs are rejected before execution.
- **Default-Deny Authorization**: Policy rules evaluate database, schema, table, and view access with explicit `DENY` precedence. Catalog discovery never implies SQL execution permission.
- **Resource Caps**: Row count, UTF-8 JSON payload size, connection timeout, and query timeout are enforced on every execution.
- **Audit Logging**: All allowed and denied queries are logged with literal-redacted SHA-256 fingerprints.
