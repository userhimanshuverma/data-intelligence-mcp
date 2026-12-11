"""Dialect-aware SQLGlot AST validator enforcing strict read-only queries."""

from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

from data_intelligence.core.exceptions import SQLValidationError

ALLOWED_ROOT_NODES = (exp.Select, exp.Union, exp.Intersect, exp.Except)

FORBIDDEN_FUNCTIONS = frozenset(
    {
        "load_extension",
        "sqlite_compileoption_get",
        "sqlite_compileoption_used",
        "sqlite_source_id",
        "sqlite_version",
        "randomblob",
        "zeroblob",
        "readfile",
        "writefile",
        "fts3_tokenizer",
        "xp_cmdshell",
        "xp_dirtree",
        "sp_executesql",
        "sp_oacreate",
        "fn_get_audit_file",
        "openrowset",
        "opendatasource",
        "openquery",
        "pg_read_file",
        "pg_read_binary_file",
        "pg_ls_dir",
        "pg_stat_file",
        "pg_sleep",
        "lo_import",
        "lo_export",
        "dblink",
        "dblink_exec",
        "query_to_xml",
    }
)

FORBIDDEN_SCHEMAS = frozenset(
    {"information_schema", "pg_catalog", "sys", "msdb", "master", "tempdb"}
)

FORBIDDEN_TABLES = frozenset(
    {
        "sqlite_master",
        "sqlite_schema",
        "sqlite_temp_master",
        "sqlite_temp_schema",
    }
)

FORBIDDEN_LOCK_HINTS = frozenset(
    {
        "UPDLOCK",
        "XLOCK",
        "HOLDLOCK",
        "TABLOCKX",
        "ROWLOCK",
        "READPAST",
    }
)


@dataclass(frozen=True)
class TableReference:
    schema_name: str | None
    table_name: str

    def qualified(self, default_schema: str = "main") -> str:
        return f"{self.schema_name or default_schema}.{self.table_name}"


@dataclass(frozen=True)
class ValidatedQuery:
    sql: str
    dialect: str
    tables: tuple[TableReference, ...]


class SQLValidator:
    """Parses and validates SQL statements with SQLGlot before authorization or execution."""

    def __init__(
        self,
        *,
        dialect: str = "sqlite",
        require_schema_qualification: bool = False,
        default_schema: str = "main",
    ) -> None:
        self.dialect = dialect
        self.require_schema_qualification = require_schema_qualification
        self.default_schema = default_schema

    def validate(self, sql: str) -> ValidatedQuery:
        if not isinstance(sql, str) or not sql.strip():
            raise SQLValidationError(
                "SQL query must be a non-empty string.", error_code="EMPTY_SQL"
            )

        try:
            statements = sqlglot.parse(sql, read=self.dialect)
        except ParseError as exc:
            raise SQLValidationError(
                f"SQL syntax error for dialect '{self.dialect}': {exc}",
                error_code="SQL_SYNTAX_ERROR",
            ) from exc

        non_empty = [stmt for stmt in statements if stmt is not None]
        if len(non_empty) == 0:
            raise SQLValidationError("SQL query must not be empty.", error_code="EMPTY_SQL")
        if len(non_empty) > 1:
            raise SQLValidationError(
                "Multiple SQL statements are forbidden; submit one read-only SELECT statement.",
                error_code="MULTIPLE_STATEMENTS",
            )

        tree = non_empty[0]
        if not isinstance(tree, ALLOWED_ROOT_NODES):
            raise SQLValidationError(
                f"Statement type '{type(tree).__name__}' is forbidden; only SELECT queries are allowed.",
                error_code="FORBIDDEN_STATEMENT",
            )

        # Reject SELECT ... INTO or nested mutation/command nodes
        for node in tree.walk():
            if isinstance(node, exp.Into):
                raise SQLValidationError(
                    "SELECT ... INTO is forbidden.",
                    error_code="FORBIDDEN_INTO",
                )
            if isinstance(node, exp.Lock):
                raise SQLValidationError(
                    "Locking reads (FOR UPDATE / FOR SHARE) are forbidden.",
                    error_code="FORBIDDEN_LOCK",
                )
            if isinstance(node, exp.WithTableHint):
                for expr in node.expressions:
                    hint_name = (expr.name or str(expr.this)).strip().upper()
                    if hint_name in FORBIDDEN_LOCK_HINTS:
                        raise SQLValidationError(
                            f"Locking table hint '{hint_name}' is forbidden.",
                            error_code="FORBIDDEN_LOCK_HINT",
                        )
            if isinstance(
                node,
                (
                    exp.Insert,
                    exp.Update,
                    exp.Delete,
                    exp.Drop,
                    exp.Alter,
                    exp.Create,
                    exp.Merge,
                    exp.Command,
                    exp.Pragma,
                    exp.Attach,
                    exp.Detach,
                ),
            ):
                raise SQLValidationError(
                    f"Forbidden SQL construct '{type(node).__name__}' detected.",
                    error_code="FORBIDDEN_STATEMENT",
                )

            if isinstance(node, (exp.Func, exp.Anonymous)):
                func_name = (
                    node.name.lower()
                    if isinstance(node, exp.Anonymous)
                    else node.sql_name().lower()
                )
                if func_name in FORBIDDEN_FUNCTIONS or func_name.startswith("pragma_"):
                    raise SQLValidationError(
                        f"Function '{func_name}' is forbidden by security policy.",
                        error_code="FORBIDDEN_FUNCTION",
                    )

        cte_names = {
            cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE) if cte.alias_or_name
        }

        refs: list[TableReference] = []
        seen: set[tuple[str | None, str]] = set()
        for table in tree.find_all(exp.Table):
            if table.catalog:
                raise SQLValidationError(
                    "Cross-database/three-part identifiers are forbidden.",
                    error_code="CROSS_DATABASE_FORBIDDEN",
                )
            t_name = table.name.strip()
            s_name = table.db.strip() if table.db else None
            if not t_name:
                continue
            if s_name is None and t_name.lower() in cte_names:
                continue

            if t_name.lower() in FORBIDDEN_TABLES or (
                s_name and s_name.lower() in FORBIDDEN_SCHEMAS
            ):
                raise SQLValidationError(
                    f"Access to system object '{s_name + '.' if s_name else ''}{t_name}' is forbidden.",
                    error_code="FORBIDDEN_SYSTEM_OBJECT",
                )

            if self.require_schema_qualification and not s_name:
                raise SQLValidationError(
                    f"Table '{t_name}' must be schema-qualified (e.g. '{self.default_schema}.{t_name}').",
                    error_code="SCHEMA_REQUIRED",
                )

            key = (s_name.lower() if s_name else None, t_name.lower())
            if key not in seen:
                seen.add(key)
                refs.append(TableReference(schema_name=s_name, table_name=t_name))

        return ValidatedQuery(sql=sql.strip(), dialect=self.dialect, tables=tuple(refs))
