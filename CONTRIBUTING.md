# Contributing to Data Intelligence MCP

1. Fork or branch locally from `main`.
2. Install development dependencies: `uv sync --extra dev`.
3. Keep business logic inside `core`, `metadata`, `discovery`, `governance`, and `sql` services—never inside MCP tool wrappers.
4. Add unit, integration, and security tests for all new behavior.
5. Ensure `ruff check src tests scripts`, `mypy src`, and `pytest -v` pass before committing.
6. Never commit `.env` files, credentials, or real customer/enterprise data.
