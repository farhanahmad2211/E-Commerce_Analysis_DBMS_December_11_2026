# Stage 1: Entity-Relationship (ER) Model

This document defines the 9 core entities, their attributes, keys, relationships, cardinalities, and participation constraints for `ecommerce_db`.

---

## 1. Entities & Attributes

### 1.1 `categories` (Strong Entity)
Stores Portuguese-to-English product category translations.
- **`product_category_name`** (`VARCHAR(60)`, **PK**, `NOT NULL`) — Original Portuguese category identifier.
- `product_category_name_english` (`VARCHAR(80)`, `UNIQUE`, `NULL`) — English category name (nullable for untranslated categories).

### 1.2 `customers` (Strong Entity)
Represents order-level customer records (in Olist, each order generates a `customer_id`, while `customer_unique_id` identifies the buyer across orders).
- **`customer_id`** (`CHAR(32)`, **PK**, `NOT NULL`)
- `customer_unique_id` (`CHAR(32)`, `NOT NULL`)
- `customer_zip_code_prefix` (`CHAR(5)`, `NOT NULL`)
- `customer_city` (`VARCHAR(50)`, `NOT NULL`)
- `customer_state` (`CHAR(2)`, `NOT NULL`)

### 1.3 `sellers` (Strong Entity)
Represents marketplace merchants fulfilling order items.
- **`seller_id`** (`CHAR(32)`, **PK**, `NOT NULL`)
- `seller_zip_code_prefix` (`CHAR(5)`, `NOT NULL`)
- `seller_city` (`VARCHAR(50)`, `NOT NULL`)
- `seller_state` (`CHAR(2)`, `NOT NULL`)

### 1.4 `products` (Strong Entity)
Represents catalog items sold on the marketplace.
- **`product_id`** (`CHAR(32)`, **PK**, `NOT NULL`)
- `product_category_name` (`VARCHAR(60)`, **FK** -> `categories.product_category_name`, `NULL`)
- `product_name_length` (`INT`, `NULL`) *(mapped from CSV `product_name_lenght`)*
- `product_description_length` (`INT`, `NULL`) *(mapped from CSV `product_description_lenght`)*
- `product_photos_qty` (`INT`, `NULL`)
- `product_weight_g` (`INT`, `NULL`)
- `product_length_cm` (`INT`, `NULL`)
- `product_height_cm` (`INT`, `NULL`)
- `product_width_cm` (`INT`, `NULL`)

### 1.5 `orders` (Strong Entity)
Represents a customer's purchase transaction and fulfillment lifecycle.
- **`order_id`** (`CHAR(32)`, **PK**, `NOT NULL`)
- `customer_id` (`CHAR(32)`, **FK** -> `customers.customer_id`, `NOT NULL`)
- `order_status` (`VARCHAR(20)`, `NOT NULL`)
- `order_purchase_timestamp` (`DATETIME`, `NOT NULL`)
- `order_approved_at` (`DATETIME`, `NULL`)
- `order_delivered_carrier_date` (`DATETIME`, `NULL`)
- `order_delivered_customer_date` (`DATETIME`, `NULL`)
- `order_estimated_delivery_date` (`DATETIME`, `NOT NULL`)

### 1.6 `order_items` (Weak / Associative Entity)
Resolves the M:N relationships between `orders`, `products`, and `sellers` at the individual line-item level.
- **`order_id`** (`CHAR(32)`, **PK**, **FK** -> `orders.order_id`, `NOT NULL`)
- **`order_item_id`** (`INT`, **PK**, `NOT NULL`) — Line number within the order (`1, 2, ...`).
- `product_id` (`CHAR(32)`, **FK** -> `products.product_id`, `NOT NULL`)
- `seller_id` (`CHAR(32)`, **FK** -> `sellers.seller_id`, `NOT NULL`)
- `shipping_limit_date` (`DATETIME`, `NOT NULL`)
- `price` (`DECIMAL(10,2)`, `NOT NULL`)
- `freight_value` (`DECIMAL(10,2)`, `NOT NULL`)

### 1.7 `payments` (Weak Entity)
Stores one or more payment installments/methods used to settle an order.
- **`order_id`** (`CHAR(32)`, **PK**, **FK** -> `orders.order_id`, `NOT NULL`)
- **`payment_sequential`** (`INT`, **PK**, `NOT NULL`) — Sequence number (`1, 2, ...`) within the order.
- `payment_type` (`VARCHAR(20)`, `NOT NULL`)
- `payment_installments` (`INT`, `NOT NULL`)
- `payment_value` (`DECIMAL(10,2)`, `NOT NULL`)

### 1.8 `reviews` (Weak / Dependent Entity)
Stores customer ratings and comments per order. Because the Olist dataset allows the same `review_id` to reference multiple orders, the primary key is composite `(review_id, order_id)`.
- **`review_id`** (`CHAR(32)`, **PK**, `NOT NULL`)
- **`order_id`** (`CHAR(32)`, **PK**, **FK** -> `orders.order_id`, `NOT NULL`)
- `review_score` (`TINYINT`, `NOT NULL`) — Integer `1` to `5`.
- `review_comment_title` (`VARCHAR(100)`, `NULL`)
- `review_comment_message` (`VARCHAR(500)`, `NULL`)
- `review_creation_date` (`DATETIME`, `NOT NULL`)
- `review_answer_timestamp` (`DATETIME`, `NULL`)

### 1.9 `shipping_sustainability` (Dependent 1:1 Entity)
Captures environmental and packaging metrics for each order to support societal/sustainability analytics.
- **`sustainability_id`** (`BIGINT AUTO_INCREMENT`, **PK**, `NOT NULL`)
- `order_id` (`CHAR(32)`, **FK** -> `orders.order_id`, `UNIQUE`, `NOT NULL`)
- `packaging_type` (`VARCHAR(30)`, `NOT NULL`) — `plastic`, `recycled`, `minimal`
- `shipping_mode` (`VARCHAR(30)`, `NOT NULL`) — `standard`, `express`, `local`
- `est_co2_kg` (`DECIMAL(8,3)`, `NOT NULL`)

---

## 2. Relationships, Cardinalities & Participation

| Relationship | Entities | Cardinality | Participation (Min, Max) | Implementation |
| :--- | :--- | :---: | :--- | :--- |
| **Categorizes** | `categories` — `products` | **1 : N** | `categories`: Optional `(0, N)` (a category can exist before products)<br>`products`: Optional `(0, 1)` (610 Olist products have NULL category) | FK `products.product_category_name` -> `categories.product_category_name` |
| **Places** | `customers` — `orders` | **1 : N** | `customers`: Optional `(0, N)` (customer record may exist without orders)<br>`orders`: Mandatory `(1, 1)` (every order belongs to 1 customer record) | FK `orders.customer_id` -> `customers.customer_id` |
| **Contains** *(conceptual M:N)* | `orders` — `products` | **M : N** | `orders`: Optional `(0, N)` (created/canceled orders may have 0 items)<br>`products`: Optional `(0, N)` | Resolved via associative entity **`order_items`** (`orders` 1:N `order_items`, `products` 1:N `order_items`) |
| **Fulfills** *(conceptual M:N)* | `sellers` — `orders` | **M : N** | `sellers`: Optional `(0, N)`<br>`orders`: Optional `(0, N)` (one order can buy from multiple sellers) | Resolved via associative entity **`order_items`** (`sellers` 1:N `order_items`) |
| **Composed of** | `orders` — `order_items` | **1 : N** | `orders`: Optional `(0, N)`<br>`order_items`: Mandatory `(1, 1)` (identifying relationship) | Composite PK `(order_id, order_item_id)`, FK `order_items.order_id` -> `orders.order_id` |
| **Paid via** | `orders` — `payments` | **1 : N** | `orders`: Optional `(0, N)`<br>`payments`: Mandatory `(1, 1)` (identifying relationship) | Composite PK `(order_id, payment_sequential)`, FK `payments.order_id` -> `orders.order_id` |
| **Reviewed by** | `orders` — `reviews` | **1 : N** | `orders`: Optional `(0, N)` (not every order has a review)<br>`reviews`: Mandatory `(1, 1)` per `(review_id, order_id)` pair | Composite PK `(review_id, order_id)`, FK `reviews.order_id` -> `orders.order_id` |
| **Tracked for** | `orders` — `shipping_sustainability` | **1 : 1** | `orders`: Optional `(0, 1)` (new orders may await sustainability log)<br>`shipping_sustainability`: Mandatory `(1, 1)` | `UNIQUE` FK `shipping_sustainability.order_id` -> `orders.order_id` |

---

## 3. Textual ER Diagram Overview

```text
+---------------+          1:N          +---------------+
|  categories   |<>--------------------o|   products    |
+---------------+                       +---------------+
| PK product_   |                       | PK product_id |
|    category_  |                       | FK product_   |
|    name       |                       |    category_  |
| UQ english    |                       +-------+-------+
+---------------+                               | 1
                                                |
+---------------+          1:N          +-------v-------+
|   customers   ||--------------------o<|  order_items  |
+---------------+                       +---------------+
| PK customer_  |                       | PK,FK order_id|
|    id         |                       | PK order_     |
|    unique_id  |                       |    item_id    |
+-------+-------+                       | FK product_id |
        | 1                             | FK seller_id  |
        |                               +-------+-------+
        v N                                     ^ N
+---------------+    1:N    +-----------+       |
|    orders     ||---------o|  sellers  |-------+
+---------------+           +-----------+  1:N
| PK order_id   |           | PK seller |
| FK customer_id|           |    _id    |
+---+-------+---+           +-----------+
    |       |
    | 1:N   | 1:N           +-----------------------+
    |       +-------------->|       payments        |
    |                       +-----------------------+
    |                       | PK,FK order_id        |
    |                       | PK payment_sequential |
    |                       +-----------------------+
    |
    | 1:N                   +-----------------------+
    +---------------------->|        reviews        |
    |                       +-----------------------+
    |                       | PK review_id          |
    |                       | PK,FK order_id        |
    |                       +-----------------------+
    |
    | 1:1                   +-----------------------+
    +---------------------->| shipping_sustainability|
                            +-----------------------+
                            | PK sustainability_id  |
                            | UQ,FK order_id        |
                            +-----------------------+
```
