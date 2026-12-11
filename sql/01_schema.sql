-- ============================================================================
-- Stage 1: Normalized 3NF Relational Schema for E-Commerce Sales Analytics
-- Target DBMS: MySQL 8.0+ (InnoDB, utf8mb4)
-- Database: ecommerce_db
-- Note: Do NOT run automatically in Stage 1; review first.
-- ============================================================================

CREATE DATABASE IF NOT EXISTS ecommerce_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE ecommerce_db;

SET NAMES utf8mb4;

-- ----------------------------------------------------------------------------
-- 1. categories
-- Maps Portuguese category names (from products & translation CSV) to English.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS categories (
    product_category_name         VARCHAR(60) NOT NULL,
    product_category_name_english VARCHAR(80) NULL,
    PRIMARY KEY (product_category_name),
    UNIQUE KEY uq_categories_english_name (product_category_name_english)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ----------------------------------------------------------------------------
-- 2. customers
-- Stores per-order customer snapshot (customer_id) and buyer id (customer_unique_id).
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS customers (
    customer_id              CHAR(32)    NOT NULL,
    customer_unique_id       CHAR(32)    NOT NULL,
    customer_zip_code_prefix CHAR(5)     NOT NULL,
    customer_city            VARCHAR(50) NOT NULL,
    customer_state           CHAR(2)     NOT NULL,
    PRIMARY KEY (customer_id),
    CONSTRAINT chk_customers_zip_len   CHECK (CHAR_LENGTH(customer_zip_code_prefix) = 5),
    CONSTRAINT chk_customers_state_len CHECK (CHAR_LENGTH(customer_state) = 2),
    INDEX idx_customers_unique_id  (customer_unique_id),
    INDEX idx_customers_state_city (customer_state, customer_city)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ----------------------------------------------------------------------------
-- 3. sellers
-- Stores marketplace sellers and their geographic location.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sellers (
    seller_id              CHAR(32)    NOT NULL,
    seller_zip_code_prefix CHAR(5)     NOT NULL,
    seller_city            VARCHAR(50) NOT NULL,
    seller_state           CHAR(2)     NOT NULL,
    PRIMARY KEY (seller_id),
    CONSTRAINT chk_sellers_zip_len   CHECK (CHAR_LENGTH(seller_zip_code_prefix) = 5),
    CONSTRAINT chk_sellers_state_len CHECK (CHAR_LENGTH(seller_state) = 2),
    INDEX idx_sellers_state_city (seller_state, seller_city)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ----------------------------------------------------------------------------
-- 4. products
-- Note: CSV headers spell length as 'product_name_lenght' and
--       'product_description_lenght'; mapped here to standard spelling.
--       product_category_name is NULLable because 610 Olist rows lack a category.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS products (
    product_id                 CHAR(32)    NOT NULL,
    product_category_name      VARCHAR(60) NULL,
    product_name_length        INT         NULL,
    product_description_length INT         NULL,
    product_photos_qty         INT         NULL,
    product_weight_g           INT         NULL,
    product_length_cm          INT         NULL,
    product_height_cm          INT         NULL,
    product_width_cm           INT         NULL,
    PRIMARY KEY (product_id),
    CONSTRAINT fk_products_category
        FOREIGN KEY (product_category_name)
        REFERENCES categories (product_category_name)
        -- WHY SET NULL: Keep historical product records even if a category entry is removed.
        ON DELETE SET NULL
        ON UPDATE CASCADE,
    CONSTRAINT chk_products_non_negative CHECK (
        (product_name_length        IS NULL OR product_name_length        >= 0) AND
        (product_description_length IS NULL OR product_description_length >= 0) AND
        (product_photos_qty         IS NULL OR product_photos_qty         >= 0) AND
        (product_weight_g           IS NULL OR product_weight_g           >= 0) AND
        (product_length_cm          IS NULL OR product_length_cm          >= 0) AND
        (product_height_cm          IS NULL OR product_height_cm          >= 0) AND
        (product_width_cm           IS NULL OR product_width_cm           >= 0)
    ),
    INDEX idx_products_category (product_category_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ----------------------------------------------------------------------------
-- 5. orders
-- Tracks order lifecycle timestamps and fulfillment status.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS orders (
    order_id                      CHAR(32)    NOT NULL,
    customer_id                   CHAR(32)    NOT NULL,
    order_status                  VARCHAR(20) NOT NULL,
    order_purchase_timestamp      DATETIME    NOT NULL,
    order_approved_at             DATETIME    NULL,
    order_delivered_carrier_date  DATETIME    NULL,
    order_delivered_customer_date DATETIME    NULL,
    order_estimated_delivery_date DATETIME    NOT NULL,
    PRIMARY KEY (order_id),
    CONSTRAINT fk_orders_customer
        FOREIGN KEY (customer_id)
        REFERENCES customers (customer_id)
        -- WHY RESTRICT: Prevent deleting a customer who still has order history.
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT chk_orders_status CHECK (
        order_status IN (
            'created', 'approved', 'invoiced', 'processing',
            'shipped', 'delivered', 'unavailable', 'canceled'
        )
    ),
    INDEX idx_orders_customer      (customer_id),
    INDEX idx_orders_purchase_date (order_purchase_timestamp),
    INDEX idx_orders_status_date   (order_status, order_purchase_timestamp)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ----------------------------------------------------------------------------
-- 6. order_items
-- Associative table resolving M:N between orders, products, and sellers.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS order_items (
    order_id            CHAR(32)      NOT NULL,
    order_item_id       INT           NOT NULL,
    product_id          CHAR(32)      NOT NULL,
    seller_id           CHAR(32)      NOT NULL,
    shipping_limit_date DATETIME      NOT NULL,
    price               DECIMAL(10,2) NOT NULL,
    freight_value       DECIMAL(10,2) NOT NULL,
    PRIMARY KEY (order_id, order_item_id),
    CONSTRAINT fk_order_items_order
        FOREIGN KEY (order_id)
        REFERENCES orders (order_id)
        -- WHY CASCADE: Line items cannot exist without their parent order.
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_order_items_product
        FOREIGN KEY (product_id)
        REFERENCES products (product_id)
        -- WHY RESTRICT: Preserve sales history by blocking deletion of ordered products.
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT fk_order_items_seller
        FOREIGN KEY (seller_id)
        REFERENCES sellers (seller_id)
        -- WHY RESTRICT: Preserve sales history by blocking deletion of active sellers.
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT chk_order_items_values CHECK (
        order_item_id >= 1 AND
        price         >= 0 AND
        freight_value >= 0
    ),
    INDEX idx_order_items_product (product_id),
    INDEX idx_order_items_seller  (seller_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ----------------------------------------------------------------------------
-- 7. payments
-- Stores one or more payment methods/installments per order.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS payments (
    order_id             CHAR(32)      NOT NULL,
    payment_sequential   INT           NOT NULL,
    payment_type         VARCHAR(20)   NOT NULL,
    payment_installments INT           NOT NULL,
    payment_value        DECIMAL(10,2) NOT NULL,
    PRIMARY KEY (order_id, payment_sequential),
    CONSTRAINT fk_payments_order
        FOREIGN KEY (order_id)
        REFERENCES orders (order_id)
        -- WHY CASCADE: Payment rows are dependent parts of an order.
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT chk_payments_type CHECK (
        payment_type IN ('credit_card', 'boleto', 'voucher', 'debit_card', 'not_defined')
    ),
    CONSTRAINT chk_payments_values CHECK (
        payment_sequential   >= 1 AND
        payment_installments >= 0 AND
        payment_value        >= 0
    ),
    INDEX idx_payments_type (payment_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ----------------------------------------------------------------------------
-- 8. reviews
-- Composite PK (review_id, order_id) because Olist allows one review_id to
-- appear on multiple orders.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS reviews (
    review_id               CHAR(32)     NOT NULL,
    order_id                CHAR(32)     NOT NULL,
    review_score            TINYINT      NOT NULL,
    review_comment_title    VARCHAR(100) NULL,
    review_comment_message  VARCHAR(500) NULL,
    review_creation_date    DATETIME     NOT NULL,
    review_answer_timestamp DATETIME     NULL,
    PRIMARY KEY (review_id, order_id),
    CONSTRAINT fk_reviews_order
        FOREIGN KEY (order_id)
        REFERENCES orders (order_id)
        -- WHY CASCADE: Reviews belong strictly to an order; deleting the order deletes its reviews.
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT chk_reviews_score CHECK (review_score BETWEEN 1 AND 5),
    INDEX idx_reviews_order (order_id),
    INDEX idx_reviews_score (review_score)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ----------------------------------------------------------------------------
-- 9. shipping_sustainability
-- Tracks packaging and carbon footprint per order (1:1 via UNIQUE order_id).
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS shipping_sustainability (
    sustainability_id BIGINT AUTO_INCREMENT NOT NULL,
    order_id          CHAR(32)              NOT NULL,
    packaging_type    VARCHAR(30)           NOT NULL,
    shipping_mode     VARCHAR(30)           NOT NULL,
    est_co2_kg        DECIMAL(8,3)          NOT NULL,
    PRIMARY KEY (sustainability_id),
    UNIQUE KEY uq_sustainability_order (order_id),
    CONSTRAINT fk_sustainability_order
        FOREIGN KEY (order_id)
        REFERENCES orders (order_id)
        -- WHY CASCADE: Sustainability log belongs strictly to a single order.
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT chk_sustainability_packaging CHECK (
        packaging_type IN (
            'plastic',
            'recycled',
            'minimal'
        )
    ),
    CONSTRAINT chk_sustainability_mode CHECK (
        shipping_mode IN (
            'standard',
            'express',
            'local'
        )
    ),
    CONSTRAINT chk_sustainability_co2 CHECK (est_co2_kg >= 0),
    INDEX idx_sustainability_pkg_mode (packaging_type, shipping_mode)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
