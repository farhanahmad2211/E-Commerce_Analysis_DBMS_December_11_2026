-- ============================================================================
-- Stage 2: Populate Denormalized raw_sales_log From Normalized Tables
-- Prerequisites:
--   1. /sql/01_schema.sql and /sql/02_raw_sales_log.sql have been executed.
--   2. load_data.py and generate_sustainability.py have populated the 3NF tables.
--
-- EXPECTED ROW COUNT EXPLANATION:
--   raw_sales_log has PRIMARY KEY (order_id, order_item_id, payment_sequential).
--   Because an order can have M items in order_items AND P payment rows in
--   payments, joining order_items INNER JOIN payments ON order_id produces
--   M x P rows for each order (MORE rows than order_items alone, while orders
--   with 0 items or 0 payments produce 0 rows).
--   To avoid duplicate PKs when an order has >1 review, we pick at most one
--   latest review per order_id using ROW_NUMBER(). Therefore, the final row
--   count of raw_sales_log equals:
--       SELECT COUNT(*) FROM order_items oi
--       INNER JOIN payments p ON oi.order_id = p.order_id;
-- ============================================================================

USE ecommerce_db;

INSERT IGNORE INTO raw_sales_log (
    order_id,
    order_item_id,
    payment_sequential,
    order_status,
    order_purchase_timestamp,
    order_approved_at,
    order_delivered_carrier_date,
    order_delivered_customer_date,
    order_estimated_delivery_date,
    customer_id,
    customer_unique_id,
    customer_zip_code_prefix,
    customer_city,
    customer_state,
    product_id,
    product_category_name,
    product_category_name_english,
    product_name_length,
    product_description_length,
    product_photos_qty,
    product_weight_g,
    product_length_cm,
    product_height_cm,
    product_width_cm,
    seller_id,
    seller_zip_code_prefix,
    seller_city,
    seller_state,
    shipping_limit_date,
    price,
    freight_value,
    payment_type,
    payment_installments,
    payment_value,
    review_id,
    review_score,
    review_comment_title,
    review_comment_message,
    review_creation_date,
    review_answer_timestamp,
    packaging_type,
    shipping_mode,
    est_co2_kg
)
SELECT
    o.order_id,
    oi.order_item_id,
    pay.payment_sequential,
    o.order_status,
    o.order_purchase_timestamp,
    o.order_approved_at,
    o.order_delivered_carrier_date,
    o.order_delivered_customer_date,
    o.order_estimated_delivery_date,
    c.customer_id,
    c.customer_unique_id,
    c.customer_zip_code_prefix,
    c.customer_city,
    c.customer_state,
    p.product_id,
    p.product_category_name,
    cat.product_category_name_english,
    p.product_name_length,
    p.product_description_length,
    p.product_photos_qty,
    p.product_weight_g,
    p.product_length_cm,
    p.product_height_cm,
    p.product_width_cm,
    s.seller_id,
    s.seller_zip_code_prefix,
    s.seller_city,
    s.seller_state,
    oi.shipping_limit_date,
    oi.price,
    oi.freight_value,
    pay.payment_type,
    pay.payment_installments,
    pay.payment_value,
    rev.review_id,
    rev.review_score,
    rev.review_comment_title,
    rev.review_comment_message,
    rev.review_creation_date,
    rev.review_answer_timestamp,
    ss.packaging_type,
    ss.shipping_mode,
    ss.est_co2_kg
FROM order_items oi
INNER JOIN orders o
    ON oi.order_id = o.order_id
INNER JOIN customers c
    ON o.customer_id = c.customer_id
INNER JOIN products p
    ON oi.product_id = p.product_id
LEFT JOIN categories cat
    ON p.product_category_name = cat.product_category_name
INNER JOIN sellers s
    ON oi.seller_id = s.seller_id
INNER JOIN payments pay
    ON oi.order_id = pay.order_id
LEFT JOIN (
    SELECT
        review_id,
        order_id,
        review_score,
        review_comment_title,
        review_comment_message,
        review_creation_date,
        review_answer_timestamp,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY review_creation_date DESC, review_id ASC
        ) AS rn
    FROM reviews
) rev
    ON o.order_id = rev.order_id AND rev.rn = 1
LEFT JOIN shipping_sustainability ss
    ON o.order_id = ss.order_id;
