"""
Stage 3: Named, parameterized SQL queries for E-Commerce Sales Analytics.

Every query uses %s placeholders (never string concatenation) and aggregates
at the proper grain (via pre-aggregated derived tables or v_order_totals)
to prevent 1:N join inflation between order_items, payments, and reviews.
"""

QUERIES = {
    "q01_order_status_summary": {
        "id": "q01_order_status_summary",
        "title": "Order Count & Revenue by Status",
        "description": "Summarizes orders, item revenue, payment totals, and CO2 emissions by order_status using the v_order_totals VIEW.",
        "concept_tags": ["VIEW (v_order_totals)", "GROUP BY", "COUNT", "SUM", "AVG"],
        "params_spec": [
            {"name": "start_date", "label": "Start Date", "type": "str", "default": "2016-01-01 00:00:00"},
            {"name": "end_date", "label": "End Date", "type": "str", "default": "2019-12-31 23:59:59"},
        ],
        "param_order": ["start_date", "end_date"],
        "sql": """
            SELECT
                order_status,
                COUNT(*) AS total_orders,
                SUM(item_count) AS total_items,
                ROUND(SUM(gross_order_total), 2) AS gross_revenue_brl,
                ROUND(AVG(NULLIF(gross_order_total, 0)), 2) AS avg_order_value_brl,
                ROUND(SUM(payment_total), 2) AS total_payments_brl,
                ROUND(SUM(COALESCE(est_co2_kg, 0)), 2) AS total_co2_kg
            FROM v_order_totals
            WHERE order_purchase_timestamp BETWEEN %s AND %s
            GROUP BY order_status
            ORDER BY total_orders DESC
        """.strip(),
    },
    "q02_monthly_sales_trend": {
        "id": "q02_monthly_sales_trend",
        "title": "Monthly Sales & Order Trend",
        "description": "Tracks monthly order volume, gross revenue, and average order value from v_order_totals, optionally filtered by status.",
        "concept_tags": ["VIEW (v_order_totals)", "GROUP BY", "SUM", "AVG", "COUNT"],
        "params_spec": [
            {"name": "order_status", "label": "Order Status (blank = all)", "type": "str", "default": "delivered"},
            {"name": "limit", "label": "Max Months", "type": "int", "default": 24},
        ],
        "param_order": ["order_status", "order_status", "limit"],
        "sql": """
            SELECT
                CONCAT(YEAR(order_purchase_timestamp), '-', LPAD(MONTH(order_purchase_timestamp), 2, '0')) AS order_month,
                COUNT(*) AS order_count,
                ROUND(SUM(items_subtotal), 2) AS items_revenue_brl,
                ROUND(SUM(freight_total), 2) AS freight_total_brl,
                ROUND(SUM(gross_order_total), 2) AS gross_revenue_brl,
                ROUND(AVG(gross_order_total), 2) AS avg_order_value_brl
            FROM v_order_totals
            WHERE (%s = '' OR order_status = %s)
            GROUP BY CONCAT(YEAR(order_purchase_timestamp), '-', LPAD(MONTH(order_purchase_timestamp), 2, '0'))
            ORDER BY order_month ASC
            LIMIT %s
        """.strip(),
    },
    "q03_top_categories_having": {
        "id": "q03_top_categories_having",
        "title": "Top Categories by Revenue & Avg Review",
        "description": "Joins order_items, products, categories, and pre-aggregated order reviews; filters categories with at least min_items sold.",
        "concept_tags": ["INNER JOIN", "LEFT JOIN", "Derived Table", "GROUP BY", "HAVING"],
        "params_spec": [
            {"name": "min_items", "label": "Min Items Sold", "type": "int", "default": 50},
            {"name": "limit", "label": "Top N Categories", "type": "int", "default": 15},
        ],
        "param_order": ["min_items", "limit"],
        "sql": """
            SELECT
                COALESCE(cat.product_category_name_english, p.product_category_name, 'uncategorized') AS category_name,
                COUNT(*) AS items_sold,
                ROUND(SUM(oi.price + oi.freight_value), 2) AS gross_revenue_brl,
                ROUND(AVG(oi.price), 2) AS avg_item_price_brl,
                ROUND(AVG(rev_agg.order_avg_score), 2) AS avg_review_score
            FROM order_items oi
            INNER JOIN products p
                ON oi.product_id = p.product_id
            LEFT JOIN categories cat
                ON p.product_category_name = cat.product_category_name
            LEFT JOIN (
                SELECT order_id, AVG(review_score) AS order_avg_score
                FROM reviews
                GROUP BY order_id
            ) rev_agg
                ON oi.order_id = rev_agg.order_id
            GROUP BY COALESCE(cat.product_category_name_english, p.product_category_name, 'uncategorized')
            HAVING COUNT(*) >= %s
            ORDER BY gross_revenue_brl DESC
            LIMIT %s
        """.strip(),
    },
    "q04_state_demand_delivery": {
        "id": "q04_state_demand_delivery",
        "title": "Customer Demand & Delivery Time by State",
        "description": "Aggregates order volume, revenue, and actual vs. estimated delivery days per customer_state using HAVING.",
        "concept_tags": ["VIEW (v_order_totals)", "INNER JOIN", "GROUP BY", "HAVING", "AVG"],
        "params_spec": [
            {"name": "order_status", "label": "Order Status", "type": "str", "default": "delivered"},
            {"name": "min_orders", "label": "Min Orders per State", "type": "int", "default": 50},
            {"name": "limit", "label": "Top N States", "type": "int", "default": 20},
        ],
        "param_order": ["order_status", "min_orders", "limit"],
        "sql": """
            SELECT
                c.customer_state,
                COUNT(*) AS total_orders,
                ROUND(SUM(v.gross_order_total), 2) AS gross_revenue_brl,
                ROUND(AVG(DATEDIFF(v.order_delivered_customer_date, v.order_purchase_timestamp)), 1) AS avg_delivery_days,
                ROUND(AVG(DATEDIFF(v.order_delivered_customer_date, v.order_estimated_delivery_date)), 1) AS avg_days_vs_estimate
            FROM v_order_totals v
            INNER JOIN customers c
                ON v.customer_id = c.customer_id
            WHERE v.order_status = %s
              AND v.order_delivered_customer_date IS NOT NULL
            GROUP BY c.customer_state
            HAVING COUNT(*) >= %s
            ORDER BY total_orders DESC
            LIMIT %s
        """.strip(),
    },
    "q05_payment_method_breakdown": {
        "id": "q05_payment_method_breakdown",
        "title": "Payment Method & Installments Breakdown",
        "description": "Analyzes payment transactions, total value, and average installments strictly at the payments grain.",
        "concept_tags": ["INNER JOIN", "GROUP BY", "COUNT", "SUM", "AVG"],
        "params_spec": [
            {"name": "order_status", "label": "Order Status (blank = all)", "type": "str", "default": ""},
        ],
        "param_order": ["order_status", "order_status"],
        "sql": """
            SELECT
                pay.payment_type,
                COUNT(*) AS payment_rows,
                COUNT(DISTINCT pay.order_id) AS distinct_orders,
                ROUND(SUM(pay.payment_value), 2) AS total_payment_brl,
                ROUND(AVG(pay.payment_value), 2) AS avg_payment_brl,
                ROUND(AVG(pay.payment_installments), 2) AS avg_installments
            FROM payments pay
            INNER JOIN orders o
                ON pay.order_id = o.order_id
            WHERE (%s = '' OR o.order_status = %s)
            GROUP BY pay.payment_type
            ORDER BY total_payment_brl DESC
        """.strip(),
    },
    "q06_above_avg_orders": {
        "id": "q06_above_avg_orders",
        "title": "Orders Above Platform Average Value",
        "description": "Uses a non-correlated subquery on v_order_totals to find orders whose gross total exceeds the platform average.",
        "concept_tags": ["Non-Correlated Subquery", "VIEW (v_order_totals)", "INNER JOIN"],
        "params_spec": [
            {"name": "customer_state", "label": "Customer State (blank = all)", "type": "str", "default": ""},
            {"name": "limit", "label": "Max Rows", "type": "int", "default": 20},
        ],
        "param_order": ["customer_state", "customer_state", "limit"],
        "sql": """
            SELECT
                v.order_id,
                c.customer_city,
                c.customer_state,
                v.order_status,
                v.item_count,
                v.gross_order_total,
                v.packaging_type,
                v.shipping_mode
            FROM v_order_totals v
            INNER JOIN customers c
                ON v.customer_id = c.customer_id
            WHERE v.gross_order_total > (
                SELECT AVG(gross_order_total)
                FROM v_order_totals
                WHERE gross_order_total > 0
            )
              AND (%s = '' OR c.customer_state = %s)
            ORDER BY v.gross_order_total DESC
            LIMIT %s
        """.strip(),
    },
    "q07_above_avg_sellers": {
        "id": "q07_above_avg_sellers",
        "title": "Sellers Earning Above Average Seller Revenue",
        "description": "Combines a derived table of per-seller revenue with a non-correlated subquery in HAVING to identify top-performing sellers.",
        "concept_tags": ["Derived Table", "Non-Correlated Subquery", "INNER JOIN", "GROUP BY", "HAVING"],
        "params_spec": [
            {"name": "seller_state", "label": "Seller State (blank = all)", "type": "str", "default": ""},
            {"name": "min_items", "label": "Min Items Sold", "type": "int", "default": 10},
            {"name": "limit", "label": "Max Rows", "type": "int", "default": 20},
        ],
        "param_order": ["seller_state", "seller_state", "min_items", "limit"],
        "sql": """
            SELECT
                s.seller_id,
                s.seller_city,
                s.seller_state,
                COUNT(*) AS items_sold,
                COUNT(DISTINCT oi.order_id) AS orders_fulfilled,
                ROUND(SUM(oi.price + oi.freight_value), 2) AS total_revenue_brl
            FROM order_items oi
            INNER JOIN sellers s
                ON oi.seller_id = s.seller_id
            WHERE (%s = '' OR s.seller_state = %s)
            GROUP BY s.seller_id, s.seller_city, s.seller_state
            HAVING COUNT(*) >= %s
               AND SUM(oi.price + oi.freight_value) > (
                   SELECT AVG(seller_rev)
                   FROM (
                       SELECT SUM(price + freight_value) AS seller_rev
                       FROM order_items
                       GROUP BY seller_id
                   ) seller_totals
               )
            ORDER BY total_revenue_brl DESC
            LIMIT %s
        """.strip(),
    },
    "q08_heavy_products_correlated": {
        "id": "q08_heavy_products_correlated",
        "title": "Products Heavier Than Their Category Average",
        "description": "Uses a correlated subquery comparing each product's weight against the average weight of products in the same category.",
        "concept_tags": ["Correlated Subquery", "INNER JOIN", "LEFT JOIN"],
        "params_spec": [
            {"name": "category_english", "label": "English Category (blank = all)", "type": "str", "default": ""},
            {"name": "limit", "label": "Max Rows", "type": "int", "default": 20},
        ],
        "param_order": ["category_english", "category_english", "limit"],
        "sql": """
            SELECT
                p.product_id,
                COALESCE(cat.product_category_name_english, p.product_category_name) AS category_name,
                p.product_weight_g,
                (
                    SELECT ROUND(AVG(p2.product_weight_g), 1)
                    FROM products p2
                    WHERE p2.product_category_name = p.product_category_name
                      AND p2.product_weight_g IS NOT NULL
                ) AS category_avg_weight_g
            FROM products p
            LEFT JOIN categories cat
                ON p.product_category_name = cat.product_category_name
            WHERE p.product_category_name IS NOT NULL
              AND p.product_weight_g IS NOT NULL
              AND p.product_weight_g > (
                  SELECT AVG(p2.product_weight_g)
                  FROM products p2
                  WHERE p2.product_category_name = p.product_category_name
                    AND p2.product_weight_g IS NOT NULL
              )
              AND (%s = '' OR cat.product_category_name_english = %s)
            ORDER BY p.product_weight_g DESC
            LIMIT %s
        """.strip(),
    },
    "q09_high_price_items_by_seller_correlated": {
        "id": "q09_high_price_items_by_seller_correlated",
        "title": "Items Priced Above Seller's Own Average",
        "description": "Uses a correlated subquery (indexed by seller_id) to find order items priced higher than that seller's average item price.",
        "concept_tags": ["Correlated Subquery", "INNER JOIN", "LEFT JOIN"],
        "params_spec": [
            {"name": "seller_state", "label": "Seller State (blank = all)", "type": "str", "default": "SP"},
            {"name": "limit", "label": "Max Rows", "type": "int", "default": 20},
        ],
        "param_order": ["seller_state", "seller_state", "limit"],
        "sql": """
            SELECT
                oi.order_id,
                oi.order_item_id,
                s.seller_id,
                s.seller_state,
                COALESCE(cat.product_category_name_english, p.product_category_name, 'uncategorized') AS category_name,
                oi.price,
                (
                    SELECT ROUND(AVG(oi2.price), 2)
                    FROM order_items oi2
                    WHERE oi2.seller_id = oi.seller_id
                ) AS seller_avg_price
            FROM order_items oi
            INNER JOIN sellers s
                ON oi.seller_id = s.seller_id
            INNER JOIN products p
                ON oi.product_id = p.product_id
            LEFT JOIN categories cat
                ON p.product_category_name = cat.product_category_name
            WHERE (%s = '' OR s.seller_state = %s)
              AND oi.price > (
                  SELECT AVG(oi2.price)
                  FROM order_items oi2
                  WHERE oi2.seller_id = oi.seller_id
              )
            ORDER BY oi.price DESC
            LIMIT %s
        """.strip(),
    },
    "q10_orders_with_high_reviews_exists": {
        "id": "q10_orders_with_high_reviews_exists",
        "title": "Orders With Verified Positive Reviews (EXISTS)",
        "description": "Finds orders that have at least one review meeting the minimum review_score threshold using EXISTS.",
        "concept_tags": ["EXISTS", "VIEW (v_order_totals)", "INNER JOIN"],
        "params_spec": [
            {"name": "min_score", "label": "Min Review Score (1-5)", "type": "int", "default": 5},
            {"name": "customer_state", "label": "Customer State (blank = all)", "type": "str", "default": ""},
            {"name": "limit", "label": "Max Rows", "type": "int", "default": 20},
        ],
        "param_order": ["customer_state", "customer_state", "min_score", "limit"],
        "sql": """
            SELECT
                v.order_id,
                c.customer_city,
                c.customer_state,
                v.order_status,
                v.gross_order_total,
                v.packaging_type
            FROM v_order_totals v
            INNER JOIN customers c
                ON v.customer_id = c.customer_id
            WHERE (%s = '' OR c.customer_state = %s)
              AND EXISTS (
                  SELECT 1
                  FROM reviews r
                  WHERE r.order_id = v.order_id
                    AND r.review_score >= %s
              )
            ORDER BY v.gross_order_total DESC
            LIMIT %s
        """.strip(),
    },
    "q11_orders_without_reviews_not_exists": {
        "id": "q11_orders_without_reviews_not_exists",
        "title": "Orders Without Any Customer Review (NOT EXISTS)",
        "description": "Identifies orders that have no matching row in reviews using NOT EXISTS.",
        "concept_tags": ["NOT EXISTS", "VIEW (v_order_totals)", "INNER JOIN"],
        "params_spec": [
            {"name": "order_status", "label": "Order Status (blank = all)", "type": "str", "default": "delivered"},
            {"name": "limit", "label": "Max Rows", "type": "int", "default": 20},
        ],
        "param_order": ["order_status", "order_status", "limit"],
        "sql": """
            SELECT
                v.order_id,
                c.customer_city,
                c.customer_state,
                v.order_status,
                v.order_purchase_timestamp,
                v.gross_order_total
            FROM v_order_totals v
            INNER JOIN customers c
                ON v.customer_id = c.customer_id
            WHERE (%s = '' OR v.order_status = %s)
              AND NOT EXISTS (
                  SELECT 1
                  FROM reviews r
                  WHERE r.order_id = v.order_id
              )
            ORDER BY v.order_purchase_timestamp DESC
            LIMIT %s
        """.strip(),
    },
    "q12_orders_without_items_not_exists": {
        "id": "q12_orders_without_items_not_exists",
        "title": "Orders With Zero Line Items (NOT EXISTS)",
        "description": "Finds orders (typically unavailable or canceled) that have no records in order_items using NOT EXISTS.",
        "concept_tags": ["NOT EXISTS", "INNER JOIN"],
        "params_spec": [
            {"name": "order_status", "label": "Order Status (blank = all)", "type": "str", "default": ""},
            {"name": "limit", "label": "Max Rows", "type": "int", "default": 20},
        ],
        "param_order": ["order_status", "order_status", "limit"],
        "sql": """
            SELECT
                o.order_id,
                o.order_status,
                o.order_purchase_timestamp,
                c.customer_city,
                c.customer_state
            FROM orders o
            INNER JOIN customers c
                ON o.customer_id = c.customer_id
            WHERE (%s = '' OR o.order_status = %s)
              AND NOT EXISTS (
                  SELECT 1
                  FROM order_items oi
                  WHERE oi.order_id = o.order_id
              )
            ORDER BY o.order_purchase_timestamp DESC
            LIMIT %s
        """.strip(),
    },
    "q13_rank_categories_window_free": {
        "id": "q13_rank_categories_window_free",
        "title": "Window-Free Category Revenue Ranking",
        "description": "Ranks product categories by total gross revenue without SQL window functions by counting higher-earning categories in a correlated subquery.",
        "concept_tags": ["Window-Free Ranking", "Derived Table", "Correlated Subquery", "LEFT JOIN"],
        "params_spec": [
            {"name": "min_revenue", "label": "Min Category Revenue (BRL)", "type": "float", "default": 1000.0},
            {"name": "limit", "label": "Top N Categories", "type": "int", "default": 15},
        ],
        "param_order": ["min_revenue", "limit"],
        "sql": """
            SELECT
                1 + (
                    SELECT COUNT(*)
                    FROM (
                        SELECT
                            COALESCE(cat2.product_category_name_english, p2.product_category_name, 'uncategorized') AS category_name,
                            ROUND(SUM(oi2.price + oi2.freight_value), 2) AS total_revenue
                        FROM order_items oi2
                        INNER JOIN products p2
                            ON oi2.product_id = p2.product_id
                        LEFT JOIN categories cat2
                            ON p2.product_category_name = cat2.product_category_name
                        GROUP BY COALESCE(cat2.product_category_name_english, p2.product_category_name, 'uncategorized')
                    ) c2
                    WHERE c2.total_revenue > c1.total_revenue
                ) AS revenue_rank,
                c1.category_name,
                c1.items_sold,
                c1.total_revenue
            FROM (
                SELECT
                    COALESCE(cat.product_category_name_english, p.product_category_name, 'uncategorized') AS category_name,
                    COUNT(*) AS items_sold,
                    ROUND(SUM(oi.price + oi.freight_value), 2) AS total_revenue
                FROM order_items oi
                INNER JOIN products p
                    ON oi.product_id = p.product_id
                LEFT JOIN categories cat
                    ON p.product_category_name = cat.product_category_name
                GROUP BY COALESCE(cat.product_category_name_english, p.product_category_name, 'uncategorized')
            ) c1
            WHERE c1.total_revenue >= %s
            ORDER BY revenue_rank ASC, c1.category_name ASC
            LIMIT %s
        """.strip(),
    },
    "q14_rank_sellers_window_free": {
        "id": "q14_rank_sellers_window_free",
        "title": "Window-Free Top Sellers Ranking",
        "description": "Ranks sellers by revenue within an optional seller_state without using RANK() or ROW_NUMBER().",
        "concept_tags": ["Window-Free Ranking", "Derived Table", "Correlated Subquery", "INNER JOIN"],
        "params_spec": [
            {"name": "seller_state", "label": "Seller State (blank = all)", "type": "str", "default": "SP"},
            {"name": "limit", "label": "Top N Sellers", "type": "int", "default": 15},
        ],
        "param_order": ["seller_state", "seller_state", "seller_state", "seller_state", "limit"],
        "sql": """
            SELECT
                1 + (
                    SELECT COUNT(*)
                    FROM (
                        SELECT
                            oi2.seller_id,
                            ROUND(SUM(oi2.price + oi2.freight_value), 2) AS total_revenue
                        FROM order_items oi2
                        INNER JOIN sellers s2
                            ON oi2.seller_id = s2.seller_id
                        WHERE (%s = '' OR s2.seller_state = %s)
                        GROUP BY oi2.seller_id
                    ) r2
                    WHERE r2.total_revenue > top_r1.total_revenue
                ) AS seller_rank,
                top_r1.seller_id,
                top_r1.seller_city,
                top_r1.seller_state,
                top_r1.items_sold,
                top_r1.total_revenue
            FROM (
                SELECT
                    s.seller_id,
                    s.seller_city,
                    s.seller_state,
                    COUNT(*) AS items_sold,
                    ROUND(SUM(oi.price + oi.freight_value), 2) AS total_revenue
                FROM order_items oi
                INNER JOIN sellers s
                    ON oi.seller_id = s.seller_id
                WHERE (%s = '' OR s.seller_state = %s)
                GROUP BY s.seller_id, s.seller_city, s.seller_state
                ORDER BY total_revenue DESC
                LIMIT %s
            ) top_r1
            ORDER BY seller_rank ASC, top_r1.seller_id ASC
        """.strip(),
    },
    "q15_sustainability_mode_packaging": {
        "id": "q15_sustainability_mode_packaging",
        "title": "CO2 Footprint & Satisfaction by Shipping Mode and Packaging",
        "description": "Societal/sustainability query comparing order counts, CO2 emissions, freight, order value, and review scores across shipping modes and packaging types.",
        "concept_tags": ["Sustainability", "VIEW (v_order_totals)", "Derived Table", "LEFT JOIN", "GROUP BY"],
        "params_spec": [
            {"name": "shipping_mode", "label": "Shipping Mode (blank = all)", "type": "str", "default": ""},
            {"name": "packaging_type", "label": "Packaging Type (blank = all)", "type": "str", "default": ""},
        ],
        "param_order": ["shipping_mode", "shipping_mode", "packaging_type", "packaging_type"],
        "sql": """
            SELECT
                v.shipping_mode,
                v.packaging_type,
                COUNT(*) AS order_count,
                ROUND(SUM(v.est_co2_kg), 2) AS total_co2_kg,
                ROUND(AVG(v.est_co2_kg), 3) AS avg_co2_kg,
                ROUND(AVG(v.freight_total), 2) AS avg_freight_brl,
                ROUND(AVG(v.gross_order_total), 2) AS avg_order_total_brl,
                ROUND(AVG(rev_agg.order_avg_score), 2) AS avg_review_score
            FROM v_order_totals v
            LEFT JOIN (
                SELECT order_id, AVG(review_score) AS order_avg_score
                FROM reviews
                GROUP BY order_id
            ) rev_agg
                ON v.order_id = rev_agg.order_id
            WHERE v.shipping_mode IS NOT NULL
              AND (%s = '' OR v.shipping_mode = %s)
              AND (%s = '' OR v.packaging_type = %s)
            GROUP BY v.shipping_mode, v.packaging_type
            ORDER BY avg_co2_kg ASC, order_count DESC
        """.strip(),
    },
    "q16_category_carbon_footprint": {
        "id": "q16_category_carbon_footprint",
        "title": "Category Carbon Intensity & Eco-Packaging Share",
        "description": "Computes distinct order-level CO2 impact and eco-packaging adoption (recycled or minimal) per category without multi-item duplication.",
        "concept_tags": ["Sustainability", "Derived Table", "INNER JOIN", "LEFT JOIN", "GROUP BY", "HAVING"],
        "params_spec": [
            {"name": "min_orders", "label": "Min Orders per Category", "type": "int", "default": 50},
            {"name": "limit", "label": "Top N Categories", "type": "int", "default": 15},
        ],
        "param_order": ["min_orders", "limit"],
        "sql": """
            SELECT
                oc.category_name,
                COUNT(*) AS orders_with_category,
                ROUND(SUM(ss.est_co2_kg), 2) AS total_co2_kg,
                ROUND(AVG(ss.est_co2_kg), 3) AS avg_co2_per_order_kg,
                ROUND(100.0 * AVG(CASE WHEN ss.packaging_type IN ('recycled', 'minimal') THEN 1 ELSE 0 END), 1) AS eco_packaging_pct
            FROM (
                SELECT DISTINCT
                    oi.order_id,
                    COALESCE(cat.product_category_name_english, p.product_category_name, 'uncategorized') AS category_name
                FROM order_items oi
                INNER JOIN products p
                    ON oi.product_id = p.product_id
                LEFT JOIN categories cat
                    ON p.product_category_name = cat.product_category_name
            ) oc
            INNER JOIN shipping_sustainability ss
                ON oc.order_id = ss.order_id
            GROUP BY oc.category_name
            HAVING COUNT(*) >= %s
            ORDER BY total_co2_kg DESC
            LIMIT %s
        """.strip(),
    },
}


def list_queries_metadata():
    """Return query metadata list for GET /api/queries."""
    result = []
    for q in QUERIES.values():
        result.append({
            "id": q["id"],
            "title": q["title"],
            "description": q["description"],
            "concept_tags": q["concept_tags"],
            "params_spec": q["params_spec"],
        })
    return result


def build_query_params(query_def, payload):
    """
    Convert JSON request filters into an ordered tuple matching %s placeholders
    in query_def['sql'], validating types safely.
    """
    payload = payload if isinstance(payload, dict) else {}
    specs_by_name = {spec["name"]: spec for spec in query_def["params_spec"]}
    resolved_values = {}

    for name, spec in specs_by_name.items():
        raw_val = payload.get(name)
        if raw_val is None or (isinstance(raw_val, str) and raw_val.strip() == "" and spec["type"] != "str"):
            val = spec["default"]
        elif spec["type"] == "str":
            val = spec["default"] if raw_val is None else str(raw_val).strip()
        elif spec["type"] == "int":
            val = int(raw_val)
            if name == "limit":
                val = max(1, min(val, 200))
        elif spec["type"] == "float":
            val = float(raw_val)
        else:
            val = raw_val
        resolved_values[name] = val

    return [resolved_values[param_name] for param_name in query_def["param_order"]]
