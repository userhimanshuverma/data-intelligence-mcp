"""Typed configuration loaded from environment variables or .env."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for Data Intelligence MCP."""

    model_config = SettingsConfigDict(
        env_prefix="DI_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Server
    server_host: str = "127.0.0.1"
    server_port: int = Field(default=8080, ge=1, le=65535)
    transport: Literal["streamable-http", "stdio"] = "streamable-http"
    log_level: str = "INFO"

    # Database backend
    db_backend: Literal["sqlite", "postgresql", "sqlserver"] = "sqlite"
    db_id: str = "ecommerce_demo"
    sqlite_path: str = "./examples/sample_data/ecommerce_demo.db"
    postgres_dsn: str = ""
    sqlserver_host: str = ""
    sqlserver_port: int = Field(default=1433, ge=1, le=65535)
    sqlserver_database: str = ""
    sqlserver_user: str = ""
    sqlserver_password: str = ""

    # Metadata catalog
    catalog_path: str = "./examples/sample_data/metadata_catalog.db"

    # Governance & limits
    require_schema_qualification: bool = False
    default_schema: str = "main"
    query_timeout_seconds: float = Field(default=15.0, ge=1.0, le=3600.0)
    connect_timeout_seconds: float = Field(default=10.0, ge=1.0, le=300.0)
    max_rows: int = Field(default=500, ge=1, le=10000)
    max_payload_bytes: int = Field(default=1_048_576, ge=1024, le=52_428_800)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings."""
    return Settings()
