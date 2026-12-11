"""Synthetic e-commerce SQLite database and metadata catalog generator."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from data_intelligence.core.models import (
    ColumnMetadata,
    DatabaseObject,
    DatasetClassification,
    MetricDefinition,
    ObjectType,
    Relationship,
)
from data_intelligence.metadata.catalog import SQLiteMetadataRepository


def build_sample_ecommerce_db(db_path: str | Path) -> Path:
    """Create a synthetic e-commerce SQLite database with fictional sample records."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()

    with sqlite3.connect(path) as conn:
        conn.executescript(
            """
            CREATE TABLE customers (
                customer_id INTEGER PRIMARY KEY,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                region TEXT NOT NULL,
                signup_month TEXT NOT NULL,
                segment TEXT NOT NULL
            );

            CREATE TABLE products (
                product_id INTEGER PRIMARY KEY,
                sku TEXT NOT NULL UNIQUE,
                product_name TEXT NOT NULL,
                category TEXT NOT NULL,
                unit_price REAL NOT NULL
            );

            CREATE TABLE orders (
                order_id INTEGER PRIMARY KEY,
                customer_id INTEGER NOT NULL,
                order_date TEXT NOT NULL,
                order_month TEXT NOT NULL,
                status TEXT NOT NULL,
                total_amount REAL NOT NULL,
                FOREIGN KEY (customer_id) REFERENCES customers (customer_id)
            );

            CREATE TABLE order_items (
                order_item_id INTEGER PRIMARY KEY,
                order_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL,
                unit_price REAL NOT NULL,
                line_total REAL NOT NULL,
                FOREIGN KEY (order_id) REFERENCES orders (order_id),
                FOREIGN KEY (product_id) REFERENCES products (product_id)
            );

            CREATE TABLE payments (
                payment_id INTEGER PRIMARY KEY,
                order_id INTEGER NOT NULL,
                payment_method TEXT NOT NULL,
                payment_status TEXT NOT NULL,
                amount REAL NOT NULL,
                paid_at TEXT NOT NULL,
                FOREIGN KEY (order_id) REFERENCES orders (order_id)
            );

            CREATE TABLE returns (
                return_id INTEGER PRIMARY KEY,
                order_item_id INTEGER NOT NULL,
                return_date TEXT NOT NULL,
                return_reason TEXT NOT NULL,
                refund_amount REAL NOT NULL,
                FOREIGN KEY (order_item_id) REFERENCES order_items (order_item_id)
            );

            CREATE TABLE inventory (
                inventory_id INTEGER PRIMARY KEY,
                product_id INTEGER NOT NULL,
                warehouse_code TEXT NOT NULL,
                quantity_on_hand INTEGER NOT NULL,
                reorder_level INTEGER NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (product_id) REFERENCES products (product_id)
            );

            CREATE VIEW vw_monthly_sales_summary AS
            SELECT
                order_month,
                COUNT(DISTINCT order_id) AS order_count,
                COUNT(DISTINCT customer_id) AS active_customers,
                ROUND(SUM(total_amount), 2) AS gross_revenue
            FROM orders
            WHERE status = 'completed'
            GROUP BY order_month;
            """
        )

        customers = [
            (1, "Ava Lin", "ava.lin@example.com", "North", "2025-10", "consumer"),
            (2, "Liam Patel", "liam.patel@example.com", "West", "2025-10", "smb"),
            (3, "Noah Kim", "noah.kim@example.com", "East", "2025-11", "consumer"),
            (4, "Maya Chen", "maya.chen@example.com", "South", "2025-11", "enterprise"),
            (5, "Ethan Brooks", "ethan.brooks@example.com", "North", "2025-12", "consumer"),
            (6, "Sofia Diaz", "sofia.diaz@example.com", "West", "2026-01", "smb"),
        ]
        conn.executemany(
            "INSERT INTO customers VALUES (?, ?, ?, ?, ?, ?)",
            customers,
        )

        products = [
            (101, "SKU-ELEC-01", "Wireless Headphones", "Electronics", 120.00),
            (102, "SKU-ELEC-02", "USB-C Dock", "Electronics", 85.00),
            (103, "SKU-HOME-01", "Ergonomic Desk Lamp", "Home Office", 60.00),
            (104, "SKU-ACC-01", "Mechanical Keyboard", "Accessories", 140.00),
        ]
        conn.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?)", products)

        orders = [
            (1001, 1, "2025-10-05", "2025-10", "completed", 205.00),
            (1002, 2, "2025-10-18", "2025-10", "completed", 140.00),
            (1003, 1, "2025-11-04", "2025-11", "completed", 120.00),
            (1004, 3, "2025-11-19", "2025-11", "completed", 200.00),
            (1005, 4, "2025-11-25", "2025-11", "cancelled", 85.00),
            (1006, 1, "2025-12-08", "2025-12", "completed", 260.00),
            (1007, 2, "2025-12-15", "2025-12", "completed", 180.00),
            (1008, 5, "2025-12-22", "2025-12", "completed", 140.00),
            (1009, 4, "2026-01-06", "2026-01", "completed", 225.00),
            (1010, 6, "2026-01-14", "2026-01", "completed", 120.00),
        ]
        conn.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)", orders)

        order_items = [
            (1, 1001, 101, 1, 120.00, 120.00),
            (2, 1001, 102, 1, 85.00, 85.00),
            (3, 1002, 104, 1, 140.00, 140.00),
            (4, 1003, 101, 1, 120.00, 120.00),
            (5, 1004, 104, 1, 140.00, 140.00),
            (6, 1004, 103, 1, 60.00, 60.00),
            (7, 1005, 102, 1, 85.00, 85.00),
            (8, 1006, 101, 1, 120.00, 120.00),
            (9, 1006, 104, 1, 140.00, 140.00),
            (10, 1007, 103, 3, 60.00, 180.00),
            (11, 1008, 104, 1, 140.00, 140.00),
            (12, 1009, 104, 1, 140.00, 140.00),
            (13, 1009, 102, 1, 85.00, 85.00),
            (14, 1010, 101, 1, 120.00, 120.00),
        ]
        conn.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?, ?)", order_items)

        payments = [
            (1, 1001, "card", "settled", 205.00, "2025-10-05T10:15:00Z"),
            (2, 1002, "card", "settled", 140.00, "2025-10-18T14:20:00Z"),
            (3, 1003, "wallet", "settled", 120.00, "2025-11-04T09:10:00Z"),
            (4, 1004, "card", "settled", 200.00, "2025-11-19T16:45:00Z"),
            (5, 1005, "card", "voided", 85.00, "2025-11-25T11:00:00Z"),
            (6, 1006, "card", "settled", 260.00, "2025-12-08T12:30:00Z"),
            (7, 1007, "ach", "settled", 180.00, "2025-12-15T15:05:00Z"),
            (8, 1008, "card", "settled", 140.00, "2025-12-22T18:10:00Z"),
            (9, 1009, "ach", "settled", 225.00, "2026-01-06T08:50:00Z"),
            (10, 1010, "wallet", "settled", 120.00, "2026-01-14T13:25:00Z"),
        ]
        conn.executemany("INSERT INTO payments VALUES (?, ?, ?, ?, ?, ?)", payments)

        returns = [
            (1, 2, "2025-10-25", "defective_port", 85.00),
            (2, 10, "2025-12-27", "no_longer_needed", 60.00),
        ]
        conn.executemany("INSERT INTO returns VALUES (?, ?, ?, ?, ?)", returns)

        inventory = [
            (1, 101, "WH-WEST", 45, 15, "2026-01-15"),
            (2, 102, "WH-EAST", 22, 10, "2026-01-15"),
            (3, 103, "WH-WEST", 60, 20, "2026-01-15"),
            (4, 104, "WH-CENTRAL", 18, 12, "2026-01-15"),
        ]
        conn.executemany("INSERT INTO inventory VALUES (?, ?, ?, ?, ?, ?)", inventory)

    return path


def build_sample_metadata_catalog(
    catalog_path: str | Path,
    *,
    database_id: str = "ecommerce_demo",
) -> Path:
    """Populate a governed SQLite metadata catalog for the synthetic e-commerce domain."""
    path = Path(catalog_path)
    if path.exists():
        path.unlink()
    repo = SQLiteMetadataRepository(path, read_only=False)
    repo.init_schema()

    objects = [
        DatabaseObject(
            database=database_id,
            schema_name="main",
            name="customers",
            object_type=ObjectType.TABLE,
            classification=DatasetClassification.APPROVED,
            description="Customer master records with geographic region, segment, and signup cohort.",
            business_definition="One row per registered customer account.",
            tags=["customer", "cohort", "retention"],
            columns=[
                ColumnMetadata(
                    name="customer_id",
                    data_type="INTEGER",
                    nullable=False,
                    is_primary_key=True,
                    description="Unique customer surrogate identifier.",
                ),
                ColumnMetadata(name="full_name", data_type="TEXT", nullable=False),
                ColumnMetadata(name="email", data_type="TEXT", nullable=False),
                ColumnMetadata(name="region", data_type="TEXT", nullable=False),
                ColumnMetadata(name="signup_month", data_type="TEXT", nullable=False),
                ColumnMetadata(name="segment", data_type="TEXT", nullable=False),
            ],
        ),
        DatabaseObject(
            database=database_id,
            schema_name="main",
            name="products",
            object_type=ObjectType.TABLE,
            classification=DatasetClassification.APPROVED,
            description="Product catalog containing SKU, category, and list unit price.",
            business_definition="One row per sellable SKU.",
            tags=["product", "sku", "catalog"],
            columns=[
                ColumnMetadata(
                    name="product_id",
                    data_type="INTEGER",
                    nullable=False,
                    is_primary_key=True,
                ),
                ColumnMetadata(name="sku", data_type="TEXT", nullable=False),
                ColumnMetadata(name="product_name", data_type="TEXT", nullable=False),
                ColumnMetadata(name="category", data_type="TEXT", nullable=False),
                ColumnMetadata(name="unit_price", data_type="REAL", nullable=False),
            ],
        ),
        DatabaseObject(
            database=database_id,
            schema_name="main",
            name="orders",
            object_type=ObjectType.TABLE,
            classification=DatasetClassification.APPROVED,
            description="Customer order headers with order date, fiscal month, status, and total amount.",
            business_definition="Filter status = 'completed' for recognized revenue and order metrics.",
            tags=["orders", "revenue", "aov", "retention"],
            columns=[
                ColumnMetadata(
                    name="order_id",
                    data_type="INTEGER",
                    nullable=False,
                    is_primary_key=True,
                ),
                ColumnMetadata(
                    name="customer_id",
                    data_type="INTEGER",
                    nullable=False,
                    is_foreign_key=True,
                ),
                ColumnMetadata(name="order_date", data_type="TEXT", nullable=False),
                ColumnMetadata(name="order_month", data_type="TEXT", nullable=False),
                ColumnMetadata(name="status", data_type="TEXT", nullable=False),
                ColumnMetadata(name="total_amount", data_type="REAL", nullable=False),
            ],
        ),
        DatabaseObject(
            database=database_id,
            schema_name="main",
            name="order_items",
            object_type=ObjectType.TABLE,
            classification=DatasetClassification.APPROVED,
            description="Line-level items purchased per order with quantity and extended line total.",
            business_definition="One row per SKU within an order.",
            tags=["order_items", "line_items", "returns"],
            columns=[
                ColumnMetadata(
                    name="order_item_id",
                    data_type="INTEGER",
                    nullable=False,
                    is_primary_key=True,
                ),
                ColumnMetadata(
                    name="order_id", data_type="INTEGER", nullable=False, is_foreign_key=True
                ),
                ColumnMetadata(
                    name="product_id", data_type="INTEGER", nullable=False, is_foreign_key=True
                ),
                ColumnMetadata(name="quantity", data_type="INTEGER", nullable=False),
                ColumnMetadata(name="unit_price", data_type="REAL", nullable=False),
                ColumnMetadata(name="line_total", data_type="REAL", nullable=False),
            ],
        ),
        DatabaseObject(
            database=database_id,
            schema_name="main",
            name="payments",
            object_type=ObjectType.TABLE,
            classification=DatasetClassification.APPROVED,
            description="Payment transactions associated with customer orders.",
            business_definition="Use payment_status = 'settled' for collected cash reconciliation.",
            tags=["payments", "settlement"],
            columns=[
                ColumnMetadata(
                    name="payment_id",
                    data_type="INTEGER",
                    nullable=False,
                    is_primary_key=True,
                ),
                ColumnMetadata(
                    name="order_id", data_type="INTEGER", nullable=False, is_foreign_key=True
                ),
                ColumnMetadata(name="payment_method", data_type="TEXT", nullable=False),
                ColumnMetadata(name="payment_status", data_type="TEXT", nullable=False),
                ColumnMetadata(name="amount", data_type="REAL", nullable=False),
                ColumnMetadata(name="paid_at", data_type="TEXT", nullable=False),
            ],
        ),
        DatabaseObject(
            database=database_id,
            schema_name="main",
            name="returns",
            object_type=ObjectType.TABLE,
            classification=DatasetClassification.APPROVED,
            description="Product return records tied to order_items with reason and refund amount.",
            business_definition="Used to compute product return rate and refund impact.",
            tags=["returns", "refunds", "quality"],
            columns=[
                ColumnMetadata(
                    name="return_id",
                    data_type="INTEGER",
                    nullable=False,
                    is_primary_key=True,
                ),
                ColumnMetadata(
                    name="order_item_id",
                    data_type="INTEGER",
                    nullable=False,
                    is_foreign_key=True,
                ),
                ColumnMetadata(name="return_date", data_type="TEXT", nullable=False),
                ColumnMetadata(name="return_reason", data_type="TEXT", nullable=False),
                ColumnMetadata(name="refund_amount", data_type="REAL", nullable=False),
            ],
        ),
        DatabaseObject(
            database=database_id,
            schema_name="main",
            name="inventory",
            object_type=ObjectType.TABLE,
            classification=DatasetClassification.DISCOVERY_ONLY,
            description="Warehouse stock levels and reorder thresholds per product.",
            business_definition="Discovery-only operational snapshot; requires explicit policy approval to query.",
            tags=["inventory", "warehouse", "stock"],
            columns=[
                ColumnMetadata(
                    name="inventory_id",
                    data_type="INTEGER",
                    nullable=False,
                    is_primary_key=True,
                ),
                ColumnMetadata(
                    name="product_id", data_type="INTEGER", nullable=False, is_foreign_key=True
                ),
                ColumnMetadata(name="warehouse_code", data_type="TEXT", nullable=False),
                ColumnMetadata(name="quantity_on_hand", data_type="INTEGER", nullable=False),
                ColumnMetadata(name="reorder_level", data_type="INTEGER", nullable=False),
                ColumnMetadata(name="updated_at", data_type="TEXT", nullable=False),
            ],
        ),
        DatabaseObject(
            database=database_id,
            schema_name="main",
            name="vw_monthly_sales_summary",
            object_type=ObjectType.VIEW,
            classification=DatasetClassification.APPROVED,
            description="Pre-aggregated monthly revenue, completed order count, and active customer count.",
            business_definition="Official view for monthly revenue and AOV trends.",
            tags=["revenue", "monthly", "summary", "kpi"],
            columns=[
                ColumnMetadata(name="order_month", data_type="TEXT", nullable=False),
                ColumnMetadata(name="order_count", data_type="INTEGER", nullable=False),
                ColumnMetadata(name="active_customers", data_type="INTEGER", nullable=False),
                ColumnMetadata(name="gross_revenue", data_type="REAL", nullable=False),
            ],
        ),
    ]
    for obj in objects:
        repo.upsert_object(obj)

    relationships = [
        Relationship(
            database=database_id,
            source_schema="main",
            source_table="orders",
            source_column="customer_id",
            target_schema="main",
            target_table="customers",
            target_column="customer_id",
            description="Each order belongs to one customer.",
        ),
        Relationship(
            database=database_id,
            source_schema="main",
            source_table="order_items",
            source_column="order_id",
            target_schema="main",
            target_table="orders",
            target_column="order_id",
            description="Each order item belongs to one order.",
        ),
        Relationship(
            database=database_id,
            source_schema="main",
            source_table="order_items",
            source_column="product_id",
            target_schema="main",
            target_table="products",
            target_column="product_id",
            description="Each order item references one product.",
        ),
        Relationship(
            database=database_id,
            source_schema="main",
            source_table="payments",
            source_column="order_id",
            target_schema="main",
            target_table="orders",
            target_column="order_id",
            description="Each payment settles one order.",
        ),
        Relationship(
            database=database_id,
            source_schema="main",
            source_table="returns",
            source_column="order_item_id",
            target_schema="main",
            target_table="order_items",
            target_column="order_item_id",
            description="Each return maps to one purchased order item.",
        ),
        Relationship(
            database=database_id,
            source_schema="main",
            source_table="inventory",
            source_column="product_id",
            target_schema="main",
            target_table="products",
            target_column="product_id",
            description="Each inventory record tracks one product.",
        ),
    ]
    for rel in relationships:
        repo.upsert_relationship(rel)

    metrics = [
        MetricDefinition(
            name="Monthly Revenue",
            description="Total completed order revenue per calendar month.",
            business_meaning="Recognized gross merchandise revenue before returns.",
            calculation_rule="SUM(orders.total_amount) WHERE orders.status = 'completed' GROUP BY order_month",
            numerator="SUM(total_amount)",
            denominator="1",
            source_objects=["main.orders", "main.vw_monthly_sales_summary"],
            required_filters=["status = 'completed'"],
            aggregation_rule="Sum across completed orders within order_month.",
            time_grain="month",
            dimensions=["order_month", "region", "segment"],
            owner="commerce-analytics",
        ),
        MetricDefinition(
            name="Average Order Value",
            description="Mean revenue per completed order.",
            business_meaning="Measures average basket size across completed orders.",
            calculation_rule="SUM(total_amount) / COUNT(DISTINCT order_id) WHERE status = 'completed'",
            numerator="SUM(total_amount)",
            denominator="COUNT(DISTINCT order_id)",
            source_objects=["main.orders", "main.vw_monthly_sales_summary"],
            required_filters=["status = 'completed'"],
            aggregation_rule="Ratio of sums; never average pre-aggregated monthly AOVs.",
            time_grain="month",
            dimensions=["order_month", "region", "segment"],
            owner="commerce-analytics",
        ),
        MetricDefinition(
            name="Customer Retention Rate",
            description="Share of prior-period active customers who place a completed order in the current period.",
            business_meaning="Tracks period-over-period customer stickiness.",
            calculation_rule="COUNT(DISTINCT returning_customers) / COUNT(DISTINCT prior_month_customers)",
            numerator="Customers active in month M and month M-1",
            denominator="Customers active in month M-1",
            source_objects=["main.orders", "main.customers"],
            required_filters=["status = 'completed'"],
            aggregation_rule="Cohort ratio computed at customer_id grain per order_month.",
            time_grain="month",
            dimensions=["order_month", "segment", "region"],
            owner="growth-analytics",
        ),
        MetricDefinition(
            name="Product Return Rate",
            description="Proportion of purchased order items that were returned.",
            business_meaning="Quality and post-purchase satisfaction indicator by product or category.",
            calculation_rule="COUNT(DISTINCT returns.return_id) / COUNT(DISTINCT order_items.order_item_id)",
            numerator="COUNT(DISTINCT return_id)",
            denominator="COUNT(DISTINCT order_item_id)",
            source_objects=["main.returns", "main.order_items", "main.products", "main.orders"],
            required_filters=["orders.status = 'completed'"],
            aggregation_rule="Ratio of returned items to total completed order items.",
            time_grain="month",
            dimensions=["category", "product_name", "return_reason"],
            owner="quality-analytics",
        ),
        MetricDefinition(
            name="Repeat Purchase Rate",
            description="Percentage of customers with 2 or more completed orders.",
            business_meaning="Measures customer loyalty beyond initial acquisition.",
            calculation_rule="COUNT(customers with >= 2 completed orders) / COUNT(customers with >= 1 completed order)",
            numerator="Customers with COUNT(DISTINCT order_id) >= 2",
            denominator="Customers with COUNT(DISTINCT order_id) >= 1",
            source_objects=["main.orders", "main.customers"],
            required_filters=["status = 'completed'"],
            aggregation_rule="Distinct customer ratio over the evaluation window.",
            time_grain="all_time_or_quarter",
            dimensions=["region", "segment"],
            owner="growth-analytics",
        ),
    ]
    for metric in metrics:
        repo.upsert_metric(metric)

    return path
