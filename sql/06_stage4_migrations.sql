-- ============================================================================
-- Stage 4: Non-Destructive Schema Migration
-- Adds products.current_price to support updating a product's current catalog
-- price without modifying historical transaction prices in order_items.price.
-- Existing products remain NULL (historical pricing is never invented).
-- ============================================================================

USE ecommerce_db;

ALTER TABLE products
    ADD COLUMN current_price DECIMAL(10,2) NULL AFTER product_width_cm,
    ADD CONSTRAINT chk_products_current_price CHECK (
        current_price IS NULL OR current_price >= 0
    );
