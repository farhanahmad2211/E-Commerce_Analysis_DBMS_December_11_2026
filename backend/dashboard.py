"""
Stage 5: Interactive Analytics Dashboard SQL engine.

All metrics, charts, and filtered order tables query live normalized MySQL
tables and v_order_totals (never the static raw_sales_log Stage 2 snapshot).
All user-supplied filter values are bound exclusively via %s placeholders.
"""

import csv
import io
import math

from db import execute_select, get_connection, serialize_value

ALLOWED_ORDER_SORT_COLS = {
    "order_id": "v.order_id",
    "order_purchase_timestamp": "v.order_purchase_timestamp",
    "customer_state": "c.customer_state",
    "order_status": "v.order_status",
    "gross_order_total": "v.gross_order_total",
    "shipping_mode": "v.shipping_mode",
}


def get_dashboard_filter_options():
    """Fetch dynamic filter bounds and dropdown options from MySQL."""
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT
                DATE(MIN(order_purchase_timestamp)) AS min_date,
                DATE(MAX(order_purchase_timestamp)) AS max_date
            FROM orders
            """
        )
        date_bounds = cursor.fetchone() or {}

        cursor.execute(
            """
            SELECT
                product_category_name,
                COALESCE(product_category_name_english, product_category_name) AS label
            FROM categories
            ORDER BY label ASC
            """
        )
        categories = cursor.fetchall()

        cursor.execute(
            """
            SELECT DISTINCT payment_type
            FROM payments
            ORDER BY payment_type ASC
            """
        )
        payment_types = [row["payment_type"] for row in cursor.fetchall()]

        cursor.execute(
            """
            SELECT DISTINCT customer_state
            FROM customers
            ORDER BY customer_state ASC
            """
        )
        states = [row["customer_state"] for row in cursor.fetchall()]

        cursor.execute(
            """
            SELECT DISTINCT shipping_mode
            FROM shipping_sustainability
            ORDER BY shipping_mode ASC
            """
        )
        shipping_modes = [row["shipping_mode"] for row in cursor.fetchall()]

        return {
            "min_date": serialize_value(date_bounds.get("min_date")) or "2016-01-01",
            "max_date": serialize_value(date_bounds.get("max_date")) or "2026-12-31",
            "categories": categories,
            "payment_types": payment_types,
            "states": states,
            "shipping_modes": shipping_modes,
        }
    finally:
        cursor.close()
        conn.close()


def _build_order_where(filters):
    """
    Build parameterized WHERE conditions for qualifying orders.
    Excludes canceled and unavailable orders from realized sales analytics.
    Category and payment filters use EXISTS so whole qualifying orders are
    selected without multiplying rows across 1:N tables.
    """
    filters = filters if isinstance(filters, dict) else {}
    clauses = ["v.order_status NOT IN ('canceled', 'unavailable')"]
    params = []

    start_date = str(filters.get("start_date", "") or "").strip()
    if start_date:
        clauses.append("v.order_purchase_timestamp >= %s")
        params.append(f"{start_date} 00:00:00")

    end_date = str(filters.get("end_date", "") or "").strip()
    if end_date:
        clauses.append("v.order_purchase_timestamp <= %s")
        params.append(f"{end_date} 23:59:59")

    state = str(filters.get("customer_state", "") or "").strip().upper()
    if state:
        clauses.append("c.customer_state = %s")
        params.append(state)

    shipping_mode = str(filters.get("shipping_mode", "") or "").strip()
    if shipping_mode:
        clauses.append("v.shipping_mode = %s")
        params.append(shipping_mode)

    min_val_raw = filters.get("min_order_value", "")
    if min_val_raw is not None and str(min_val_raw).strip() != "":
        min_val = float(min_val_raw)
        if min_val < 0:
            raise ValueError("Minimum order value cannot be negative.")
        clauses.append("v.gross_order_total >= %s")
        params.append(min_val)

    category = str(filters.get("category", "") or "").strip()
    if category:
        clauses.append(
            """EXISTS (
                SELECT 1
                FROM order_items oi_f
                INNER JOIN products p_f ON oi_f.product_id = p_f.product_id
                WHERE oi_f.order_id = v.order_id
                  AND p_f.product_category_name = %s
            )"""
        )
        params.append(category)

    payment_type = str(filters.get("payment_type", "") or "").strip()
    if payment_type:
        clauses.append(
            """EXISTS (
                SELECT 1
                FROM payments pay_f
                WHERE pay_f.order_id = v.order_id
                  AND pay_f.payment_type = %s
            )"""
        )
        params.append(payment_type)

    return "WHERE " + "\n  AND ".join(clauses), params


def get_dashboard_kpis(filters):
    """Compute the 5 live KPI metrics over qualifying orders."""
    where_sql, params = _build_order_where(filters)
    sql = f"""
        SELECT
            ROUND(COALESCE(SUM(v.gross_order_total), 0), 2) AS total_revenue_brl,
            COUNT(*) AS total_orders,
            ROUND(COALESCE(SUM(v.gross_order_total) / NULLIF(COUNT(*), 0), 0), 2) AS avg_order_value_brl,
            COUNT(DISTINCT c.customer_unique_id) AS unique_customers,
            ROUND(AVG(rev_agg.order_avg_score), 2) AS avg_review_score
        FROM v_order_totals v
        INNER JOIN customers c
            ON v.customer_id = c.customer_id
        LEFT JOIN (
            SELECT order_id, AVG(review_score) AS order_avg_score
            FROM reviews
            GROUP BY order_id
        ) rev_agg
            ON v.order_id = rev_agg.order_id
        {where_sql}
    """.strip()

    res = execute_select(sql, params)
    row = res["rows"][0] if res["rows"] else [0.0, 0, 0.0, 0, None]
    return {
        "kpis": {
            "total_revenue_brl": row[0],
            "total_orders": row[1],
            "avg_order_value_brl": row[2],
            "unique_customers": row[3],
            "avg_review_score": row[4],
        },
        "sql_executed": sql,
        "params": params,
        "runtime_ms": res["runtime_ms"],
    }


def get_dashboard_charts(filters):
    """Execute the 4 Chart.js queries over qualifying orders."""
    where_sql, params = _build_order_where(filters)

    # 1. Monthly revenue trend (line chart)
    sql_monthly = f"""
        SELECT
            CONCAT(YEAR(v.order_purchase_timestamp), '-', LPAD(MONTH(v.order_purchase_timestamp), 2, '0')) AS order_month,
            ROUND(SUM(v.gross_order_total), 2) AS revenue_brl,
            COUNT(*) AS order_count
        FROM v_order_totals v
        INNER JOIN customers c
            ON v.customer_id = c.customer_id
        {where_sql}
        GROUP BY CONCAT(YEAR(v.order_purchase_timestamp), '-', LPAD(MONTH(v.order_purchase_timestamp), 2, '0'))
        ORDER BY order_month ASC
    """.strip()
    monthly_res = execute_select(sql_monthly, params)

    # 2. Top 10 product categories by revenue (horizontal bar chart)
    sql_categories = f"""
        SELECT
            COALESCE(cat.product_category_name_english, p.product_category_name, 'uncategorized') AS category_name,
            ROUND(SUM(oi.price + oi.freight_value), 2) AS revenue_brl
        FROM order_items oi
        INNER JOIN v_order_totals v
            ON oi.order_id = v.order_id
        INNER JOIN customers c
            ON v.customer_id = c.customer_id
        INNER JOIN products p
            ON oi.product_id = p.product_id
        LEFT JOIN categories cat
            ON p.product_category_name = cat.product_category_name
        {where_sql}
        GROUP BY COALESCE(cat.product_category_name_english, p.product_category_name, 'uncategorized')
        ORDER BY revenue_brl DESC
        LIMIT 10
    """.strip()
    cat_res = execute_select(sql_categories, params)

    # 3. Payment method share (doughnut chart — share of total payment value in BRL)
    sql_payments = f"""
        SELECT
            pay.payment_type,
            ROUND(SUM(pay.payment_value), 2) AS total_payment_brl
        FROM payments pay
        INNER JOIN v_order_totals v
            ON pay.order_id = v.order_id
        INNER JOIN customers c
            ON v.customer_id = c.customer_id
        {where_sql}
        GROUP BY pay.payment_type
        ORDER BY total_payment_brl DESC
    """.strip()
    pay_res = execute_select(sql_payments, params)

    # 4. Revenue by customer state (bar chart)
    sql_states = f"""
        SELECT
            c.customer_state,
            ROUND(SUM(v.gross_order_total), 2) AS revenue_brl
        FROM v_order_totals v
        INNER JOIN customers c
            ON v.customer_id = c.customer_id
        {where_sql}
        GROUP BY c.customer_state
        ORDER BY revenue_brl DESC
        LIMIT 15
    """.strip()
    state_res = execute_select(sql_states, params)

    return {
        "monthly": {
            "labels": [r[0] for r in monthly_res["rows"]],
            "values": [r[1] for r in monthly_res["rows"]],
            "sql_executed": sql_monthly,
            "params": params,
            "runtime_ms": monthly_res["runtime_ms"],
        },
        "categories": {
            "labels": [r[0] for r in cat_res["rows"]],
            "values": [r[1] for r in cat_res["rows"]],
            "sql_executed": sql_categories,
            "params": params,
            "runtime_ms": cat_res["runtime_ms"],
        },
        "payments": {
            "labels": [r[0] for r in pay_res["rows"]],
            "values": [r[1] for r in pay_res["rows"]],
            "sql_executed": sql_payments,
            "params": params,
            "runtime_ms": pay_res["runtime_ms"],
        },
        "states": {
            "labels": [r[0] for r in state_res["rows"]],
            "values": [r[1] for r in state_res["rows"]],
            "sql_executed": sql_states,
            "params": params,
            "runtime_ms": state_res["runtime_ms"],
        },
    }


def get_filtered_orders(filters, sort_by="order_purchase_timestamp", sort_dir="DESC", page=1, page_size=20):
    """Return paginated, sorted orders matching the global dashboard filters."""
    where_sql, params = _build_order_where(filters)
    safe_sort_expr = ALLOWED_ORDER_SORT_COLS.get(sort_by, "v.order_purchase_timestamp")
    safe_dir = "ASC" if str(sort_dir).upper() == "ASC" else "DESC"
    safe_page_size = max(5, min(int(page_size), 100))
    safe_page = max(1, int(page))

    count_sql = f"""
        SELECT COUNT(*)
        FROM v_order_totals v
        INNER JOIN customers c ON v.customer_id = c.customer_id
        {where_sql}
    """.strip()
    count_res = execute_select(count_sql, params)
    total_rows = int(count_res["rows"][0][0]) if count_res["rows"] else 0

    total_pages = max(1, math.ceil(total_rows / safe_page_size))
    safe_page = min(safe_page, total_pages)
    offset = (safe_page - 1) * safe_page_size

    data_sql = f"""
        SELECT
            v.order_id,
            v.order_purchase_timestamp,
            c.customer_state,
            v.order_status,
            v.gross_order_total,
            v.shipping_mode
        FROM v_order_totals v
        INNER JOIN customers c
            ON v.customer_id = c.customer_id
        {where_sql}
        ORDER BY {safe_sort_expr} {safe_dir}
        LIMIT %s OFFSET %s
    """.strip()
    data_params = list(params) + [safe_page_size, offset]
    res = execute_select(data_sql, data_params)

    return {
        "columns": res["columns"],
        "rows": res["rows"],
        "total_rows": total_rows,
        "page": safe_page,
        "page_size": safe_page_size,
        "total_pages": total_pages,
        "sql_executed": data_sql,
        "params": data_params,
        "runtime_ms": res["runtime_ms"],
    }


def export_filtered_orders_csv(filters, sort_by="order_purchase_timestamp", sort_dir="DESC"):
    """Export ALL matching filtered orders (not just the current page) as CSV text."""
    where_sql, params = _build_order_where(filters)
    safe_sort_expr = ALLOWED_ORDER_SORT_COLS.get(sort_by, "v.order_purchase_timestamp")
    safe_dir = "ASC" if str(sort_dir).upper() == "ASC" else "DESC"

    sql = f"""
        SELECT
            v.order_id,
            v.order_purchase_timestamp,
            c.customer_state,
            v.order_status,
            v.gross_order_total,
            v.shipping_mode
        FROM v_order_totals v
        INNER JOIN customers c
            ON v.customer_id = c.customer_id
        {where_sql}
        ORDER BY {safe_sort_expr} {safe_dir}
    """.strip()
    res = execute_select(sql, params)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(res["columns"])
    writer.writerows(res["rows"])
    return output.getvalue()
