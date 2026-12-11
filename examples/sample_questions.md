# Sample Analytical Questions (Synthetic E-Commerce Demo)

Generate the sample database and catalog first:

```bash
uv run python scripts/generate_sample_catalog.py
```

## Example Questions & Queries

1. **Monthly Revenue**
   - Question: *"What is our monthly revenue trend?"*
   - Metric: `Monthly Revenue` (`SUM(orders.total_amount) WHERE status = 'completed' GROUP BY order_month`)
   - SQL:
     ```sql
     SELECT order_month, gross_revenue, order_count
     FROM vw_monthly_sales_summary
     ORDER BY order_month;
     ```

2. **Average Order Value (AOV)**
   - Question: *"What is our average order value by month?"*
   - Metric: `Average Order Value` (`SUM(total_amount) / COUNT(DISTINCT order_id)`)
   - SQL:
     ```sql
     SELECT order_month, ROUND(SUM(total_amount) / COUNT(DISTINCT order_id), 2) AS aov
     FROM orders
     WHERE status = 'completed'
     GROUP BY order_month
     ORDER BY order_month;
     ```

3. **Product Return Rate**
   - Question: *"Which product categories have returns?"*
   - Metric: `Product Return Rate` (`COUNT(DISTINCT return_id) / COUNT(DISTINCT order_item_id)`)
   - SQL:
     ```sql
     SELECT p.category,
            COUNT(DISTINCT r.return_id) AS returned_items,
            COUNT(DISTINCT oi.order_item_id) AS total_items
     FROM order_items oi
     JOIN orders o ON oi.order_id = o.order_id
     JOIN products p ON oi.product_id = p.product_id
     LEFT JOIN returns r ON oi.order_item_id = r.order_item_id
     WHERE o.status = 'completed'
     GROUP BY p.category;
     ```

4. **Governance Check (`discovery_only` table)**
   - `inventory` is visible via `search_tables` and `get_table_schema` (`queryable: false`), but `SELECT * FROM inventory` via `execute_sql` is rejected with `OBJECT_NOT_AUTHORIZED`.
