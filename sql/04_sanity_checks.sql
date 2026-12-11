-- ============================================================================
-- Stage 2: Database Sanity Checks
-- Verifies row counts, foreign key integrity (0 orphans), and raw_sales_log
-- join count parity.
-- ============================================================================

USE ecommerce_db;

-- 1. Row counts per table
SELECT 'categories'              AS table_name, COUNT(*) AS row_count FROM categories
UNION ALL
SELECT 'customers'               AS table_name, COUNT(*) AS row_count FROM customers
UNION ALL
SELECT 'sellers'                 AS table_name, COUNT(*) AS row_count FROM sellers
UNION ALL
SELECT 'products'                AS table_name, COUNT(*) AS row_count FROM products
UNION ALL
SELECT 'orders'                  AS table_name, COUNT(*) AS row_count FROM orders
UNION ALL
SELECT 'order_items'             AS table_name, COUNT(*) AS row_count FROM order_items
UNION ALL
SELECT 'payments'                AS table_name, COUNT(*) AS row_count FROM payments
UNION ALL
SELECT 'reviews'                 AS table_name, COUNT(*) AS row_count FROM reviews
UNION ALL
SELECT 'shipping_sustainability' AS table_name, COUNT(*) AS row_count FROM shipping_sustainability
UNION ALL
SELECT 'raw_sales_log'           AS table_name, COUNT(*) AS row_count FROM raw_sales_log;


-- 2. Orphan Foreign Key checks (every check MUST return 0)
SELECT 'orphan_products_category' AS check_name, COUNT(*) AS orphan_count
FROM products p
LEFT JOIN categories c ON p.product_category_name = c.product_category_name
WHERE p.product_category_name IS NOT NULL AND c.product_category_name IS NULL

UNION ALL
SELECT 'orphan_orders_customer', COUNT(*)
FROM orders o
LEFT JOIN customers c ON o.customer_id = c.customer_id
WHERE c.customer_id IS NULL

UNION ALL
SELECT 'orphan_order_items_order', COUNT(*)
FROM order_items oi
LEFT JOIN orders o ON oi.order_id = o.order_id
WHERE o.order_id IS NULL

UNION ALL
SELECT 'orphan_order_items_product', COUNT(*)
FROM order_items oi
LEFT JOIN products p ON oi.product_id = p.product_id
WHERE p.product_id IS NULL

UNION ALL
SELECT 'orphan_order_items_seller', COUNT(*)
FROM order_items oi
LEFT JOIN sellers s ON oi.seller_id = s.seller_id
WHERE s.seller_id IS NULL

UNION ALL
SELECT 'orphan_payments_order', COUNT(*)
FROM payments pay
LEFT JOIN orders o ON pay.order_id = o.order_id
WHERE o.order_id IS NULL

UNION ALL
SELECT 'orphan_reviews_order', COUNT(*)
FROM reviews r
LEFT JOIN orders o ON r.order_id = o.order_id
WHERE o.order_id IS NULL

UNION ALL
SELECT 'orphan_sustainability_order', COUNT(*)
FROM shipping_sustainability ss
LEFT JOIN orders o ON ss.order_id = o.order_id
WHERE o.order_id IS NULL;


-- 3. raw_sales_log join count parity check
-- Must match COUNT(*) of (order_items INNER JOIN payments ON order_id)
SELECT
    (SELECT COUNT(*) FROM raw_sales_log) AS raw_sales_log_count,
    (SELECT COUNT(*) FROM order_items oi INNER JOIN payments p ON oi.order_id = p.order_id) AS expected_join_count,
    (SELECT COUNT(*) FROM raw_sales_log) -
    (SELECT COUNT(*) FROM order_items oi INNER JOIN payments p ON oi.order_id = p.order_id) AS difference_must_be_zero;
