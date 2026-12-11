"""Typed domain exceptions with machine-readable error codes and categories."""

from __future__ import annotations


class DataIntelligenceError(Exception):
    """Base exception for all Data Intelligence MCP failures."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "INTERNAL_ERROR",
        error_category: str = "SYSTEM",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.error_category = error_category

    def to_dict(self) -> dict[str, str]:
        return {
            "status": "error",
            "error": self.message,
            "error_code": self.error_code,
            "error_category": self.error_category,
        }


class SQLValidationError(DataIntelligenceError):
    """Raised when SQL fails AST parsing or read-only policy rules."""

    def __init__(self, message: str, *, error_code: str = "SQL_VALIDATION_FAILED") -> None:
        super().__init__(message, error_code=error_code, error_category="VALIDATION")


class AuthorizationError(DataIntelligenceError):
    """Raised when a query or discovery action violates access policies."""

    def __init__(self, message: str, *, error_code: str = "UNAUTHORIZED") -> None:
        super().__init__(message, error_code=error_code, error_category="AUTHORIZATION")


class ExecutionError(DataIntelligenceError):
    """Raised when query execution or resource-limit enforcement fails."""

    def __init__(self, message: str, *, error_code: str = "EXECUTION_FAILED") -> None:
        super().__init__(message, error_code=error_code, error_category="EXECUTION")


class CatalogError(DataIntelligenceError):
    """Raised when metadata catalog lookup or initialization fails."""

    def __init__(self, message: str, *, error_code: str = "CATALOG_ERROR") -> None:
        super().__init__(message, error_code=error_code, error_category="CATALOG")


class AdapterError(DataIntelligenceError):
    """Raised when database adapter connectivity or dialect handling fails."""

    def __init__(self, message: str, *, error_code: str = "ADAPTER_ERROR") -> None:
        super().__init__(message, error_code=error_code, error_category="ADAPTER")
