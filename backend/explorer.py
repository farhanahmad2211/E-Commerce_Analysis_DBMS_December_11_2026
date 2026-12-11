"""
Stage 6: Read-only ER Diagram metadata (INFORMATION_SCHEMA) and
Normalization Explorer helpers.

Never modifies database records or accepts arbitrary SQL from the frontend.
"""

from db import execute_select, get_connection, serialize_value

NORMALIZED_TABLES = (
    "categories",
    "customers",
    "sellers",
    "products",
    "orders",
    "order_items",
    "payments",
    "reviews",
    "shipping_sustainability",
)


def get_er_schema():
    """
    Retrieve live table, column, key, constraint, and relationship metadata
    from MySQL INFORMATION_SCHEMA.
    """
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT TABLE_NAME, TABLE_TYPE, ENGINE, TABLE_ROWS
            FROM INFORMATION_SCHEMA.TABLES
            WHERE TABLE_SCHEMA = DATABASE()
            ORDER BY TABLE_NAME ASC
            """
        )
        tables_raw = cursor.fetchall()

        cursor.execute(
            """
            SELECT
                TABLE_NAME,
                COLUMN_NAME,
                COLUMN_TYPE,
                IS_NULLABLE,
                COLUMN_DEFAULT,
                COLUMN_KEY,
                EXTRA
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
            ORDER BY TABLE_NAME ASC, ORDINAL_POSITION ASC
            """
        )
        cols_raw = cursor.fetchall()

        cursor.execute(
            """
            SELECT
                tc.TABLE_NAME,
                tc.CONSTRAINT_NAME,
                tc.CONSTRAINT_TYPE,
                kcu.COLUMN_NAME,
                kcu.REFERENCED_TABLE_NAME,
                kcu.REFERENCED_COLUMN_NAME
            FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS tc
            LEFT JOIN INFORMATION_SCHEMA.KEY_COLUMN_USAGE kcu
                ON tc.CONSTRAINT_SCHEMA = kcu.CONSTRAINT_SCHEMA
               AND tc.TABLE_NAME = kcu.TABLE_NAME
               AND tc.CONSTRAINT_NAME = kcu.CONSTRAINT_NAME
            WHERE tc.TABLE_SCHEMA = DATABASE()
            ORDER BY tc.TABLE_NAME ASC, tc.CONSTRAINT_NAME ASC, kcu.ORDINAL_POSITION ASC
            """
        )
        constraints_raw = cursor.fetchall()

        cursor.execute(
            """
            SELECT tc.TABLE_NAME, cc.CONSTRAINT_NAME, cc.CHECK_CLAUSE
            FROM INFORMATION_SCHEMA.CHECK_CONSTRAINTS cc
            INNER JOIN INFORMATION_SCHEMA.TABLE_CONSTRAINTS tc
                ON cc.CONSTRAINT_SCHEMA = tc.CONSTRAINT_SCHEMA
               AND cc.CONSTRAINT_NAME = tc.CONSTRAINT_NAME
            WHERE cc.CONSTRAINT_SCHEMA = DATABASE()
            ORDER BY tc.TABLE_NAME ASC, cc.CONSTRAINT_NAME ASC
            """
        )
        checks_raw = cursor.fetchall()

        # Group columns and constraints per table
        cols_by_table = {}
        for col in cols_raw:
            cols_by_table.setdefault(col["TABLE_NAME"], []).append({
                "name": col["COLUMN_NAME"],
                "type": col["COLUMN_TYPE"],
                "nullable": col["IS_NULLABLE"] == "YES",
                "default": serialize_value(col["COLUMN_DEFAULT"]),
                "key": col["COLUMN_KEY"],
                "extra": col["EXTRA"],
            })

        unique_cols_by_table = {}
        pk_cols_by_table = {}
        fk_list = []

        for row in constraints_raw:
            tname = row["TABLE_NAME"]
            ctype = row["CONSTRAINT_TYPE"]
            cname = row["COLUMN_NAME"]
            if ctype == "PRIMARY KEY" and cname:
                pk_cols_by_table.setdefault(tname, []).append(cname)
            elif ctype == "UNIQUE" and cname:
                unique_cols_by_table.setdefault(tname, set()).add(cname)
            elif ctype == "FOREIGN KEY" and cname and row["REFERENCED_TABLE_NAME"]:
                fk_list.append({
                    "constraint_name": row["CONSTRAINT_NAME"],
                    "from_table": tname,
                    "from_column": cname,
                    "to_table": row["REFERENCED_TABLE_NAME"],
                    "to_column": row["REFERENCED_COLUMN_NAME"],
                })

        checks_by_table = {}
        for chk in checks_raw:
            checks_by_table.setdefault(chk["TABLE_NAME"], []).append({
                "name": chk["CONSTRAINT_NAME"],
                "clause": chk["CHECK_CLAUSE"],
            })

        # Derive accurate relationship cardinalities from actual constraints
        relationships = []
        for fk in fk_list:
            from_t = fk["from_table"]
            from_col = fk["from_column"]
            from_cols_meta = {c["name"]: c for c in cols_by_table.get(from_t, [])}
            is_nullable = from_cols_meta.get(from_col, {}).get("nullable", False)
            is_unique = from_col in unique_cols_by_table.get(from_t, set())
            is_sole_pk = pk_cols_by_table.get(from_t, []) == [from_col]

            cardinality = "1:1" if (is_unique or is_sole_pk) else "1:N"
            relationships.append({
                **fk,
                "cardinality": cardinality,
                "optional_child": is_nullable,
                "join_condition": f"{fk['from_table']}.{fk['from_column']} = {fk['to_table']}.{fk['to_column']}",
            })

        normalized_entities = []
        auxiliary_objects = []

        for tbl in tables_raw:
            tname = tbl["TABLE_NAME"]
            entry = {
                "name": tname,
                "table_type": tbl["TABLE_TYPE"],
                "engine": tbl["ENGINE"],
                "approx_rows": tbl["TABLE_ROWS"],
                "columns": cols_by_table.get(tname, []),
                "primary_key": pk_cols_by_table.get(tname, []),
                "unique_columns": sorted(unique_cols_by_table.get(tname, set())),
                "checks": checks_by_table.get(tname, []),
            }
            if tname in NORMALIZED_TABLES:
                normalized_entities.append(entry)
            else:
                auxiliary_objects.append(entry)

        return {
            "entities": normalized_entities,
            "auxiliary": auxiliary_objects,
            "relationships": relationships,
        }
    finally:
        cursor.close()
        conn.close()


def get_entity_sample(table_name):
    """Return 5 real sample rows for a validated table or view."""
    schema = get_er_schema()
    valid_names = {e["name"] for e in schema["entities"]} | {a["name"] for a in schema["auxiliary"]}
    if table_name not in valid_names:
        raise ValueError(f"Invalid table or view name: {table_name}")

    sql = f"SELECT * FROM `{table_name}` LIMIT %s"
    params = [5]
    res = execute_select(sql, params)
    return {
        "table_name": table_name,
        "columns": res["columns"],
        "rows": res["rows"],
        "sql_executed": sql,
        "params": params,
        "runtime_ms": res["runtime_ms"],
    }


def run_relationship_sample(constraint_name):
    """Run a safe JOIN query for a validated foreign key constraint."""
    schema = get_er_schema()
    rel = next((r for r in schema["relationships"] if r["constraint_name"] == constraint_name), None)
    if not rel:
        raise ValueError(f"Unknown foreign key constraint: {constraint_name}")

    child = rel["from_table"]
    parent = rel["to_table"]
    sql = (
        f"SELECT c.*, p.*\n"
        f"FROM `{child}` c\n"
        f"INNER JOIN `{parent}` p\n"
        f"    ON c.`{rel['from_column']}` = p.`{rel['to_column']}`\n"
        f"LIMIT %s"
    )
    params = [10]
    res = execute_select(sql, params)
    return {
        "relationship": rel,
        "columns": res["columns"],
        "rows": res["rows"],
        "sql_executed": sql,
        "params": params,
        "runtime_ms": res["runtime_ms"],
    }


def get_normalization_sample_orders():
    """Return real order_ids from raw_sales_log, prioritizing multi-item orders."""
    sql = """
        SELECT
            order_id,
            COUNT(*) AS raw_row_count,
            MAX(order_item_id) AS item_count,
            MAX(payment_sequential) AS payment_count
        FROM raw_sales_log
        GROUP BY order_id
        ORDER BY (MAX(order_item_id) > 1) DESC, (MAX(payment_sequential) > 1) DESC, raw_row_count DESC
        LIMIT %s
    """.strip()
    res = execute_select(sql, [25])
    return [
        {
            "order_id": r[0],
            "raw_row_count": r[1],
            "item_count": r[2],
            "payment_count": r[3],
        }
        for r in res["rows"]
    ]


def get_normalization_for_order(order_id):
    """Fetch real MySQL rows for an order across UNF, 1NF, 2NF, 3NF, and anomaly simulation."""
    order_id = str(order_id or "").strip()
    if len(order_id) != 32:
        raise ValueError("Please provide a valid 32-character order_id.")

    order_res = execute_select("SELECT * FROM orders WHERE order_id = %s", [order_id])
    if not order_res["rows"]:
        raise LookupError(f"Order {order_id} not found.")

    order_dict = dict(zip(order_res["columns"], order_res["rows"][0]))
    cust_id = order_dict["customer_id"]

    cust_res = execute_select("SELECT * FROM customers WHERE customer_id = %s", [cust_id])
    cust_dict = dict(zip(cust_res["columns"], cust_res["rows"][0])) if cust_res["rows"] else {}

    items_res = execute_select(
        """
        SELECT
            oi.*,
            p.product_category_name,
            cat.product_category_name_english,
            p.product_weight_g,
            s.seller_city,
            s.seller_state
        FROM order_items oi
        INNER JOIN products p ON oi.product_id = p.product_id
        LEFT JOIN categories cat ON p.product_category_name = cat.product_category_name
        INNER JOIN sellers s ON oi.seller_id = s.seller_id
        WHERE oi.order_id = %s
        ORDER BY oi.order_item_id ASC
        """.strip(),
        [order_id],
    )
    items_dicts = [dict(zip(items_res["columns"], r)) for r in items_res["rows"]]

    pay_res = execute_select(
        "SELECT * FROM payments WHERE order_id = %s ORDER BY payment_sequential ASC",
        [order_id],
    )
    pay_dicts = [dict(zip(pay_res["columns"], r)) for r in pay_res["rows"]]

    rev_res = execute_select("SELECT * FROM reviews WHERE order_id = %s", [order_id])
    rev_dicts = [dict(zip(rev_res["columns"], r)) for r in rev_res["rows"]]

    sust_res = execute_select("SELECT * FROM shipping_sustainability WHERE order_id = %s", [order_id])
    sust_dicts = [dict(zip(sust_res["columns"], r)) for r in sust_res["rows"]]

    raw_res = execute_select(
        """
        SELECT
            order_id, order_item_id, payment_sequential, order_status,
            customer_id, customer_city, customer_state,
            product_id, product_category_name_english,
            seller_id, seller_city, price, freight_value,
            payment_type, payment_value, packaging_type, shipping_mode, est_co2_kg
        FROM raw_sales_log
        WHERE order_id = %s
        ORDER BY order_item_id ASC, payment_sequential ASC
        """.strip(),
        [order_id],
    )

    # Read-only update anomaly simulation for this customer's city
    raw_cust_cnt_res = execute_select(
        "SELECT COUNT(*) FROM raw_sales_log WHERE customer_id = %s",
        [cust_id],
    )
    raw_cust_rows = int(raw_cust_cnt_res["rows"][0][0]) if raw_cust_cnt_res["rows"] else 0

    return {
        "order_id": order_id,
        "unf_conceptual": {
            "order_id": order_id,
            "order_status": order_dict.get("order_status"),
            "customer": cust_dict,
            "items_list": items_dicts,
            "payments_list": pay_dicts,
            "reviews_list": rev_dicts,
            "shipping_sustainability": sust_dicts[0] if sust_dicts else None,
        },
        "raw_sales_log": {
            "columns": raw_res["columns"],
            "rows": raw_res["rows"],
        },
        "normalized": {
            "orders": order_res,
            "customers": cust_res,
            "order_items": items_res,
            "payments": pay_res,
            "reviews": rev_res,
            "shipping_sustainability": sust_res,
        },
        "anomaly_simulation": {
            "customer_id": cust_id,
            "customer_unique_id": cust_dict.get("customer_unique_id"),
            "current_city": cust_dict.get("customer_city"),
            "raw_sales_log_rows_affected": raw_cust_rows,
            "normalized_customers_rows_affected": 1 if cust_dict else 0,
            "hypothetical_raw_sql": "UPDATE raw_sales_log SET customer_city = %s WHERE customer_id = %s;",
            "hypothetical_norm_sql": "UPDATE customers SET customer_city = %s WHERE customer_id = %s;",
        },
    }


def get_storage_comparison():
    """
    Compare INFORMATION_SCHEMA.TABLES storage estimates and exact COUNT(*)
    between raw_sales_log (Stage 2 snapshot) and the 9 normalized tables.
    """
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT
                TABLE_NAME,
                ROUND(DATA_LENGTH / 1024, 2) AS data_kb_est,
                ROUND(INDEX_LENGTH / 1024, 2) AS index_kb_est,
                ROUND((DATA_LENGTH + INDEX_LENGTH) / 1024, 2) AS total_kb_est
            FROM INFORMATION_SCHEMA.TABLES
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_TYPE = 'BASE TABLE'
            ORDER BY TABLE_NAME ASC
            """
        )
        meta_rows = cursor.fetchall()

        results = []
        for row in meta_rows:
            tname = row["TABLE_NAME"]
            if tname not in NORMALIZED_TABLES and tname != "raw_sales_log":
                continue
            cursor.execute(f"SELECT COUNT(*) AS exact_count FROM `{tname}`")
            exact_count = int(cursor.fetchone()["exact_count"])
            results.append({
                "table_name": tname,
                "category": "Stage 2 Snapshot (1NF)" if tname == "raw_sales_log" else "Normalized (3NF)",
                "exact_rows": exact_count,
                "data_kb_est": serialize_value(row["data_kb_est"]),
                "index_kb_est": serialize_value(row["index_kb_est"]),
                "total_kb_est": serialize_value(row["total_kb_est"]),
            })
        return {"tables": results}
    finally:
        cursor.close()
        conn.close()
