"""CLI script to generate the synthetic e-commerce database and metadata catalog."""

from __future__ import annotations

from pathlib import Path

from data_intelligence.metadata.sample_ecommerce import (
    build_sample_ecommerce_db,
    build_sample_metadata_catalog,
)


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    sample_dir = root / "examples" / "sample_data"
    db_path = build_sample_ecommerce_db(sample_dir / "ecommerce_demo.db")
    catalog_path = build_sample_metadata_catalog(sample_dir / "metadata_catalog.db")
    print(f"Generated synthetic database: {db_path}")
    print(f"Generated metadata catalog: {catalog_path}")


if __name__ == "__main__":
    main()
