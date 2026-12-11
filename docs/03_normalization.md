# Stage 1: Normalization Write-Up (UNF -> 1NF -> 2NF -> 3NF)

This document traces the normalization of our database starting from a single denormalized relation `raw_sales_log` (defined in `/sql/02_raw_sales_log.sql`) up to the 9 final **3NF** tables in `/sql/01_schema.sql`.

---

## 1. Starting Point: Unnormalized Form (UNF)

Imagine an unnormalized operational spreadsheet or log where **each order** is stored as one row, and multi-valued attributes such as items, payments, and reviews are stuffed into repeating groups or delimited lists:

```text
raw_sales_log_UNF(
    order_id, order_status, order_purchase_timestamp, ...,
    customer_id, customer_unique_id, customer_zip_code_prefix, customer_city, customer_state,
    items_list [ (order_item_id, product_id, product_category_name, product_category_name_english,
                  product_weight_g, seller_id, seller_city, seller_state, price, freight_value), ... ],
    payments_list [ (payment_sequential, payment_type, payment_installments, payment_value), ... ],
    reviews_list [ (review_id, review_score, review_comment_title, review_comment_message), ... ],
    packaging_type, shipping_mode, est_co2_kg
)
```

### Problems in UNF
- **Non-atomic cells**: `items_list`, `payments_list`, and `reviews_list` hold multiple values inside a single row, making standard SQL joins, `SUM()`, and `WHERE` filters impossible without string parsing.

---

## 2. First Normal Form (1NF): `raw_sales_log`

To reach **1NF**, we eliminate repeating groups so every attribute holds a single atomic value and choose a composite primary key that uniquely identifies each row:

```text
raw_sales_log(
    order_id, order_item_id, payment_sequential,
    order_status, order_purchase_timestamp, order_approved_at,
    order_delivered_carrier_date, order_delivered_customer_date, order_estimated_delivery_date,
    customer_id, customer_unique_id, customer_zip_code_prefix, customer_city, customer_state,
    product_id, product_category_name, product_category_name_english,
    product_name_length, product_description_length, product_photos_qty,
    product_weight_g, product_length_cm, product_height_cm, product_width_cm,
    seller_id, seller_zip_code_prefix, seller_city, seller_state,
    shipping_limit_date, price, freight_value,
    payment_type, payment_installments, payment_value,
    review_id, review_score, review_comment_title, review_comment_message,
    review_creation_date, review_answer_timestamp,
    packaging_type, shipping_mode, est_co2_kg
)
```
*(In `/sql/02_raw_sales_log.sql`, `raw_sales_log` represents this flat 1NF table with composite PK `(order_id, order_item_id, payment_sequential)`—noting that in practice, if an order has 2 items and 2 payments, it produces 2 × 2 = 4 rows, and an order with 0 items cannot even appear if `order_item_id` is part of the PK!)*

### Anomalies Remaining in 1NF (`raw_sales_log`)
1. **Insertion Anomaly**: You cannot insert a new `product`, `seller`, `customer`, or `category` unless an order with an item and a payment already exists. Likewise, a `created` or `canceled` order with 0 items cannot be recorded cleanly.
2. **Update Anomaly**: Changing a `seller_city`, `product_category_name_english`, or `customer_city` requires updating potentially thousands of repeated rows in `raw_sales_log`. Updating only some rows causes inconsistent data.
3. **Deletion Anomaly**: Deleting the only order row for a product or seller permanently erases that product's dimensions or seller's location from the database.

---

## 3. Second Normal Form (2NF): Removing Partial Dependencies

A relation in 1NF is in **2NF** if every non-key attribute is **fully functionally dependent** on the *entire* primary key `(order_id, order_item_id, payment_sequential)`, with no **partial dependencies** on a proper subset of the key.

### Partial Functional Dependencies Identified in 1NF
- **Depends only on `order_id`**:
  - `order_id -> order_status, order_purchase_timestamp, order_approved_at, order_delivered_carrier_date, order_delivered_customer_date, order_estimated_delivery_date, customer_id, customer_unique_id, customer_zip_code_prefix, customer_city, customer_state, packaging_type, shipping_mode, est_co2_kg`
- **Depends only on `(order_id, payment_sequential)`**:
  - `(order_id, payment_sequential) -> payment_type, payment_installments, payment_value`
- **Depends only on `(order_id, order_item_id)`**:
  - `(order_id, order_item_id) -> product_id, product_category_name, product_category_name_english, product_weight_g, ..., seller_id, seller_zip_code_prefix, seller_city, seller_state, shipping_limit_date, price, freight_value`
- **Depends on `(review_id, order_id)`** (separate multivalued dependency from items/payments):
  - `(review_id, order_id) -> review_score, review_comment_title, review_comment_message, review_creation_date, review_answer_timestamp`

### Decomposition to 2NF
Splitting by those partial dependencies produces:
1. **`orders_and_customer`** (`PK: order_id`) — order attributes + customer attributes + sustainability attributes (or **`shipping_sustainability`** split 1:1 on `order_id`).
2. **`order_items_full`** (`PK: (order_id, order_item_id)`) — line item price/freight + product attributes + seller attributes.
3. **`payments`** (`PK: (order_id, payment_sequential)`) — payment details.
4. **`reviews`** (`PK: (review_id, order_id)`) — review details.
5. **`shipping_sustainability`** (`PK: sustainability_id`, `UQ: order_id`) — `packaging_type, shipping_mode, est_co2_kg`.

### Anomalies Removed by 2NF
- **Insertion Anomaly Removed**: Orders, payments, reviews, and sustainability records are now independent of line items (orders with 0 items can exist; multi-payment orders no longer multiply item rows).
- **Update/Deletion Anomaly Partially Removed**: Updating `payment_value` or `order_status` touches only one row instead of multiplying across all items × payments.

*(Remaining issue in 2NF: Non-key attributes still determine other non-key attributes—transitive dependencies!)*

---

## 4. Third Normal Form (3NF): Removing Transitive Dependencies

A relation in 2NF is in **3NF** if it has **no transitive dependencies** of non-key attributes on the primary key (i.e., for every non-trivial FD $X \to A$, either $X$ is a superkey or $A$ is a prime attribute).

### Transitive Dependencies Identified in 2NF
1. Inside `orders_and_customer` (`PK: order_id`):
   - `order_id -> customer_id` and `customer_id -> customer_unique_id, customer_zip_code_prefix, customer_city, customer_state`
   - **Action**: Extract **`customers`** (`PK: customer_id`), leaving only FK `customer_id` in **`orders`**.
2. Inside `order_items_full` (`PK: (order_id, order_item_id)`):
   - `(order_id, order_item_id) -> product_id` and `product_id -> product_category_name, product_category_name_english, product_name_length, product_description_length, product_photos_qty, product_weight_g, product_length_cm, product_height_cm, product_width_cm`
   - `(order_id, order_item_id) -> seller_id` and `seller_id -> seller_zip_code_prefix, seller_city, seller_state`
   - **Action**: Extract **`products`** (`PK: product_id`) and **`sellers`** (`PK: seller_id`), leaving only FKs `product_id` and `seller_id` in **`order_items`**.
3. Inside `products` (`PK: product_id`):
   - `product_id -> product_category_name` and `product_category_name -> product_category_name_english`
   - **Action**: Extract **`categories`** (`PK: product_category_name`), leaving only FK `product_category_name` in **`products`**.

### Anomalies Removed by 3NF
- **Insertion Anomaly Removed**: We can register new `customers`, `categories`, `products`, and `sellers` before any order is placed.
- **Update Anomaly Removed**: Updating a category's English translation, a product's weight, or a seller's city requires changing **exactly one row** in `categories`, `products`, or `sellers`.
- **Deletion Anomaly Removed**: Deleting an order or an order item no longer deletes the associated customer, product, category, or seller master data.

---

## 5. Why All 9 Final Tables Are in 3NF

1. **`categories(product_category_name, product_category_name_english)`**
   - PK: `product_category_name`. Candidate key: `product_category_name_english` (`UNIQUE`). Every attribute depends only on the key -> **3NF**.
2. **`customers(customer_id, customer_unique_id, customer_zip_code_prefix, customer_city, customer_state)`**
   - PK: `customer_id`.
   - *Viva Check — Why not split `zip_code_prefix -> city, state` or `customer_unique_id -> address`?* Inspection of `/data/olist_customers_dataset.csv` shows **39 zip code prefixes map to multiple `(city, state)` pairs** (5-digit prefixes span municipality boundaries/spellings), and **252 `customer_unique_id` values have multiple shipping addresses** across orders. Therefore neither `zip_code_prefix -> city, state` nor `customer_unique_id -> address` is a valid functional dependency in the dataset. All attributes depend directly on `customer_id` -> **3NF**.
3. **`sellers(seller_id, seller_zip_code_prefix, seller_city, seller_state)`**
   - PK: `seller_id`. Same 5-digit CEP prefix property as `customers`; all attributes depend solely on `seller_id` -> **3NF**.
4. **`products(product_id, product_category_name, product_name_length, product_description_length, product_photos_qty, product_weight_g, product_length_cm, product_height_cm, product_width_cm)`**
   - PK: `product_id`. English category name was moved to `categories`. No remaining non-key attribute determines another -> **3NF**.
5. **`orders(order_id, customer_id, order_status, order_purchase_timestamp, order_approved_at, order_delivered_carrier_date, order_delivered_customer_date, order_estimated_delivery_date)`**
   - PK: `order_id`. Customer attributes were moved to `customers`, and sustainability attributes to `shipping_sustainability`. All columns depend directly on `order_id` -> **3NF**.
6. **`order_items(order_id, order_item_id, product_id, seller_id, shipping_limit_date, price, freight_value)`**
   - PK: `(order_id, order_item_id)`. Product and seller details were moved to their own tables. `shipping_limit_date`, `price`, and `freight_value` depend on the full `(order_id, order_item_id)` key -> **3NF**.
7. **`payments(order_id, payment_sequential, payment_type, payment_installments, payment_value)`**
   - PK: `(order_id, payment_sequential)`. All non-key columns depend on the full payment line key -> **3NF**.
8. **`reviews(review_id, order_id, review_score, review_comment_title, review_comment_message, review_creation_date, review_answer_timestamp)`**
   - PK: `(review_id, order_id)`. Every review score, comment, and timestamp belongs to that specific `(review_id, order_id)` pair -> **3NF**.
9. **`shipping_sustainability(sustainability_id, order_id, packaging_type, shipping_mode, est_co2_kg)`**
   - PK: `sustainability_id`, Candidate Key: `order_id` (`UNIQUE`). `packaging_type`, `shipping_mode`, and `est_co2_kg` depend solely on the order's fulfillment configuration (no derived flags stored) -> **3NF**.

---

## 6. 3NF Justification and Known Caveats

### Why `zip_code_prefix -> city, state` in `customers` (and `sellers`) Was Kept As Is
In textbook postal examples, a zip code functionally determines city and state (`zip -> city, state`), which inside `customers(customer_id, ..., customer_zip_code_prefix, customer_city, customer_state)` would look like a transitive dependency violating 3NF. We **explicitly chose to keep `customer_zip_code_prefix`, `customer_city`, and `customer_state` in `customers`** (and similarly in `sellers`) rather than splitting out a `zip_locations` table for two reasons:

1. **Empirical Olist Data Reality**: In Brazil's 5-digit CEP prefix system, a prefix covers a broad postal zone rather than a single city spelling. Inspecting `/data/olist_customers_dataset.csv` directly shows **39 `customer_zip_code_prefix` values map to more than one `(customer_city, customer_state)` pair** (due to border towns and accent/spelling variants). Because `zip_code_prefix -> city, state` does not hold strictly in the data, splitting it out with `zip_code_prefix` as PK would fail on real rows or discard spelling detail.
2. **Practical Scope & Join Simplicity**: Keeping the 5-character `CHAR(5)` zip prefix, city, and 2-letter state directly on `customers` and `sellers` avoids an extra surrogate lookup join on every geographic filter while preserving exact order-snapshot addresses.

### Other Known Caveats
- **Per-Order `customer_id` vs. `customer_unique_id`**: In Olist, each order creates a fresh `customer_id`, while `customer_unique_id` links repeat buyers. Because **252 `customer_unique_id` values appear with multiple shipping addresses**, `customer_unique_id` does not determine address—so keeping all 5 columns in `customers` (`PK: customer_id`) preserves 3NF.
- **Simulated Sustainability Data**: `shipping_sustainability` values (`packaging_type`, `shipping_mode`, `est_co2_kg`) are synthetically generated in Stage 2 because the original Olist CSVs do not report packaging or emissions.
- **`raw_sales_log` Join Multiplication**: Because an order can have $M$ line items and $P$ payment rows, `raw_sales_log` stores $M \times P$ rows per order (and drops orders with 0 items or 0 payments), illustrating why unnormalized flat logs distort totals unless normalized to 3NF.
