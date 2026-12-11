-- ============================================================================
-- Stage 3: Database Views
-- Creates v_order_totals by pre-aggregating order_items and payments at the
-- order_id level before joining, preventing 1:N cross-product revenue inflation.
-- ============================================================================

USE ecommerce_db;

CREATE OR REPLACE VIEW v_order_totals AS
SELECT
    o.order_id,
    o.customer_id,
    o.order_status,
    o.order_purchase_timestamp,
    o.order_delivered_customer_date,
    o.order_estimated_delivery_date,
    COALESCE(oi_agg.item_count, 0)         AS item_count,
    COALESCE(oi_agg.items_subtotal, 0.00)  AS items_subtotal,
    COALESCE(oi_agg.freight_total, 0.00)   AS freight_total,
    COALESCE(oi_agg.gross_order_total, 0.00) AS gross_order_total,
    COALESCE(pay_agg.payment_count, 0)     AS payment_count,
    COALESCE(pay_agg.payment_total, 0.00)  AS payment_total,
    ss.packaging_type,
    ss.shipping_mode,
    ss.est_co2_kg
FROM orders o
LEFT JOIN (
    SELECT
        order_id,
        COUNT(*) AS item_count,
        ROUND(SUM(price), 2) AS items_subtotal,
        ROUND(SUM(freight_value), 2) AS freight_total,
        ROUND(SUM(price + freight_value), 2) AS gross_order_total
    FROM order_items
    GROUP BY order_id
) oi_agg
    ON o.order_id = oi_agg.order_id
LEFT JOIN (
    SELECT
        order_id,
        COUNT(*) AS payment_count,
        ROUND(SUM(payment_value), 2) AS payment_total
    FROM payments
    GROUP BY order_id
) pay_agg
    ON o.order_id = pay_agg.order_id
LEFT JOIN shipping_sustainability ss
    ON o.order_id = ss.order_id;
