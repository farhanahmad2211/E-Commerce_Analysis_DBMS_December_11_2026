-- ============================================================================
-- Stage 1: Denormalized 1NF Staging / Reference Table (raw_sales_log)
-- Purpose: Demonstrates the un-normalized/1NF starting design before 2NF/3NF
--          decomposition (see /docs/03_normalization.md).
-- Note: Do NOT load production app data here; used for schema comparison & viva.
-- ============================================================================

USE ecommerce_db;

SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS raw_sales_log (
    -- Composite key needed in 1NF because an order can have multiple items
    -- AND multiple payment rows, causing massive row & column duplication.
    order_id                      CHAR(32)      NOT NULL,
    order_item_id                 INT           NOT NULL,
    payment_sequential            INT           NOT NULL,

    -- Repeated order attributes (partial dependency on order_id)
    order_status                  VARCHAR(20)   NOT NULL,
    order_purchase_timestamp      DATETIME      NOT NULL,
    order_approved_at             DATETIME      NULL,
    order_delivered_carrier_date  DATETIME      NULL,
    order_delivered_customer_date DATETIME      NULL,
    order_estimated_delivery_date DATETIME      NOT NULL,

    -- Repeated customer attributes (transitive dependency via customer_id)
    customer_id                   CHAR(32)      NOT NULL,
    customer_unique_id            CHAR(32)      NOT NULL,
    customer_zip_code_prefix      CHAR(5)       NOT NULL,
    customer_city                 VARCHAR(50)   NOT NULL,
    customer_state                CHAR(2)       NOT NULL,

    -- Repeated product & category attributes (partial + transitive dependencies)
    product_id                    CHAR(32)      NOT NULL,
    product_category_name         VARCHAR(60)   NULL,
    product_category_name_english VARCHAR(80)   NULL,
    product_name_length           INT           NULL,
    product_description_length    INT           NULL,
    product_photos_qty            INT           NULL,
    product_weight_g              INT           NULL,
    product_length_cm             INT           NULL,
    product_height_cm             INT           NULL,
    product_width_cm              INT           NULL,

    -- Repeated seller attributes (partial + transitive dependencies)
    seller_id                     CHAR(32)      NOT NULL,
    seller_zip_code_prefix        CHAR(5)       NOT NULL,
    seller_city                   VARCHAR(50)   NOT NULL,
    seller_state                  CHAR(2)       NOT NULL,

    -- Line-item attributes (depend on order_id, order_item_id)
    shipping_limit_date           DATETIME      NOT NULL,
    price                         DECIMAL(10,2) NOT NULL,
    freight_value                 DECIMAL(10,2) NOT NULL,

    -- Payment attributes (depend on order_id, payment_sequential)
    payment_type                  VARCHAR(20)   NOT NULL,
    payment_installments          INT           NOT NULL,
    payment_value                 DECIMAL(10,2) NOT NULL,

    -- Review attributes (optional per order; repeated across items & payments)
    review_id                     CHAR(32)      NULL,
    review_score                  TINYINT       NULL,
    review_comment_title          VARCHAR(100)  NULL,
    review_comment_message        VARCHAR(500)  NULL,
    review_creation_date          DATETIME      NULL,
    review_answer_timestamp       DATETIME      NULL,

    -- Sustainability attributes (partial dependency on order_id)
    packaging_type                VARCHAR(30)   NULL,
    shipping_mode                 VARCHAR(30)   NULL,
    est_co2_kg                    DECIMAL(8,3)  NULL,

    PRIMARY KEY (order_id, order_item_id, payment_sequential)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
