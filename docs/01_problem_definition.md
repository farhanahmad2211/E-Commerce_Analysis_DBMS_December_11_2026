# Stage 1: Problem Definition & System Requirements

## 1. Problem Statement
E-commerce businesses generate large volumes of order, customer, product, seller and payment data, but raw tables do not answer business or societal questions. This system stores the data in a normalized MySQL database and lets users explore sales through SQL-driven filters, aggregations, and sustainability-focused insights.

*(Assumption: Of the 9 CSV files in `/data`, `olist_geolocation_dataset.csv` is treated as an auxiliary zip-prefix coordinate reference excluded from the core 9-entity relational schema in Stage 1.)*

---

## 2. Project Scope

### In Scope
- **Normalized MySQL 8 Database (`ecommerce_db`)**: 9 core tables (`categories`, `customers`, `sellers`, `products`, `orders`, `order_items`, `payments`, `reviews`, `shipping_sustainability`) up to 3NF with strict primary keys, foreign keys, `CHECK` constraints, `UNIQUE` constraints, and query-supporting indexes.
- **Historical Dataset Ingestion**: Loading the Olist Brazilian E-Commerce dataset (~99k orders, ~112k line items, ~33k products, ~3k sellers, ~104k payments, ~99k reviews, 71+ categories) alongside per-order sustainability attributes (`packaging_type`, `shipping_mode`, `est_co2_kg`).
- **SQL-Driven Web Application**: A local Flask + HTML/CSS/JS application using raw parameterized SQL queries (`%s` placeholders, zero ORM) so every table, filter, form submission, and Chart.js visualization reflects live database queries.
- **SQL Transparency**: A `"View SQL"` button on every analytics card displaying the exact SQL query executed on the server.
- **Societal & Sustainability Analytics**: Measuring estimated shipping CO₂ footprint, packaging mix, and eco-friendly fulfillment trade-offs alongside revenue and customer satisfaction.

### Out of Scope
- Real-time payment gateway integration, live courier tracking APIs, or external cloud hosting.
- Machine learning demand forecasting or automated recommendation engines.
- Multi-tenant authentication/OAuth (user roles are modeled conceptually for workflows rather than enterprise SSO).

---

## 3. User Types & Responsibilities

| User Type | Primary Goal | Core Actions in the System |
| :--- | :--- | :--- |
| **Admin** | Maintain data integrity, onboard new records, and manage order/sustainability entries. | • Add/update products, sellers, categories, and new orders.<br>• Record or update `shipping_sustainability` attributes (`packaging_type`, `shipping_mode`, `est_co2_kg`) for orders.<br>• Update `order_status` and inspect constraint-enforced validation errors. |
| **Analyst** | Explore sales performance, seller/customer behavior, review sentiment, and carbon footprint using SQL filters. | • Filter orders and KPIs by date range, `order_status`, `customer_state`, `product_category_name_english`, `payment_type`, and `packaging_type`.<br>• Inspect multi-table aggregations, rankings, and subqueries.<br>• Click **"View SQL"** on any analytics card to inspect the underlying query for reporting and viva defense. |

---

## 4. Data Requirements

Data comes from `/data` (Olist Brazilian E-Commerce CSVs) plus order-level sustainability metrics:

| Source File / Domain | Target Table | Key Attributes & Expected Volume |
| :--- | :--- | :--- |
| `product_category_name_translation.csv` | `categories` | Portuguese category name (PK) and unique English translation (71 translated + untranslated fallback categories found in products). |
| `olist_customers_dataset.csv` | `customers` | `customer_id` (per-order customer key, 99,441 rows), `customer_unique_id` (96,096 unique buyers), 5-char zip prefix, city, 2-letter state. |
| `olist_sellers_dataset.csv` | `sellers` | `seller_id` (3,095 sellers), 5-char zip prefix, city, 2-letter state. |
| `olist_products_dataset.csv` | `products` | `product_id` (32,951 products), nullable FK to `categories`, name/description lengths, photo count, weight (g), dimensions (cm). |
| `olist_orders_dataset.csv` | `orders` | `order_id` (99,441 orders), FK to `customers`, `order_status`, purchase/approval/carrier/delivery/estimated timestamps. |
| `olist_order_items_dataset.csv` | `order_items` | Composite PK `(order_id, order_item_id)` (112,650 items), FKs to `orders`, `products`, `sellers`, `shipping_limit_date`, `price`, `freight_value`. |
| `olist_order_payments_dataset.csv` | `payments` | Composite PK `(order_id, payment_sequential)` (103,886 payments), `payment_type`, `payment_installments`, `payment_value`. |
| `olist_order_reviews_dataset.csv` | `reviews` | Composite PK `(review_id, order_id)` (99,224 rows; `review_id` repeats across 814 multi-order reviews), `review_score` (1–5), title, message, timestamps. |
| Sustainability extension | `shipping_sustainability` | 1:1 with `orders`, tracking `packaging_type`, `shipping_mode`, and `est_co2_kg` per order. |

---

## 5. Eight Concrete Questions the System Will Answer

1. **Monthly Revenue & Order Volume Trend (Joins + Aggregation)**  
   *How do total gross revenue (`price + freight_value`), order count, and average order value evolve month by month across delivered vs. canceled orders?*
2. **Top Product Categories by Revenue & Review Satisfaction (Multi-table Join + `GROUP BY` / `HAVING`)**  
   *Which English product categories generate the highest total sales and have at least 100 items sold, and what is their average `review_score`?*
3. **High-Value Sellers Above Global Average (Subquery + `HAVING`)**  
   *Which sellers earn above the platform-wide average seller revenue and maintain an average review score of 4.0 or higher?*
4. **State-Level Customer Demand vs. Delivery Delay (Join + Date Diff Aggregation)**  
   *Which Brazilian states (`customer_state`) place the most orders, and how does actual delivery time (`order_delivered_customer_date - order_purchase_timestamp`) compare to estimated delivery?*
5. **Payment Method & Installment Behavior (Aggregation + Filtering)**  
   *How do order counts, total payment value, and average installments break down across `credit_card`, `boleto`, `voucher`, and `debit_card`?*
6. **Repeat Buyer Rate (Subquery + Grouping on `customer_unique_id`)**  
   *How many buyers (`customer_unique_id`) placed more than one order, and what share of total revenue comes from repeat buyers vs. one-time buyers?*
7. **Sustainability Impact by Shipping Mode & Packaging Type (Societal Insight + Join + Aggregation)**  
   *What is the total and average estimated CO₂ emissions (`est_co2_kg`) per `shipping_mode` and `packaging_type`, and which categories contribute the highest carbon intensity per unit sold?*
8. **Eco-Friendly Fulfillment vs. Customer Satisfaction & Cost (Societal Insight + Subquery/Join)**  
   *Do orders using eco-friendly packaging (`recycled`, `minimal`) and lower-emission shipping (`local`, `standard`) achieve comparable `review_score` and `freight_value` to `plastic` + `express`?*
