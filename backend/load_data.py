"""
Stage 2: Create the MySQL schema and load Olist CSV data into ecommerce_db.

Reads credentials from .env, executes /sql/01_schema.sql, and loads the
8 Olist CSVs in strict foreign-key dependency order using batch inserts.

Usage:
    python backend/load_data.py
"""

import csv
import os
import re
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Configuration
# Set SAMPLE_ORDERS = 20000 to load a 20,000-order slice and its related rows.
# Set SAMPLE_ORDERS = None (or 0) to load the entire dataset (~99,441 orders).
# ---------------------------------------------------------------------------
SAMPLE_ORDERS = 20000
BATCH_SIZE = 2000

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
SCHEMA_SQL_PATH = PROJECT_ROOT / "sql" / "01_schema.sql"


def get_db_connection():
    """Load credentials from .env, ensure DB exists, and return a connection."""
    load_dotenv(PROJECT_ROOT / ".env")
    db_name = os.getenv("DB_NAME", "ecommerce_db").strip()
    if not re.fullmatch(r"[A-Za-z0-9_]+", db_name):
        raise ValueError(f"Invalid DB_NAME in .env: {db_name!r}")

    conn = mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        charset="utf8mb4",
    )
    cursor = conn.cursor()
    cursor.execute(
        f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
        "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
    )
    cursor.close()
    conn.database = db_name
    return conn


def run_sql_file(cursor, sql_path):
    """Execute each SQL statement in a .sql file sequentially."""
    raw_sql = sql_path.read_text(encoding="utf-8")

    # Strip full-line '--' comments before splitting on ';'
    cleaned_lines = []
    for line in raw_sql.splitlines():
        if not line.lstrip().startswith("--"):
            cleaned_lines.append(line)

    statements = "\n".join(cleaned_lines).split(";")
    for stmt in statements:
        stmt = stmt.strip()
        if stmt:
            cursor.execute(stmt)


def pad_zip(value):
    """Keep zip prefix as text and zero-pad to 5 chars so CHECK constraints pass."""
    text = (value or "").strip()
    if not text:
        return None
    return text.zfill(5)[:5]


def to_str_or_none(value):
    """Convert empty strings to SQL NULL (None)."""
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned if cleaned != "" else None


def to_int_or_none(value):
    """Convert numeric CSV text to int, or None if blank."""
    text = to_str_or_none(value)
    if text is None:
        return None
    return int(float(text))


def to_float_or_none(value):
    """Convert decimal CSV text to float, or None if blank."""
    text = to_str_or_none(value)
    if text is None:
        return None
    return float(text)


def read_csv_rows(filename):
    """Read a UTF-8 (with optional BOM) CSV into a list of dicts."""
    path = DATA_DIR / filename
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def batch_insert(cursor, conn, sql, rows, table_name):
    """Insert rows in batches using executemany and report inserted/skipped counts."""
    inserted = 0
    for start in range(0, len(rows), BATCH_SIZE):
        chunk = rows[start : start + BATCH_SIZE]
        cursor.executemany(sql, chunk)
        inserted += max(cursor.rowcount, 0)
    conn.commit()
    already_existed = len(rows) - inserted
    print(f"  [{table_name}] sent={len(rows)}, inserted={inserted}, skipped_existing_in_db={already_existed}")


def collect_sampled_orders(all_orders):
    """Select up to SAMPLE_ORDERS valid orders and track skipped rows."""
    seen_order_ids = set()
    selected_rows = []
    skipped_sample = 0
    skipped_dup = 0
    skipped_null = 0

    limit = SAMPLE_ORDERS if SAMPLE_ORDERS and SAMPLE_ORDERS > 0 else len(all_orders)

    for row in all_orders:
        order_id = to_str_or_none(row.get("order_id"))
        customer_id = to_str_or_none(row.get("customer_id"))
        status = to_str_or_none(row.get("order_status"))
        purchase_ts = to_str_or_none(row.get("order_purchase_timestamp"))
        est_ts = to_str_or_none(row.get("order_estimated_delivery_date"))

        if not (order_id and customer_id and status and purchase_ts and est_ts):
            skipped_null += 1
            continue
        if order_id in seen_order_ids:
            skipped_dup += 1
            continue
        if len(selected_rows) >= limit:
            skipped_sample += 1
            continue

        seen_order_ids.add(order_id)
        selected_rows.append((
            order_id,
            customer_id,
            status,
            purchase_ts,
            to_str_or_none(row.get("order_approved_at")),
            to_str_or_none(row.get("order_delivered_carrier_date")),
            to_str_or_none(row.get("order_delivered_customer_date")),
            est_ts,
        ))

    print(
        f"  [orders CSV] kept={len(selected_rows)}, "
        f"skipped_sample_limit={skipped_sample}, skipped_duplicate_pk={skipped_dup}, skipped_null={skipped_null}"
    )
    sampled_customer_ids = {r[1] for r in selected_rows}
    return selected_rows, seen_order_ids, sampled_customer_ids


def prepare_order_items(all_items, sampled_order_ids):
    """Filter order_items to sampled orders and track skipped counts."""
    seen_pks = set()
    rows = []
    skipped_sample = 0
    skipped_dup = 0
    skipped_null = 0

    for row in all_items:
        order_id = to_str_or_none(row.get("order_id"))
        item_id = to_int_or_none(row.get("order_item_id"))
        product_id = to_str_or_none(row.get("product_id"))
        seller_id = to_str_or_none(row.get("seller_id"))
        ship_limit = to_str_or_none(row.get("shipping_limit_date"))
        price = to_float_or_none(row.get("price"))
        freight = to_float_or_none(row.get("freight_value"))

        if not (order_id and item_id and product_id and seller_id and ship_limit) or price is None or freight is None:
            skipped_null += 1
            continue
        if order_id not in sampled_order_ids:
            skipped_sample += 1
            continue
        pk = (order_id, item_id)
        if pk in seen_pks:
            skipped_dup += 1
            continue

        seen_pks.add(pk)
        rows.append((order_id, item_id, product_id, seller_id, ship_limit, price, freight))

    print(
        f"  [order_items CSV] kept={len(rows)}, "
        f"skipped_not_in_sample={skipped_sample}, skipped_duplicate_pk={skipped_dup}, skipped_null={skipped_null}"
    )
    sampled_product_ids = {r[2] for r in rows}
    sampled_seller_ids = {r[3] for r in rows}
    return rows, sampled_product_ids, sampled_seller_ids


def prepare_customers(all_customers, sampled_customer_ids):
    """Filter customers to sampled orders and pad zip codes to 5 chars."""
    seen_pks = set()
    rows = []
    skipped_sample = 0
    skipped_dup = 0
    skipped_null = 0

    for row in all_customers:
        cust_id = to_str_or_none(row.get("customer_id"))
        unique_id = to_str_or_none(row.get("customer_unique_id"))
        zip_prefix = pad_zip(row.get("customer_zip_code_prefix"))
        city = to_str_or_none(row.get("customer_city"))
        state = to_str_or_none(row.get("customer_state"))

        if not (cust_id and unique_id and zip_prefix and city and state):
            skipped_null += 1
            continue
        if cust_id not in sampled_customer_ids:
            skipped_sample += 1
            continue
        if cust_id in seen_pks:
            skipped_dup += 1
            continue

        seen_pks.add(cust_id)
        rows.append((cust_id, unique_id, zip_prefix, city, state.upper()))

    print(
        f"  [customers CSV] kept={len(rows)}, "
        f"skipped_not_in_sample={skipped_sample}, skipped_duplicate_pk={skipped_dup}, skipped_null={skipped_null}"
    )
    return rows


def prepare_sellers(all_sellers, sampled_seller_ids):
    """Filter sellers to sampled items and pad zip codes to 5 chars."""
    seen_pks = set()
    rows = []
    skipped_sample = 0
    skipped_dup = 0
    skipped_null = 0

    for row in all_sellers:
        seller_id = to_str_or_none(row.get("seller_id"))
        zip_prefix = pad_zip(row.get("seller_zip_code_prefix"))
        city = to_str_or_none(row.get("seller_city"))
        state = to_str_or_none(row.get("seller_state"))

        if not (seller_id and zip_prefix and city and state):
            skipped_null += 1
            continue
        if seller_id not in sampled_seller_ids:
            skipped_sample += 1
            continue
        if seller_id in seen_pks:
            skipped_dup += 1
            continue

        seen_pks.add(seller_id)
        rows.append((seller_id, zip_prefix, city, state.upper()))

    print(
        f"  [sellers CSV] kept={len(rows)}, "
        f"skipped_not_in_sample={skipped_sample}, skipped_duplicate_pk={skipped_dup}, skipped_null={skipped_null}"
    )
    return rows


def prepare_products(all_products, sampled_product_ids):
    """Filter products to sampled items; handle CSV header typo & null categories."""
    seen_pks = set()
    rows = []
    used_categories = set()
    skipped_sample = 0
    skipped_dup = 0
    skipped_null = 0
    null_category_count = 0

    for row in all_products:
        product_id = to_str_or_none(row.get("product_id"))
        if not product_id:
            skipped_null += 1
            continue
        if product_id not in sampled_product_ids:
            skipped_sample += 1
            continue
        if product_id in seen_pks:
            skipped_dup += 1
            continue

        category = to_str_or_none(row.get("product_category_name"))
        if category is None:
            null_category_count += 1
        else:
            used_categories.add(category)

        seen_pks.add(product_id)
        rows.append((
            product_id,
            category,
            # Olist CSV spells 'length' as 'lenght'
            to_int_or_none(row.get("product_name_lenght")),
            to_int_or_none(row.get("product_description_lenght")),
            to_int_or_none(row.get("product_photos_qty")),
            to_int_or_none(row.get("product_weight_g")),
            to_int_or_none(row.get("product_length_cm")),
            to_int_or_none(row.get("product_height_cm")),
            to_int_or_none(row.get("product_width_cm")),
        ))

    print(
        f"  [products CSV] kept={len(rows)} (with NULL category={null_category_count}), "
        f"skipped_not_in_sample={skipped_sample}, skipped_duplicate_pk={skipped_dup}, skipped_null={skipped_null}"
    )
    return rows, used_categories


def prepare_categories(all_translations, used_product_categories):
    """
    Build category rows from the translation CSV, plus any category names found
    in products that are absent from the translation CSV (English name = NULL).
    """
    rows = []
    seen_cats = set()
    skipped_dup = 0

    for row in all_translations:
        pt_name = to_str_or_none(row.get("product_category_name"))
        en_name = to_str_or_none(row.get("product_category_name_english"))
        if not pt_name:
            continue
        if pt_name in seen_cats:
            skipped_dup += 1
            continue
        seen_cats.add(pt_name)
        rows.append((pt_name, en_name))

    missing_translation_count = 0
    for pt_name in sorted(used_product_categories):
        if pt_name not in seen_cats:
            seen_cats.add(pt_name)
            rows.append((pt_name, None))
            missing_translation_count += 1

    print(
        f"  [categories CSV] kept={len(rows)} "
        f"(missing_english_translation_added={missing_translation_count}, skipped_duplicate_pk={skipped_dup})"
    )
    return rows


def prepare_payments(all_payments, sampled_order_ids):
    """Filter payments to sampled orders and track skipped rows."""
    seen_pks = set()
    rows = []
    skipped_sample = 0
    skipped_dup = 0
    skipped_null = 0

    for row in all_payments:
        order_id = to_str_or_none(row.get("order_id"))
        seq = to_int_or_none(row.get("payment_sequential"))
        pay_type = to_str_or_none(row.get("payment_type"))
        installments = to_int_or_none(row.get("payment_installments"))
        pay_val = to_float_or_none(row.get("payment_value"))

        if not (order_id and seq and pay_type) or installments is None or pay_val is None:
            skipped_null += 1
            continue
        if order_id not in sampled_order_ids:
            skipped_sample += 1
            continue
        pk = (order_id, seq)
        if pk in seen_pks:
            skipped_dup += 1
            continue

        seen_pks.add(pk)
        rows.append((order_id, seq, pay_type, installments, pay_val))

    print(
        f"  [payments CSV] kept={len(rows)}, "
        f"skipped_not_in_sample={skipped_sample}, skipped_duplicate_pk={skipped_dup}, skipped_null={skipped_null}"
    )
    return rows


def prepare_reviews(all_reviews, sampled_order_ids):
    """Filter reviews to sampled orders; PK is composite (review_id, order_id)."""
    seen_pks = set()
    rows = []
    skipped_sample = 0
    skipped_dup = 0
    skipped_null = 0

    for row in all_reviews:
        review_id = to_str_or_none(row.get("review_id"))
        order_id = to_str_or_none(row.get("order_id"))
        score = to_int_or_none(row.get("review_score"))
        created_at = to_str_or_none(row.get("review_creation_date"))

        if not (review_id and order_id and created_at) or score is None:
            skipped_null += 1
            continue
        if order_id not in sampled_order_ids:
            skipped_sample += 1
            continue
        pk = (review_id, order_id)
        if pk in seen_pks:
            skipped_dup += 1
            continue

        seen_pks.add(pk)
        rows.append((
            review_id,
            order_id,
            score,
            to_str_or_none(row.get("review_comment_title")),
            to_str_or_none(row.get("review_comment_message")),
            created_at,
            to_str_or_none(row.get("review_answer_timestamp")),
        ))

    print(
        f"  [reviews CSV] kept={len(rows)}, "
        f"skipped_not_in_sample={skipped_sample}, skipped_duplicate_pk={skipped_dup}, skipped_null={skipped_null}"
    )
    return rows


def print_table_counts(cursor):
    """Query live row counts directly from MySQL for all normalized tables."""
    tables = [
        "categories",
        "customers",
        "sellers",
        "products",
        "orders",
        "order_items",
        "payments",
        "reviews",
        "shipping_sustainability",
    ]
    print("\nLive MySQL row counts:")
    for table in tables:
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        count = cursor.fetchone()[0]
        print(f"  {table:<25} {count:>8}")


def main():
    print(f"Starting Olist data load (SAMPLE_ORDERS={SAMPLE_ORDERS})...")
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        print(f"Running schema DDL: {SCHEMA_SQL_PATH}")
        run_sql_file(cursor, SCHEMA_SQL_PATH)
        conn.commit()

        print("\nReading and filtering CSV files from /data...")
        order_rows, sampled_order_ids, sampled_customer_ids = collect_sampled_orders(
            read_csv_rows("olist_orders_dataset.csv")
        )
        item_rows, sampled_product_ids, sampled_seller_ids = prepare_order_items(
            read_csv_rows("olist_order_items_dataset.csv"), sampled_order_ids
        )
        customer_rows = prepare_customers(
            read_csv_rows("olist_customers_dataset.csv"), sampled_customer_ids
        )
        seller_rows = prepare_sellers(
            read_csv_rows("olist_sellers_dataset.csv"), sampled_seller_ids
        )
        product_rows, used_categories = prepare_products(
            read_csv_rows("olist_products_dataset.csv"), sampled_product_ids
        )
        category_rows = prepare_categories(
            read_csv_rows("product_category_name_translation.csv"), used_categories
        )
        payment_rows = prepare_payments(
            read_csv_rows("olist_order_payments_dataset.csv"), sampled_order_ids
        )
        review_rows = prepare_reviews(
            read_csv_rows("olist_order_reviews_dataset.csv"), sampled_order_ids
        )

        print("\nInserting batches into MySQL in FK dependency order...")
        batch_insert(
            cursor, conn,
            "INSERT IGNORE INTO categories (product_category_name, product_category_name_english) VALUES (%s, %s)",
            category_rows, "categories"
        )
        batch_insert(
            cursor, conn,
            """INSERT IGNORE INTO customers
               (customer_id, customer_unique_id, customer_zip_code_prefix, customer_city, customer_state)
               VALUES (%s, %s, %s, %s, %s)""",
            customer_rows, "customers"
        )
        batch_insert(
            cursor, conn,
            """INSERT IGNORE INTO sellers
               (seller_id, seller_zip_code_prefix, seller_city, seller_state)
               VALUES (%s, %s, %s, %s)""",
            seller_rows, "sellers"
        )
        batch_insert(
            cursor, conn,
            """INSERT IGNORE INTO products
               (product_id, product_category_name, product_name_length, product_description_length,
                product_photos_qty, product_weight_g, product_length_cm, product_height_cm, product_width_cm)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            product_rows, "products"
        )
        batch_insert(
            cursor, conn,
            """INSERT IGNORE INTO orders
               (order_id, customer_id, order_status, order_purchase_timestamp, order_approved_at,
                order_delivered_carrier_date, order_delivered_customer_date, order_estimated_delivery_date)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            order_rows, "orders"
        )
        batch_insert(
            cursor, conn,
            """INSERT IGNORE INTO order_items
               (order_id, order_item_id, product_id, seller_id, shipping_limit_date, price, freight_value)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            item_rows, "order_items"
        )
        batch_insert(
            cursor, conn,
            """INSERT IGNORE INTO payments
               (order_id, payment_sequential, payment_type, payment_installments, payment_value)
               VALUES (%s, %s, %s, %s, %s)""",
            payment_rows, "payments"
        )
        batch_insert(
            cursor, conn,
            """INSERT IGNORE INTO reviews
               (review_id, order_id, review_score, review_comment_title, review_comment_message,
                review_creation_date, review_answer_timestamp)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            review_rows, "reviews"
        )

        print_table_counts(cursor)
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    main()
