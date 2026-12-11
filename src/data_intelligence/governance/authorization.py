"""Default-deny policy-based authorization over databases, schemas, tables, and views."""

from __future__ import annotations

from fnmatch import fnmatch

from data_intelligence.core.exceptions import AuthorizationError
from data_intelligence.core.interfaces import MetadataRepository
from data_intelligence.core.models import (
    AccessDecision,
    DatasetClassification,
    PolicyEffect,
    PolicyRule,
)
from data_intelligence.sql.validator import TableReference


def _rule_matches(
    rule: PolicyRule,
    *,
    database: str,
    schema_name: str,
    object_name: str,
    object_type: str,
) -> bool:
    return (
        fnmatch(database.lower(), rule.database.lower())
        and fnmatch(schema_name.lower(), rule.schema_name.lower())
        and fnmatch(object_name.lower(), rule.object_name.lower())
        and fnmatch(object_type.lower(), rule.object_type.lower())
    )


class PolicyAuthorizer:
    """Evaluates explicit allow/deny rules and catalog classifications with default-deny."""

    def __init__(
        self,
        *,
        catalog: MetadataRepository,
        rules: list[PolicyRule] | None = None,
        default_schema: str = "main",
    ) -> None:
        self._catalog = catalog
        self._rules = list(rules or [])
        self._default_schema = default_schema

    def authorize_tables(
        self,
        *,
        database: str,
        tables: tuple[TableReference, ...],
    ) -> AccessDecision:
        if not tables:
            # Literal/constant SELECT (e.g. SELECT 1) still requires database-level allow
            db_allowed = self._check_target(
                database=database,
                schema_name=self._default_schema,
                object_name="*",
                object_type="*",
                check_catalog=False,
            )
            if not db_allowed.allowed:
                raise AuthorizationError(db_allowed.reason, error_code="DATABASE_DENIED")
            return db_allowed

        last_decision = AccessDecision(allowed=True, reason="Authorized")
        for ref in tables:
            schema_name = ref.schema_name or self._default_schema
            decision = self._check_target(
                database=database,
                schema_name=schema_name,
                object_name=ref.table_name,
                object_type="*",
                check_catalog=True,
            )
            if not decision.allowed:
                raise AuthorizationError(
                    decision.reason,
                    error_code="OBJECT_NOT_AUTHORIZED",
                )
            last_decision = decision
        return last_decision

    def _check_target(
        self,
        *,
        database: str,
        schema_name: str,
        object_name: str,
        object_type: str,
        check_catalog: bool,
    ) -> AccessDecision:
        resolved_type = object_type
        if check_catalog:
            obj = self._catalog.get_object(object_name, database=database, schema_name=schema_name)
            if obj is None:
                return AccessDecision(
                    allowed=False,
                    reason=(
                        f"Object '{schema_name}.{object_name}' in database '{database}' "
                        "is not registered in the metadata catalog (default-deny)."
                    ),
                    denied_targets=[f"{database}.{schema_name}.{object_name}"],
                )
            resolved_type = obj.object_type.value
            if obj.classification == DatasetClassification.RESTRICTED:
                return AccessDecision(
                    allowed=False,
                    reason=(f"Object '{schema_name}.{object_name}' is classified as 'restricted'."),
                    denied_targets=[f"{database}.{schema_name}.{object_name}"],
                )

        # 1. Explicit DENY rules always win
        for rule in self._rules:
            if rule.effect == PolicyEffect.DENY and _rule_matches(
                rule,
                database=database,
                schema_name=schema_name,
                object_name=object_name,
                object_type=resolved_type,
            ):
                return AccessDecision(
                    allowed=False,
                    reason=rule.reason
                    or f"Access denied by policy for '{database}.{schema_name}.{object_name}'.",
                    matched_rule=rule,
                    denied_targets=[f"{database}.{schema_name}.{object_name}"],
                )

        # 2. Check explicit ALLOW rules
        matching_allow: PolicyRule | None = None
        for rule in self._rules:
            if rule.effect == PolicyEffect.ALLOW and _rule_matches(
                rule,
                database=database,
                schema_name=schema_name,
                object_name=object_name,
                object_type=resolved_type,
            ):
                matching_allow = rule
                break

        if matching_allow is None:
            return AccessDecision(
                allowed=False,
                reason=(
                    f"No allow policy matches '{database}.{schema_name}.{object_name}' "
                    "(default-deny)."
                ),
                denied_targets=[f"{database}.{schema_name}.{object_name}"],
            )

        # 3. Discovery-only datasets require an object-specific allow rule, never a wildcard
        if check_catalog and obj is not None:
            if (
                obj.classification == DatasetClassification.DISCOVERY_ONLY
                and matching_allow.object_name == "*"
            ):
                return AccessDecision(
                    allowed=False,
                    reason=(
                        f"Object '{schema_name}.{object_name}' is classified as 'discovery_only' "
                        "and is not authorized for SQL execution."
                    ),
                    denied_targets=[f"{database}.{schema_name}.{object_name}"],
                )

        return AccessDecision(
            allowed=True,
            reason=matching_allow.reason or "Authorized by policy.",
            matched_rule=matching_allow,
        )
