"""
Stage 4: CRUD operations, transactional order placement, and whitelisted
table explorer helpers for E-Commerce Sales Analytics.

All user-supplied values are passed exclusively via %s placeholders.
"""

from datetime import datetime, timedelta
import math
import uuid

import mysql.connector

from db import format_mysql_error, get_connection, serialize_value

ALLOWED_ORDER_STATUSES = (
    "created",
    "approved",
    "invoiced",
    "processing",
    "shipped",
    "delivered",
    "unavailable",
    "canceled",
)
ALLOWED_PAYMENT_TYPES = ("credit_card", "boleto", "voucher", "debit_card")
ALLOWED_PACKAGING = ("plastic", "recycled", "minimal")
ALLOWED_SHIPPING_MODES = ("standard", "express", "local")

# Same simulated CO2 formula documented in Stage 2 (generate_sustainability.py)
BASE_CO2_BY_MODE = {
    "local": 0.60,
    "standard": 1.80,
    "express": 4.20,
}
FREIGHT_CO2_PER_BRL = 0.04

# Strict whitelist for Database Table Explorer (prevents arbitrary SQL/table access)
TABLE_CONFIG = {
    "customers": {
        "is_snapshot": False,
        "columns": [
            "customer_id",
            "customer_unique_id",
            "customer_zip_code_prefix",
            "customer_city",
            "customer_state",
        ],
        "searchable": ["customer_id", "customer_unique_id", "customer_city", "customer_state", "customer_zip_code_prefix"],
        "default_sort": ("customer_city", "ASC"),
    },
    "products": {
        "is_snapshot": False,
        "columns": [
            "product_id",
            "product_category_name",
            "current_price",
            "product_weight_g",
            "product_length_cm",
            "product_height_cm",
            "product_width_cm",
            "product_photos_qty",
        ],
        "searchable": ["product_id", "product_category_name"],
        "default_sort": ("product_id", "ASC"),
    },
    "orders": {
        "is_snapshot": False,
        "columns": [
            "order_id",
            "customer_id",
            "order_status",
            "order_purchase_timestamp",
            "order_delivered_customer_date",
            "order_estimated_delivery_date",
        ],
        "searchable": ["order_id", "customer_id", "order_status"],
        "default_sort": ("order_purchase_timestamp", "DESC"),
    },
    "order_items": {
        "is_snapshot": False,
        "columns": [
            "order_id",
            "order_item_id",
            "product_id",
            "seller_id",
            "price",
            "freight_value",
            "shipping_limit_date",
        ],
        "searchable": ["order_id", "product_id", "seller_id"],
        "default_sort": ("shipping_limit_date", "DESC"),
    },
    "payments": {
        "is_snapshot": False,
        "columns": [
            "order_id",
            "payment_sequential",
            "payment_type",
            "payment_installments",
            "payment_value",
        ],
        "searchable": ["order_id", "payment_type"],
        "default_sort": ("order_id", "ASC"),
    },
    "sellers": {
        "is_snapshot": False,
        "columns": [
            "seller_id",
            "seller_zip_code_prefix",
            "seller_city",
            "seller_state",
        ],
        "searchable": ["seller_id", "seller_city", "seller_state", "seller_zip_code_prefix"],
        "default_sort": ("seller_city", "ASC"),
    },
    "categories": {
        "is_snapshot": False,
        "columns": ["product_category_name", "product_category_name_english"],
        "searchable": ["product_category_name", "product_category_name_english"],
        "default_sort": ("product_category_name", "ASC"),
    },
    "reviews": {
        "is_snapshot": False,
        "columns": [
            "review_id",
            "order_id",
            "review_score",
            "review_comment_title",
            "review_creation_date",
        ],
        "searchable": ["review_id", "order_id", "review_comment_title"],
        "default_sort": ("review_creation_date", "DESC"),
    },
    "shipping_sustainability": {
        "is_snapshot": False,
        "columns": [
            "sustainability_id",
            "order_id",
            "packaging_type",
            "shipping_mode",
            "est_co2_kg",
        ],
        "searchable": ["order_id", "packaging_type", "shipping_mode"],
        "default_sort": ("sustainability_id", "DESC"),
    },
    "raw_sales_log": {
        "is_snapshot": True,
        "columns": [
            "order_id",
            "order_item_id",
            "payment_sequential",
            "order_status",
            "customer_state",
            "product_category_name_english",
            "price",
            "freight_value",
            "payment_type",
            "payment_value",
            "packaging_type",
            "shipping_mode",
            "est_co2_kg",
        ],
        "searchable": ["order_id", "customer_state", "product_category_name_english", "payment_type"],
        "default_sort": ("order_purchase_timestamp", "DESC"),
    },
}


def _optional_non_negative_int(value, field_name):
    """Parse an optional non-negative integer; return None if blank."""
    if value is None or str(value).strip() == "":
        return None
    parsed = int(value)
    if parsed < 0:
        raise ValueError(f"{field_name} cannot be negative.")
    return parsed


def _optional_non_negative_float(value, field_name):
    """Parse an optional non-negative decimal; return None if blank."""
    if value is None or str(value).strip() == "":
        return None
    parsed = float(value)
    if parsed < 0:
        raise ValueError(f"{field_name} cannot be negative.")
    return round(parsed, 2)


def get_manage_options():
    """Fetch live dropdown options from MySQL for the Data Management page."""
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT product_category_name, product_category_name_english
            FROM categories
            ORDER BY COALESCE(product_category_name_english, product_category_name) ASC
            """
        )
        categories = cursor.fetchall()

        # Prioritize newly created customers (0 orders yet) at the top
        cursor.execute(
            """
            SELECT
                c.customer_id,
                c.customer_city,
                c.customer_state,
                COUNT(o.order_id) AS order_count
            FROM customers c
            LEFT JOIN orders o ON c.customer_id = o.customer_id
            GROUP BY c.customer_id, c.customer_city, c.customer_state
            ORDER BY (COUNT(o.order_id) = 0) DESC, MAX(o.order_purchase_timestamp) DESC
            LIMIT 100
            """
        )
        customers = cursor.fetchall()

        # Prioritize new products (0 order_items) and priced products at the top
        cursor.execute(
            """
            SELECT
                p.product_id,
                COALESCE(cat.product_category_name_english, p.product_category_name, 'uncategorized') AS category_label,
                p.current_price,
                p.product_weight_g,
                COUNT(oi.order_id) AS item_ref_count
            FROM products p
            LEFT JOIN categories cat ON p.product_category_name = cat.product_category_name
            LEFT JOIN order_items oi ON p.product_id = oi.product_id
            GROUP BY p.product_id, category_label, p.current_price, p.product_weight_g
            ORDER BY (COUNT(oi.order_id) = 0) DESC, (p.current_price IS NOT NULL) DESC, COUNT(oi.order_id) DESC
            LIMIT 120
            """
        )
        products = cursor.fetchall()
        for prod in products:
            prod["current_price"] = serialize_value(prod["current_price"])

        cursor.execute(
            """
            SELECT s.seller_id, s.seller_city, s.seller_state, COUNT(oi.order_id) AS items_sold
            FROM sellers s
            LEFT JOIN order_items oi ON s.seller_id = oi.seller_id
            GROUP BY s.seller_id, s.seller_city, s.seller_state
            ORDER BY items_sold DESC
            LIMIT 120
            """
        )
        sellers = cursor.fetchall()

        cursor.execute(
            """
            SELECT
                o.order_id,
                o.order_status,
                o.order_purchase_timestamp,
                c.customer_city,
                c.customer_state
            FROM orders o
            INNER JOIN customers c ON o.customer_id = c.customer_id
            ORDER BY o.order_purchase_timestamp DESC
            LIMIT 100
            """
        )
        orders = cursor.fetchall()
        for ord_row in orders:
            ord_row["order_purchase_timestamp"] = serialize_value(ord_row["order_purchase_timestamp"])

        return {
            "categories": categories,
            "customers": customers,
            "products": products,
            "sellers": sellers,
            "orders": orders,
            "allowed_order_statuses": list(ALLOWED_ORDER_STATUSES),
            "allowed_payment_types": list(ALLOWED_PAYMENT_TYPES),
            "allowed_packaging": list(ALLOWED_PACKAGING),
            "allowed_shipping_modes": list(ALLOWED_SHIPPING_MODES),
        }
    finally:
        cursor.close()
        conn.close()


def create_customer(payload):
    """Validate and insert a new customer row into customers."""
    city = str(payload.get("customer_city", "")).strip()
    state = str(payload.get("customer_state", "")).strip().upper()
    zip_raw = str(payload.get("customer_zip_code_prefix", "")).strip()

    if not city or len(city) > 50:
        raise ValueError("Customer city is required (1 to 50 characters).")
    if len(state) != 2 or not state.isalpha():
        raise ValueError("Customer state must be exactly 2 letters (e.g., SP).")
    if not zip_raw.isdigit() or len(zip_raw) > 5:
        raise ValueError("Zip code prefix must be 1 to 5 digits.")

    zip_prefix = zip_raw.zfill(5)
    customer_id = uuid.uuid4().hex
    customer_unique_id = uuid.uuid4().hex

    sql = """
        INSERT INTO customers (
            customer_id,
            customer_unique_id,
            customer_zip_code_prefix,
            customer_city,
            customer_state
        )
        VALUES (%s, %s, %s, %s, %s)
    """.strip()
    params = [customer_id, customer_unique_id, zip_prefix, city, state]

    conn = get_connection()
    cursor = conn.cursor()
    try:
        conn.start_transaction()
        cursor.execute(sql, tuple(params))
        conn.commit()
        return {
            "message": f"Customer created successfully ({city}, {state}).",
            "customer_id": customer_id,
            "customer_unique_id": customer_unique_id,
            "transaction_status": "COMMITTED",
            "statements_executed": [{"sql": sql, "params": params}],
        }
    except mysql.connector.Error as exc:
        conn.rollback()
        raise RuntimeError(format_mysql_error(exc)) from exc
    finally:
        cursor.close()
        conn.close()


def create_product(payload):
    """Validate and insert a new product row into products."""
    raw_cat = payload.get("product_category_name")
    category = str(raw_cat).strip() if raw_cat is not None and str(raw_cat).strip() != "" else None

    current_price = _optional_non_negative_float(payload.get("current_price"), "Current price")
    weight_g = _optional_non_negative_int(payload.get("product_weight_g"), "Weight (g)")
    length_cm = _optional_non_negative_int(payload.get("product_length_cm"), "Length (cm)")
    height_cm = _optional_non_negative_int(payload.get("product_height_cm"), "Height (cm)")
    width_cm = _optional_non_negative_int(payload.get("product_width_cm"), "Width (cm)")
    photos_qty = _optional_non_negative_int(payload.get("product_photos_qty"), "Photos qty")
    name_len = _optional_non_negative_int(payload.get("product_name_length"), "Name length")
    desc_len = _optional_non_negative_int(payload.get("product_description_length"), "Description length")

    product_id = uuid.uuid4().hex
    sql = """
        INSERT INTO products (
            product_id,
            product_category_name,
            product_name_length,
            product_description_length,
            product_photos_qty,
            product_weight_g,
            product_length_cm,
            product_height_cm,
            product_width_cm,
            current_price
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """.strip()
    params = [
        product_id,
        category,
        name_len,
        desc_len,
        photos_qty,
        weight_g,
        length_cm,
        height_cm,
        width_cm,
        current_price,
    ]

    conn = get_connection()
    cursor = conn.cursor()
    try:
        conn.start_transaction()
        cursor.execute(sql, tuple(params))
        conn.commit()
        return {
            "message": f"Product created successfully (ID: {product_id}).",
            "product_id": product_id,
            "transaction_status": "COMMITTED",
            "statements_executed": [{"sql": sql, "params": params}],
        }
    except mysql.connector.Error as exc:
        conn.rollback()
        raise RuntimeError(format_mysql_error(exc)) from exc
    finally:
        cursor.close()
        conn.close()


def create_order_transaction(payload):
    """
    Place a new order with multiple items, payment, and simulated sustainability
    inside a single atomic MySQL transaction.
    """
    customer_id = str(payload.get("customer_id", "")).strip()
    order_status = str(payload.get("order_status", "created")).strip()
    payment_type = str(payload.get("payment_type", "credit_card")).strip()
    installments = _optional_non_negative_int(payload.get("payment_installments", 1), "Payment installments")
    packaging_type = str(payload.get("packaging_type", "recycled")).strip()
    shipping_mode = str(payload.get("shipping_mode", "standard")).strip()
    raw_items = payload.get("items") or []

    if len(customer_id) != 32:
        raise ValueError("Please select a valid customer.")
    if order_status not in ALLOWED_ORDER_STATUSES:
        raise ValueError(f"Invalid order_status: {order_status}")
    if payment_type not in ALLOWED_PAYMENT_TYPES:
        raise ValueError(f"Invalid payment_type: {payment_type}")
    if installments is None or installments < 1:
        raise ValueError("Payment installments must be at least 1.")
    if packaging_type not in ALLOWED_PACKAGING:
        raise ValueError(f"Invalid packaging_type: {packaging_type}")
    if shipping_mode not in ALLOWED_SHIPPING_MODES:
        raise ValueError(f"Invalid shipping_mode: {shipping_mode}")
    if not isinstance(raw_items, list) or len(raw_items) == 0:
        raise ValueError("An order must include at least one order item.")

    parsed_items = []
    for idx, item in enumerate(raw_items, start=1):
        product_id = str(item.get("product_id", "")).strip()
        seller_id = str(item.get("seller_id", "")).strip()
        price = _optional_non_negative_float(item.get("price"), f"Item {idx} price")
        freight = _optional_non_negative_float(item.get("freight_value"), f"Item {idx} freight")
        if len(product_id) != 32 or len(seller_id) != 32:
            raise ValueError(f"Item {idx} must have a valid product and seller.")
        if price is None or freight is None:
            raise ValueError(f"Item {idx} requires both price and freight_value.")
        parsed_items.append((idx, product_id, seller_id, price, freight))

    order_id = uuid.uuid4().hex
    now = datetime.now()
    purchase_ts = now.strftime("%Y-%m-%d %H:%M:%S")
    est_delivery_ts = (now + timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
    ship_limit_ts = (now + timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")

    total_payment = round(sum(item[3] + item[4] for item in parsed_items), 2)
    total_freight = round(sum(item[4] for item in parsed_items), 2)
    est_co2_kg = round(BASE_CO2_BY_MODE[shipping_mode] + (FREIGHT_CO2_PER_BRL * total_freight), 3)

    sql_order = """
        INSERT INTO orders (
            order_id, customer_id, order_status, order_purchase_timestamp, order_estimated_delivery_date
        )
        VALUES (%s, %s, %s, %s, %s)
    """.strip()
    params_order = [order_id, customer_id, order_status, purchase_ts, est_delivery_ts]

    sql_item = """
        INSERT INTO order_items (
            order_id, order_item_id, product_id, seller_id, shipping_limit_date, price, freight_value
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
    """.strip()

    sql_payment = """
        INSERT INTO payments (
            order_id, payment_sequential, payment_type, payment_installments, payment_value
        )
        VALUES (%s, %s, %s, %s, %s)
    """.strip()
    params_payment = [order_id, 1, payment_type, installments, total_payment]

    sql_sustainability = """
        INSERT INTO shipping_sustainability (
            order_id, packaging_type, shipping_mode, est_co2_kg
        )
        VALUES (%s, %s, %s, %s)
    """.strip()
    params_sustainability = [order_id, packaging_type, shipping_mode, est_co2_kg]

    statements_log = []
    conn = get_connection()
    cursor = conn.cursor()
    try:
        conn.start_transaction()

        statements_log.append({"sql": sql_order, "params": params_order})
        cursor.execute(sql_order, tuple(params_order))

        for item_seq, prod_id, sell_id, price, freight in parsed_items:
            p_item = [order_id, item_seq, prod_id, sell_id, ship_limit_ts, price, freight]
            statements_log.append({"sql": sql_item, "params": p_item})
            cursor.execute(sql_item, tuple(p_item))

        statements_log.append({"sql": sql_payment, "params": params_payment})
        cursor.execute(sql_payment, tuple(params_payment))

        statements_log.append({"sql": sql_sustainability, "params": params_sustainability})
        cursor.execute(sql_sustainability, tuple(params_sustainability))

        conn.commit()
        return {
            "message": f"Order {order_id} placed with {len(parsed_items)} item(s) (Total: {total_payment:.2f} BRL, Simulated CO2: {est_co2_kg} kg).",
            "order_id": order_id,
            "payment_total": total_payment,
            "est_co2_kg": est_co2_kg,
            "is_simulated_sustainability": True,
            "transaction_status": "COMMITTED",
            "statements_executed": statements_log,
        }
    except mysql.connector.Error as exc:
        conn.rollback()
        err = RuntimeError(format_mysql_error(exc))
        err.statements_executed = statements_log
        err.transaction_status = "ROLLED BACK"
        raise err from exc
    finally:
        cursor.close()
        conn.close()


def update_order_status(order_id, new_status):
    """Update an existing order's order_status."""
    order_id = str(order_id or "").strip()
    new_status = str(new_status or "").strip()

    if len(order_id) != 32:
        raise ValueError("Valid 32-character order_id is required.")
    if new_status not in ALLOWED_ORDER_STATUSES:
        raise ValueError(f"Invalid order_status: {new_status}")

    sql = "UPDATE orders SET order_status = %s WHERE order_id = %s"
    params = [new_status, order_id]

    conn = get_connection()
    cursor = conn.cursor()
    try:
        conn.start_transaction()
        cursor.execute("SELECT COUNT(*) FROM orders WHERE order_id = %s", (order_id,))
        if cursor.fetchone()[0] == 0:
            conn.rollback()
            raise LookupError(f"Order {order_id} not found.")

        cursor.execute(sql, tuple(params))
        conn.commit()
        return {
            "message": f"Order {order_id} status updated to '{new_status}'.",
            "transaction_status": "COMMITTED",
            "statements_executed": [{"sql": sql, "params": params}],
        }
    except mysql.connector.Error as exc:
        conn.rollback()
        err = RuntimeError(format_mysql_error(exc))
        err.statements_executed = [{"sql": sql, "params": params}]
        err.transaction_status = "ROLLED BACK"
        raise err from exc
    finally:
        cursor.close()
        conn.close()


def update_product_price(product_id, new_price):
    """Update products.current_price without modifying historical order_items.price."""
    product_id = str(product_id or "").strip()
    if len(product_id) != 32:
        raise ValueError("Valid 32-character product_id is required.")

    parsed_price = _optional_non_negative_float(new_price, "Current price")
    if parsed_price is None:
        raise ValueError("Please enter a valid non-negative price.")

    sql = "UPDATE products SET current_price = %s WHERE product_id = %s"
    params = [parsed_price, product_id]

    conn = get_connection()
    cursor = conn.cursor()
    try:
        conn.start_transaction()
        cursor.execute("SELECT COUNT(*) FROM products WHERE product_id = %s", (product_id,))
        if cursor.fetchone()[0] == 0:
            conn.rollback()
            raise LookupError(f"Product {product_id} not found.")

        cursor.execute(sql, tuple(params))
        conn.commit()
        return {
            "message": f"Product {product_id} current_price updated to {parsed_price:.2f} BRL (historical order_items prices untouched).",
            "transaction_status": "COMMITTED",
            "statements_executed": [{"sql": sql, "params": params}],
        }
    except mysql.connector.Error as exc:
        conn.rollback()
        err = RuntimeError(format_mysql_error(exc))
        err.statements_executed = [{"sql": sql, "params": params}]
        err.transaction_status = "ROLLED BACK"
        raise err from exc
    finally:
        cursor.close()
        conn.close()


def delete_product(product_id):
    """
    Delete a product only if no order_items reference it.
    Relies on MySQL FOREIGN KEY ON DELETE RESTRICT and rolls back cleanly if blocked.
    """
    product_id = str(product_id or "").strip()
    if len(product_id) != 32:
        raise ValueError("Valid 32-character product_id is required.")

    sql = "DELETE FROM products WHERE product_id = %s"
    params = [product_id]

    conn = get_connection()
    cursor = conn.cursor()
    try:
        conn.start_transaction()
        cursor.execute("SELECT COUNT(*) FROM products WHERE product_id = %s", (product_id,))
        if cursor.fetchone()[0] == 0:
            conn.rollback()
            raise LookupError(f"Product {product_id} not found.")

        cursor.execute(sql, tuple(params))
        conn.commit()
        return {
            "message": f"Product {product_id} deleted successfully.",
            "transaction_status": "COMMITTED",
            "statements_executed": [{"sql": sql, "params": params}],
        }
    except mysql.connector.Error as exc:
        conn.rollback()
        err = RuntimeError(format_mysql_error(exc))
        err.errno = getattr(exc, "errno", None)
        err.statements_executed = [{"sql": sql, "params": params}]
        err.transaction_status = "ROLLED BACK"
        raise err from exc
    finally:
        cursor.close()
        conn.close()


def browse_table(table_name, search="", sort_by="", sort_dir="ASC", page=1, page_size=20):
    """
    Browse a whitelisted table with parameterized search, whitelisted sorting,
    and server-side LIMIT/OFFSET pagination.
    """
    config = TABLE_CONFIG.get(table_name)
    if not config:
        raise ValueError(f"Table '{table_name}' is not permitted in the explorer.")

    columns = config["columns"]
    default_col, default_dir = config["default_sort"]

    safe_sort_col = sort_by if sort_by in columns else default_col
    safe_sort_dir = "DESC" if str(sort_dir).upper() == "DESC" else "ASC"
    if not sort_by:
        safe_sort_dir = default_dir

    safe_page_size = max(5, min(int(page_size), 100))
    safe_page = max(1, int(page))

    search_term = str(search or "").strip()
    where_clause = ""
    where_params = []
    if search_term:
        like_clauses = [f"CAST({col} AS CHAR) LIKE %s" for col in config["searchable"]]
        where_clause = "WHERE " + " OR ".join(like_clauses)
        pattern = f"%{search_term}%"
        where_params = [pattern] * len(config["searchable"])

    cols_sql = ", ".join(columns)
    count_sql = f"SELECT COUNT(*) FROM {table_name} {where_clause}".strip()

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(count_sql, tuple(where_params))
        total_rows = int(cursor.fetchone()[0])

        total_pages = max(1, math.ceil(total_rows / safe_page_size))
        safe_page = min(safe_page, total_pages)
        offset = (safe_page - 1) * safe_page_size

        data_sql = (
            f"SELECT {cols_sql} FROM {table_name} {where_clause} "
            f"ORDER BY {safe_sort_col} {safe_sort_dir} LIMIT %s OFFSET %s"
        ).strip()
        data_params = where_params + [safe_page_size, offset]

        cursor.execute(data_sql, tuple(data_params))
        rows = [[serialize_value(cell) for cell in row] for row in cursor.fetchall()]

        return {
            "table_name": table_name,
            "is_snapshot": config["is_snapshot"],
            "columns": columns,
            "rows": rows,
            "total_rows": total_rows,
            "page": safe_page,
            "page_size": safe_page_size,
            "total_pages": total_pages,
            "sort_by": safe_sort_col,
            "sort_dir": safe_sort_dir,
            "sql_executed": data_sql,
            "params": data_params,
        }
    finally:
        cursor.close()
        conn.close()
