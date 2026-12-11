"""
Stage 3: Main Flask application for E-Commerce Sales Analytics.

Serves the frontend static files on http://127.0.0.1:5000/ and exposes
SQL-backed API routes for system status, sample orders, and named queries.

Usage:
    python backend/app.py
"""

from pathlib import Path
from flask import Flask, Response, jsonify, request, send_from_directory
import mysql.connector

from db import ensure_stage4_migrations, ensure_views, execute_select, test_db_health
from queries import QUERIES, build_query_params, list_queries_metadata
from crud import (
    TABLE_CONFIG,
    browse_table,
    create_customer,
    create_order_transaction,
    create_product,
    delete_product,
    get_manage_options,
    update_order_status,
    update_product_price,
)
from dashboard import (
    export_filtered_orders_csv,
    get_dashboard_charts,
    get_dashboard_filter_options,
    get_dashboard_kpis,
    get_filtered_orders,
)
from explorer import (
    get_entity_sample,
    get_er_schema,
    get_normalization_for_order,
    get_normalization_sample_orders,
    get_storage_comparison,
    run_relationship_sample,
)
from insights import get_all_insights

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"

app = Flask(__name__, static_folder=str(FRONTEND_DIR), static_url_path="")


@app.route("/")
def index():
    """Serve the Stage 3 barebones homepage."""
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.route("/manage")
@app.route("/manage.html")
def manage_page():
    """Serve the Stage 4 Data Management & CRUD webpage."""
    return send_from_directory(FRONTEND_DIR, "manage.html")


@app.route("/dashboard")
@app.route("/dashboard.html")
def dashboard_page():
    """Serve the Stage 5 Interactive Analytics Dashboard."""
    return send_from_directory(FRONTEND_DIR, "dashboard.html")


@app.route("/er")
@app.route("/er.html")
def er_page():
    """Serve the Stage 6 Interactive ER Diagram."""
    return send_from_directory(FRONTEND_DIR, "er.html")


@app.route("/normalization")
@app.route("/normalization.html")
def normalization_page():
    """Serve the Stage 6 Normalization Explorer."""
    return send_from_directory(FRONTEND_DIR, "normalization.html")


@app.route("/insights")
@app.route("/insights.html")
def insights_page():
    """Serve the Stage 7 Sustainability & Societal Insights page."""
    return send_from_directory(FRONTEND_DIR, "insights.html")


@app.route("/api/status", methods=["GET"])
def api_status():
    """Return live Flask status, MySQL connection health, and table counts."""
    try:
        db_info = test_db_health()
        return jsonify({
            "flask_status": "online",
            "mysql_connected": db_info["connected"],
            "database": db_info["database"],
            "counts": db_info["counts"],
        })
    except mysql.connector.Error as exc:
        return jsonify({
            "flask_status": "online",
            "mysql_connected": False,
            "error": str(exc),
            "counts": None,
        }), 500


@app.route("/api/sample-orders", methods=["GET"])
def api_sample_orders():
    """Fetch 5 sample order records from MySQL via v_order_totals."""
    sql = """
        SELECT
            v.order_id,
            v.order_status,
            v.order_purchase_timestamp,
            c.customer_city,
            c.customer_state,
            v.item_count,
            v.gross_order_total,
            v.payment_total,
            v.packaging_type,
            v.shipping_mode,
            v.est_co2_kg
        FROM v_order_totals v
        INNER JOIN customers c
            ON v.customer_id = c.customer_id
        ORDER BY v.order_purchase_timestamp DESC
        LIMIT %s
    """.strip()
    params = [5]

    try:
        result = execute_select(sql, params)
        return jsonify({
            "columns": result["columns"],
            "rows": result["rows"],
            "sql_executed": sql,
            "params": params,
            "row_count": result["row_count"],
            "runtime_ms": result["runtime_ms"],
        })
    except mysql.connector.Error as exc:
        return jsonify({"error": f"Database error: {exc}"}), 500


@app.route("/api/queries", methods=["GET"])
def api_queries():
    """Return metadata for all named SQL queries."""
    return jsonify({"queries": list_queries_metadata()})


@app.route("/api/run/<query_id>", methods=["POST"])
def api_run_query(query_id):
    """Execute a named parameterized SQL query with JSON filter inputs."""
    query_def = QUERIES.get(query_id)
    if not query_def:
        return jsonify({"error": f"Unknown query_id: {query_id}"}), 404

    payload = request.get_json(silent=True) or {}
    try:
        bound_params = build_query_params(query_def, payload)
    except (TypeError, ValueError) as exc:
        return jsonify({"error": f"Invalid parameter value: {exc}"}), 400

    try:
        result = execute_select(query_def["sql"], bound_params)
        return jsonify({
            "query_id": query_def["id"],
            "title": query_def["title"],
            "columns": result["columns"],
            "rows": result["rows"],
            "sql_executed": query_def["sql"],
            "params": bound_params,
            "row_count": result["row_count"],
            "runtime_ms": result["runtime_ms"],
        })
    except mysql.connector.Error as exc:
        return jsonify({"error": f"Database query failed: {exc}"}), 500


# ---------------------------------------------------------------------------
# Stage 4: Data Management (CRUD) & Whitelisted Table Explorer Routes
# ---------------------------------------------------------------------------

@app.route("/api/manage/options", methods=["GET"])
def api_manage_options():
    """Return live dropdown data and permitted enum values for Stage 4 forms."""
    try:
        data = get_manage_options()
        data["explorer_tables"] = [
            {"name": name, "is_snapshot": cfg["is_snapshot"], "columns": cfg["columns"]}
            for name, cfg in TABLE_CONFIG.items()
        ]
        return jsonify(data)
    except mysql.connector.Error as exc:
        return jsonify({"error": f"Failed to load options: {exc}"}), 500


@app.route("/api/customers", methods=["POST"])
def api_create_customer():
    """Insert a new customer record."""
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(create_customer(payload)), 201
    except ValueError as exc:
        return jsonify({"error": str(exc), "transaction_status": "ROLLED BACK"}), 400
    except RuntimeError as exc:
        return jsonify({"error": str(exc), "transaction_status": "ROLLED BACK"}), 400


@app.route("/api/products", methods=["POST"])
def api_create_product():
    """Insert a new product record."""
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(create_product(payload)), 201
    except ValueError as exc:
        return jsonify({"error": str(exc), "transaction_status": "ROLLED BACK"}), 400
    except RuntimeError as exc:
        return jsonify({"error": str(exc), "transaction_status": "ROLLED BACK"}), 400


@app.route("/api/orders", methods=["POST"])
def api_create_order():
    """Place a multi-item order in a single atomic MySQL transaction."""
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(create_order_transaction(payload)), 201
    except ValueError as exc:
        return jsonify({"error": str(exc), "transaction_status": "ROLLED BACK"}), 400
    except RuntimeError as exc:
        return jsonify({
            "error": str(exc),
            "transaction_status": getattr(exc, "transaction_status", "ROLLED BACK"),
            "statements_executed": getattr(exc, "statements_executed", []),
        }), 400


@app.route("/api/orders/<order_id>/status", methods=["PATCH"])
def api_update_order_status(order_id):
    """Update an existing order's order_status."""
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(update_order_status(order_id, payload.get("order_status")))
    except LookupError as exc:
        return jsonify({"error": str(exc), "transaction_status": "ROLLED BACK"}), 404
    except (ValueError, RuntimeError) as exc:
        return jsonify({
            "error": str(exc),
            "transaction_status": getattr(exc, "transaction_status", "ROLLED BACK"),
            "statements_executed": getattr(exc, "statements_executed", []),
        }), 400


@app.route("/api/products/<product_id>/price", methods=["PATCH"])
def api_update_product_price(product_id):
    """Update products.current_price without altering historical order_items.price."""
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(update_product_price(product_id, payload.get("current_price")))
    except LookupError as exc:
        return jsonify({"error": str(exc), "transaction_status": "ROLLED BACK"}), 404
    except (ValueError, RuntimeError) as exc:
        return jsonify({
            "error": str(exc),
            "transaction_status": getattr(exc, "transaction_status", "ROLLED BACK"),
            "statements_executed": getattr(exc, "statements_executed", []),
        }), 400


@app.route("/api/products/<product_id>", methods=["DELETE"])
def api_delete_product(product_id):
    """Delete a product if no order_items reference it (FK ON DELETE RESTRICT)."""
    try:
        return jsonify(delete_product(product_id))
    except LookupError as exc:
        return jsonify({"error": str(exc), "transaction_status": "ROLLED BACK"}), 404
    except ValueError as exc:
        return jsonify({"error": str(exc), "transaction_status": "ROLLED BACK"}), 400
    except RuntimeError as exc:
        status_code = 409 if getattr(exc, "errno", None) == 1451 else 400
        return jsonify({
            "error": str(exc),
            "transaction_status": getattr(exc, "transaction_status", "ROLLED BACK"),
            "statements_executed": getattr(exc, "statements_executed", []),
        }), status_code


@app.route("/api/tables/<table_name>", methods=["GET"])
def api_browse_table(table_name):
    """Search, sort, and paginate a whitelisted MySQL table."""
    try:
        result = browse_table(
            table_name=table_name,
            search=request.args.get("search", ""),
            sort_by=request.args.get("sort_by", ""),
            sort_dir=request.args.get("sort_dir", "ASC"),
            page=request.args.get("page", 1),
            page_size=request.args.get("page_size", 20),
        )
        return jsonify(result)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except mysql.connector.Error as exc:
        return jsonify({"error": f"Database error: {exc}"}), 500


# ---------------------------------------------------------------------------
# Stage 5: Interactive Analytics Dashboard Routes
# ---------------------------------------------------------------------------

@app.route("/api/dashboard/options", methods=["GET"])
def api_dashboard_options():
    """Return dynamic filter bounds and dropdown options from MySQL."""
    try:
        return jsonify(get_dashboard_filter_options())
    except mysql.connector.Error as exc:
        return jsonify({"error": f"Database error: {exc}"}), 500


@app.route("/api/dashboard/kpis", methods=["POST"])
def api_dashboard_kpis():
    """Return the 5 live SQL-driven KPIs for the active global filters."""
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(get_dashboard_kpis(payload))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except mysql.connector.Error as exc:
        return jsonify({"error": f"Database error: {exc}"}), 500


@app.route("/api/dashboard/charts", methods=["POST"])
def api_dashboard_charts():
    """Return all 4 Chart.js datasets and their SQL queries."""
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(get_dashboard_charts(payload))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except mysql.connector.Error as exc:
        return jsonify({"error": f"Database error: {exc}"}), 500


@app.route("/api/dashboard/orders", methods=["POST"])
def api_dashboard_orders():
    """Return paginated, sorted orders matching the active global filters."""
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(
            get_filtered_orders(
                filters=payload,
                sort_by=payload.get("sort_by", "order_purchase_timestamp"),
                sort_dir=payload.get("sort_dir", "DESC"),
                page=payload.get("page", 1),
                page_size=payload.get("page_size", 20),
            )
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except mysql.connector.Error as exc:
        return jsonify({"error": f"Database error: {exc}"}), 500


@app.route("/api/dashboard/export", methods=["POST"])
def api_dashboard_export():
    """Export all orders matching the active global filters as CSV."""
    payload = request.get_json(silent=True) or {}
    try:
        csv_text = export_filtered_orders_csv(
            filters=payload,
            sort_by=payload.get("sort_by", "order_purchase_timestamp"),
            sort_dir=payload.get("sort_dir", "DESC"),
        )
        return Response(
            csv_text,
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=filtered_orders.csv"},
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except mysql.connector.Error as exc:
        return jsonify({"error": f"Database error: {exc}"}), 500


# ---------------------------------------------------------------------------
# Stage 6: Interactive ER Diagram & Normalization Explorer Routes
# ---------------------------------------------------------------------------

@app.route("/api/er/schema", methods=["GET"])
def api_er_schema():
    """Return live INFORMATION_SCHEMA tables, columns, keys, and relationships."""
    try:
        return jsonify(get_er_schema())
    except mysql.connector.Error as exc:
        return jsonify({"error": f"Database error: {exc}"}), 500


@app.route("/api/er/sample/<table_name>", methods=["GET"])
def api_er_sample(table_name):
    """Return 5 sample rows for a validated table or view."""
    try:
        return jsonify(get_entity_sample(table_name))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except mysql.connector.Error as exc:
        return jsonify({"error": f"Database error: {exc}"}), 500


@app.route("/api/er/relationship", methods=["POST"])
def api_er_relationship():
    """Execute a safe sample JOIN query for a validated FK constraint."""
    payload = request.get_json(silent=True) or {}
    constraint_name = str(payload.get("constraint_name", "")).strip()
    try:
        return jsonify(run_relationship_sample(constraint_name))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except mysql.connector.Error as exc:
        return jsonify({"error": f"Database error: {exc}"}), 500


@app.route("/api/normalization/samples", methods=["GET"])
def api_norm_samples():
    """Return real order_ids from raw_sales_log for the Normalization Explorer."""
    try:
        return jsonify({"orders": get_normalization_sample_orders()})
    except mysql.connector.Error as exc:
        return jsonify({"error": f"Database error: {exc}"}), 500


@app.route("/api/normalization/order/<order_id>", methods=["GET"])
def api_norm_order(order_id):
    """Return real order data across UNF, 1NF, 2NF, 3NF, and anomaly simulation."""
    try:
        return jsonify(get_normalization_for_order(order_id))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except mysql.connector.Error as exc:
        return jsonify({"error": f"Database error: {exc}"}), 500


@app.route("/api/normalization/storage", methods=["GET"])
def api_norm_storage():
    """Return INFORMATION_SCHEMA storage estimates and exact COUNT(*) comparison."""
    try:
        return jsonify(get_storage_comparison())
    except mysql.connector.Error as exc:
        return jsonify({"error": f"Database error: {exc}"}), 500


# ---------------------------------------------------------------------------
# Stage 7: Sustainability & Societal Insights Routes
# ---------------------------------------------------------------------------

@app.route("/api/insights", methods=["POST"])
def api_insights():
    """Return all 8 SQL-driven insights and 3 dynamic recommendations."""
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(get_all_insights(payload))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except mysql.connector.Error as exc:
        return jsonify({"error": f"Database error: {exc}"}), 500


if __name__ == "__main__":
    # Ensure Stage 3 views and Stage 4 non-destructive migrations exist
    ensure_views()
    ensure_stage4_migrations()
    app.run(host="127.0.0.1", port=5000, debug=True)
