# Security Model

1. **No Raw SQL Passthrough**: Every query is parsed into an AST with `sqlglot` using the target adapter's dialect (`sqlite`, `postgres`, or `tsql`).
2. **Allowlist of Read-Only Roots**: Only `Select`, `Union`, `Intersect`, and `Except` AST roots are accepted; any nested mutation, `INTO`, command, pragma, or multiple statement is rejected.
3. **System Object & Function Blocking**: `sqlite_master`, `information_schema`, `pg_catalog`, `sys`, and dangerous functions (`load_extension`, `xp_cmdshell`, `pg_read_file`, etc.) are blocked.
4. **Default-Deny Authorization**: Queries fail closed unless an explicit `ALLOW` policy matches and no `DENY` policy applies. `discovery_only` objects cannot be queried via wildcard allow rules, and `restricted` objects are hidden and denied.
5. **Resource Caps & Auditing**: Every execution attempt—allowed or denied—is recorded by `StructuredAuditLogger`.
