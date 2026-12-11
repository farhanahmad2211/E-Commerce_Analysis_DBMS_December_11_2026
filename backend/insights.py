"""
Stage 7: Sustainability & Societal Insights SQL engine.

All 8 analyses query live normalized MySQL tables and v_order_totals using
parameterized %s filters from Stage 5's _build_order_where().
"""

from dashboard import _build_order_where
from db import execute_select


def get_all_insights(filters):
    """Run all 8 insight queries, generate dynamic takeaways, and build 3 overall findings."""
    where_sql, params = _build_order_where(filters)

    # 1. Estimated CO2 by shipping mode & % express (simulated sustainability)
    sql_1 = f"""
        SELECT
            COALESCE(v.shipping_mode, 'unknown') AS shipping_mode,
            COUNT(*) AS order_count,
            ROUND(SUM(v.est_co2_kg), 2) AS total_co2_kg,
            ROUND(AVG(v.est_co2_kg), 3) AS avg_co2_kg
        FROM v_order_totals v
        INNER JOIN customers c ON v.customer_id = c.customer_id
        {where_sql}
        GROUP BY COALESCE(v.shipping_mode, 'unknown')
        ORDER BY total_co2_kg DESC
    """.strip()
    res_1 = execute_select(sql_1, params)
    total_orders_1 = sum(r[1] for r in res_1["rows"]) or 1
    express_cnt = sum(r[1] for r in res_1["rows"] if r[0] == "express")
    express_pct = round(100.0 * express_cnt / total_orders_1, 1)
    top_mode = res_1["rows"][0] if res_1["rows"] else ["N/A", 0, 0, 0]
    insight_1 = {
        "id": "i01_co2_by_shipping_mode",
        "question": "1. How much estimated CO2 does each shipping mode generate, and what share is express?",
        "chart_type": "bar",
        "labels": [r[0] for r in res_1["rows"]],
        "values": [r[2] for r in res_1["rows"]],
        "dataset_label": "Total Est. CO2 (kg, Simulated)",
        "sql_executed": sql_1,
        "params": params,
        "runtime_ms": res_1["runtime_ms"],
        "takeaway": (
            f"Express shipments account for {express_pct}% of qualifying orders ({express_cnt:,} of {total_orders_1:,}). "
            f"'{top_mode[0]}' has the highest total simulated footprint at {top_mode[2]:,.2f} kg CO2 (avg {top_mode[3]} kg/order)."
        ),
        "why_it_matters": (
            "Faster shipping modes trade lower transit time for higher per-parcel emissions; encouraging standard or local "
            "fulfillment where urgency is low can reduce simulated last-mile carbon intensity."
        ),
    }

    # 2. Packaging type vs low-review rate (score <= 2) by category
    sql_2 = f"""
        SELECT
            CONCAT(oc.category_name, ' (', ss.packaging_type, ')') AS cat_pkg,
            COUNT(*) AS order_count,
            ROUND(100.0 * AVG(CASE WHEN rev_agg.order_avg_score <= 2 THEN 1 ELSE 0 END), 1) AS low_review_pct
        FROM (
            SELECT DISTINCT
                oi.order_id,
                COALESCE(cat.product_category_name_english, p.product_category_name, 'uncategorized') AS category_name
            FROM order_items oi
            INNER JOIN products p ON oi.product_id = p.product_id
            LEFT JOIN categories cat ON p.product_category_name = cat.product_category_name
        ) oc
        INNER JOIN v_order_totals v ON oc.order_id = v.order_id
        INNER JOIN customers c ON v.customer_id = c.customer_id
        INNER JOIN shipping_sustainability ss ON v.order_id = ss.order_id
        INNER JOIN (
            SELECT order_id, AVG(review_score) AS order_avg_score
            FROM reviews
            GROUP BY order_id
        ) rev_agg ON v.order_id = rev_agg.order_id
        {where_sql}
        GROUP BY oc.category_name, ss.packaging_type
        HAVING COUNT(*) >= 20
        ORDER BY low_review_pct DESC
        LIMIT 10
    """.strip()
    res_2 = execute_select(sql_2, params)
    top_2 = res_2["rows"][0] if res_2["rows"] else ["N/A", 0, 0]
    insight_2 = {
        "id": "i02_packaging_low_reviews",
        "question": "2. Which category + packaging combinations have the highest low-review rate (score <= 2)?",
        "chart_type": "bar",
        "index_axis": "y",
        "labels": [r[0] for r in res_2["rows"]],
        "values": [r[2] for r in res_2["rows"]],
        "dataset_label": "Low-Review Rate (%)",
        "sql_executed": sql_2,
        "params": params,
        "runtime_ms": res_2["runtime_ms"],
        "takeaway": (
            f"Among combinations with >= 20 reviewed orders, '{top_2[0]}' shows a {top_2[2]}% low-review rate ({top_2[1]} orders). "
            "Low scores reflect overall dissatisfaction and do not directly represent product returns."
        ),
        "why_it_matters": (
            "Monitoring whether eco-friendly packaging (recycled/minimal) correlates with damage or dissatisfaction helps "
            "teams adopt sustainable materials without harming customer experience."
        ),
    }

    # 3. Same-state vs interstate seller-to-customer deliveries
    sql_3 = f"""
        SELECT
            route.route_type,
            COUNT(*) AS order_count,
            ROUND(AVG(v.freight_total), 2) AS avg_freight_brl,
            ROUND(AVG(v.est_co2_kg), 3) AS avg_co2_kg
        FROM (
            SELECT
                oi.order_id,
                CASE
                    WHEN MAX(CASE WHEN s.seller_state = c2.customer_state THEN 1 ELSE 0 END) = 1
                    THEN 'Same-State'
                    ELSE 'Interstate'
                END AS route_type
            FROM order_items oi
            INNER JOIN sellers s ON oi.seller_id = s.seller_id
            INNER JOIN orders o2 ON oi.order_id = o2.order_id
            INNER JOIN customers c2 ON o2.customer_id = c2.customer_id
            GROUP BY oi.order_id
        ) route
        INNER JOIN v_order_totals v ON route.order_id = v.order_id
        INNER JOIN customers c ON v.customer_id = c.customer_id
        {where_sql}
        GROUP BY route.route_type
        ORDER BY order_count DESC
    """.strip()
    res_3 = execute_select(sql_3, params)
    by_route = {r[0]: r for r in res_3["rows"]}
    same_r = by_route.get("Same-State", ["Same-State", 0, 0, 0])
    inter_r = by_route.get("Interstate", ["Interstate", 0, 0, 0])
    insight_3 = {
        "id": "i03_same_state_vs_interstate",
        "question": "3. How do same-state vs. interstate deliveries compare on freight cost and estimated CO2?",
        "chart_type": "bar",
        "labels": [r[0] for r in res_3["rows"]],
        "values": [r[2] for r in res_3["rows"]],
        "dataset_label": "Avg Freight (BRL)",
        "sql_executed": sql_3,
        "params": params,
        "runtime_ms": res_3["runtime_ms"],
        "takeaway": (
            f"Same-state orders ({same_r[1]:,}) average R$ {same_r[2]} freight and {same_r[3]} kg CO2, vs. "
            f"interstate ({inter_r[1]:,}) at R$ {inter_r[2]} freight and {inter_r[3]} kg CO2 (state used as proximity proxy)."
        ),
        "why_it_matters": (
            "Matching buyers with geographically closer sellers reduces freight fees and transit emissions, supporting "
            "regional seller ecosystems."
        ),
    }

    # 4. Revenue share of top 10 sellers vs remaining sellers
    sql_4 = f"""
        SELECT
            seller_tier,
            COUNT(*) AS seller_count,
            ROUND(SUM(seller_rev), 2) AS total_revenue_brl
        FROM (
            SELECT
                s.seller_id,
                SUM(oi.price + oi.freight_value) AS seller_rev,
                CASE
                    WHEN s.seller_id IN (
                        SELECT top_s.seller_id FROM (
                            SELECT oi2.seller_id
                            FROM order_items oi2
                            INNER JOIN v_order_totals v ON oi2.order_id = v.order_id
                            INNER JOIN customers c ON v.customer_id = c.customer_id
                            {where_sql}
                            GROUP BY oi2.seller_id
                            ORDER BY SUM(oi2.price + oi2.freight_value) DESC
                            LIMIT 10
                        ) top_s
                    ) THEN 'Top 10 Sellers'
                    ELSE 'Remaining Sellers'
                END AS seller_tier
            FROM order_items oi
            INNER JOIN sellers s ON oi.seller_id = s.seller_id
            INNER JOIN v_order_totals v ON oi.order_id = v.order_id
            INNER JOIN customers c ON v.customer_id = c.customer_id
            {where_sql}
            GROUP BY s.seller_id
        ) tiered
        GROUP BY seller_tier
        ORDER BY total_revenue_brl DESC
    """.strip()
    params_4 = list(params) + list(params)
    res_4 = execute_select(sql_4, params_4)
    total_rev_4 = sum(r[2] for r in res_4["rows"]) or 1
    top10_row = next((r for r in res_4["rows"] if r[0] == "Top 10 Sellers"), ["Top 10 Sellers", 0, 0])
    top10_pct = round(100.0 * top10_row[2] / total_rev_4, 1)
    insight_4 = {
        "id": "i04_top10_seller_concentration",
        "question": "4. What share of marketplace revenue is concentrated in the top 10 sellers?",
        "chart_type": "doughnut",
        "labels": [r[0] for r in res_4["rows"]],
        "values": [r[2] for r in res_4["rows"]],
        "dataset_label": "Revenue (BRL)",
        "sql_executed": sql_4,
        "params": params_4,
        "runtime_ms": res_4["runtime_ms"],
        "takeaway": (
            f"The top 10 sellers capture {top10_pct}% of qualifying revenue (R$ {top10_row[2]:,.2f} of R$ {total_rev_4:,.2f}). "
            "The remaining revenue is distributed across all other active sellers."
        ),
        "why_it_matters": (
            "High market concentration can limit visibility and growth for small local merchants; fair discovery tools "
            "help sustain diverse small-business participation."
        ),
    }

    # 5. Late-delivery rate by customer state (excluding NULL delivery dates)
    sql_5 = f"""
        SELECT
            c.customer_state,
            COUNT(*) AS delivered_orders,
            ROUND(100.0 * AVG(CASE WHEN v.order_delivered_customer_date > v.order_estimated_delivery_date THEN 1 ELSE 0 END), 1) AS late_pct
        FROM v_order_totals v
        INNER JOIN customers c ON v.customer_id = c.customer_id
        {where_sql}
          AND v.order_delivered_customer_date IS NOT NULL
          AND v.order_estimated_delivery_date IS NOT NULL
        GROUP BY c.customer_state
        HAVING COUNT(*) >= 20
        ORDER BY late_pct DESC
        LIMIT 12
    """.strip()
    res_5 = execute_select(sql_5, params)
    top_5 = res_5["rows"][0] if res_5["rows"] else ["N/A", 0, 0]
    insight_5 = {
        "id": "i05_late_delivery_by_state",
        "question": "5. Which customer states experience the highest late-delivery rates?",
        "chart_type": "bar",
        "labels": [r[0] for r in res_5["rows"]],
        "values": [r[2] for r in res_5["rows"]],
        "dataset_label": "Late Delivery Rate (%)",
        "sql_executed": sql_5,
        "params": params,
        "runtime_ms": res_5["runtime_ms"],
        "takeaway": (
            f"State '{top_5[0]}' has the highest late-delivery rate at {top_5[2]}% across {top_5[1]:,} delivered orders. "
            "Orders missing actual or estimated delivery timestamps are excluded."
        ),
        "why_it_matters": (
            "Regional logistics disparities disproportionately affect remote states; accurate delivery estimates and "
            "regional fulfillment hubs improve equitable service quality."
        ),
    }

    # 6. Installment-heavy purchases (>= 6 installments) by category
    sql_6 = f"""
        SELECT
            oc.category_name,
            COUNT(*) AS order_count,
            ROUND(100.0 * AVG(CASE WHEN pay_max.max_installments >= 6 THEN 1 ELSE 0 END), 1) AS heavy_installment_pct
        FROM (
            SELECT DISTINCT
                oi.order_id,
                COALESCE(cat.product_category_name_english, p.product_category_name, 'uncategorized') AS category_name
            FROM order_items oi
            INNER JOIN products p ON oi.product_id = p.product_id
            LEFT JOIN categories cat ON p.product_category_name = cat.product_category_name
        ) oc
        INNER JOIN v_order_totals v ON oc.order_id = v.order_id
        INNER JOIN customers c ON v.customer_id = c.customer_id
        INNER JOIN (
            SELECT order_id, MAX(payment_installments) AS max_installments
            FROM payments
            GROUP BY order_id
        ) pay_max ON v.order_id = pay_max.order_id
        {where_sql}
        GROUP BY oc.category_name
        HAVING COUNT(*) >= 20
        ORDER BY heavy_installment_pct DESC
        LIMIT 10
    """.strip()
    res_6 = execute_select(sql_6, params)
    top_6 = res_6["rows"][0] if res_6["rows"] else ["N/A", 0, 0]
    insight_6 = {
        "id": "i06_installment_heavy_categories",
        "question": "6. Which product categories rely most on installment-heavy payments (>= 6 installments)?",
        "chart_type": "bar",
        "index_axis": "y",
        "labels": [r[0] for r in res_6["rows"]],
        "values": [r[2] for r in res_6["rows"]],
        "dataset_label": "Orders >= 6 Installments (%)",
        "sql_executed": sql_6,
        "params": params,
        "runtime_ms": res_6["runtime_ms"],
        "takeaway": (
            f"'{top_6[0]}' leads with {top_6[2]}% of its {top_6[1]:,} orders using 6+ installments. "
            "High installment usage reflects payment-plan reliance, not verified household indebtedness."
        ),
        "why_it_matters": (
            "Long installment plans expand access to higher-ticket goods but can expose consumers to cumulative credit "
            "obligations if transparent affordability cues are absent."
        ),
    }

    # 7. High item-count orders (>= 3 items) using GROUP BY and HAVING
    sql_7 = f"""
        SELECT
            CONCAT(v.item_count, ' items') AS item_bucket,
            COUNT(*) AS order_count,
            ROUND(AVG(v.gross_order_total), 2) AS avg_order_total_brl
        FROM v_order_totals v
        INNER JOIN customers c ON v.customer_id = c.customer_id
        {where_sql}
        GROUP BY v.item_count
        HAVING MIN(v.item_count) >= 3
        ORDER BY v.item_count ASC
    """.strip()
    res_7 = execute_select(sql_7, params)
    high_item_orders = sum(r[1] for r in res_7["rows"])
    insight_7 = {
        "id": "i07_high_item_orders",
        "question": "7. How common are multi-item orders (3+ items), and what is their average order value?",
        "chart_type": "bar",
        "labels": [r[0] for r in res_7["rows"]],
        "values": [r[1] for r in res_7["rows"]],
        "dataset_label": "Order Count",
        "sql_executed": sql_7,
        "params": params,
        "runtime_ms": res_7["runtime_ms"],
        "takeaway": (
            f"There are {high_item_orders:,} qualifying orders with 3 or more items. "
            "Multi-item baskets consolidate shipping per order and do not by themselves indicate consumer waste."
        ),
        "why_it_matters": (
            "Encouraging consolidated multi-item checkout instead of separate single-item shipments can lower per-item "
            "packaging and delivery overhead."
        ),
    }

    # 8. Customers repeatedly giving low reviews (<= 2) for orders with the same seller
    sql_8 = f"""
        SELECT
            CONCAT(LEFT(c.customer_unique_id, 8), '... / ', LEFT(os.seller_id, 8), '...') AS buyer_seller_pair,
            COUNT(DISTINCT o.order_id) AS low_review_orders
        FROM orders o
        INNER JOIN customers c ON o.customer_id = c.customer_id
        INNER JOIN (
            SELECT DISTINCT order_id, seller_id
            FROM order_items
        ) os ON o.order_id = os.order_id
        INNER JOIN (
            SELECT order_id, AVG(review_score) AS order_score
            FROM reviews
            GROUP BY order_id
        ) r ON o.order_id = r.order_id
        INNER JOIN v_order_totals v ON o.order_id = v.order_id
        {where_sql}
          AND r.order_score <= 2
        GROUP BY c.customer_unique_id, os.seller_id
        HAVING COUNT(DISTINCT o.order_id) >= 2
        ORDER BY low_review_orders DESC
        LIMIT 10
    """.strip()
    res_8 = execute_select(sql_8, params)
    repeat_pairs = len(res_8["rows"])
    insight_8 = {
        "id": "i08_repeat_low_reviews_same_seller",
        "question": "8. Do any buyers repeatedly leave low reviews (<= 2) on orders involving the same seller?",
        "chart_type": "bar",
        "labels": [r[0] for r in res_8["rows"]] or ["No repeat pairs"],
        "values": [r[1] for r in res_8["rows"]] or [0],
        "dataset_label": "Low-Review Orders",
        "sql_executed": sql_8,
        "params": params,
        "runtime_ms": res_8["runtime_ms"],
        "takeaway": (
            f"Found {repeat_pairs} buyer-seller pair(s) with >= 2 low-review orders under the active filters. "
            "Because reviews are recorded at the order level, multi-seller order reviews cannot always be attributed to one seller."
        ),
        "why_it_matters": (
            "Detecting recurring fulfillment friction protects buyer trust, while order-level review attribution caveats "
            "prevent unfairly penalizing innocent co-sellers."
        ),
    }

    recommendations = [
        f"Prioritize standard/local fulfillment over express where possible: express accounts for {express_pct}% of filtered orders (simulated CO2 data).",
        f"Investigate regional carrier SLAs in '{top_5[0]}' ({top_5[2]}% late-delivery rate on real Olist timestamps) and promote same-state seller matching.",
        f"Support smaller merchants: the top 10 sellers hold {top10_pct}% of filtered revenue (real Olist sales data).",
    ]

    return {
        "insights": [insight_1, insight_2, insight_3, insight_4, insight_5, insight_6, insight_7, insight_8],
        "recommendations": recommendations,
    }
