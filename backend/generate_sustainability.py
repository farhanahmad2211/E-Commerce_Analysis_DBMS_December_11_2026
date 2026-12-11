"""
Stage 2: Populate shipping_sustainability with SIMULATED / SYNTHETIC data.

NOTE: The public Olist Brazilian E-Commerce dataset does NOT include real
packaging materials, shipping modes, or carbon emissions. This script generates
reproducible synthetic values per order so the app can demonstrate societal and
sustainability analytics.

Formula for est_co2_kg:
    est_co2_kg = BASE_CO2_BY_MODE[shipping_mode] + (0.04 * total_order_freight_brl)
where:
    - local:    0.60 kg base CO2 (short-haul / neighborhood courier)
    - standard: 1.80 kg base CO2 (consolidated ground trucking)
    - express:  4.20 kg base CO2 (priority / air-assisted fast shipping)
    - freight factor: 0.04 kg CO2 per BRL of order freight_value

Usage:
    python backend/generate_sustainability.py
"""

import os
import random
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv

BATCH_SIZE = 2000
RANDOM_SEED = 42

# Base CO2 emissions (kg) by shipping_mode (SIMULATED constants)
BASE_CO2_BY_MODE = {
    "local": 0.60,
    "standard": 1.80,
    "express": 4.20,
}
FREIGHT_CO2_PER_BRL = 0.04

PACKAGING_CHOICES = ["plastic", "recycled", "minimal"]
PACKAGING_WEIGHTS = [0.45, 0.35, 0.20]

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def get_db_connection():
    """Load database credentials from .env and return a MySQL connection."""
    load_dotenv(PROJECT_ROOT / ".env")
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "ecommerce_db"),
        charset="utf8mb4",
    )


def choose_shipping_mode(rng, total_freight):
    """
    Pick a simulated shipping_mode weighted by the order's total freight_value.
    Lower-freight orders lean toward local/standard; higher-freight lean express.
    """
    if total_freight < 15.0:
        return rng.choices(["local", "standard", "express"], weights=[0.55, 0.35, 0.10], k=1)[0]
    if total_freight < 35.0:
        return rng.choices(["local", "standard", "express"], weights=[0.15, 0.65, 0.20], k=1)[0]
    return rng.choices(["local", "standard", "express"], weights=[0.05, 0.45, 0.50], k=1)[0]


def estimate_co2_kg(shipping_mode, total_freight):
    """Calculate simulated CO2 emissions (kg) from shipping_mode and freight_value."""
    base_co2 = BASE_CO2_BY_MODE[shipping_mode]
    return round(base_co2 + (FREIGHT_CO2_PER_BRL * float(total_freight)), 3)


def main():
    print("Generating SIMULATED shipping_sustainability rows...")
    rng = random.Random(RANDOM_SEED)
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # Fetch only orders that do not yet have a shipping_sustainability record
        query = """
            SELECT o.order_id, COALESCE(SUM(oi.freight_value), 0) AS total_freight
            FROM orders o
            LEFT JOIN order_items oi ON o.order_id = oi.order_id
            LEFT JOIN shipping_sustainability ss ON o.order_id = ss.order_id
            WHERE ss.order_id IS NULL
            GROUP BY o.order_id
            ORDER BY o.order_id
        """
        cursor.execute(query)
        pending_orders = cursor.fetchall()

        if not pending_orders:
            print("All orders already have shipping_sustainability rows. Nothing to insert.")
            return

        rows_to_insert = []
        for order_id, total_freight in pending_orders:
            packaging = rng.choices(PACKAGING_CHOICES, weights=PACKAGING_WEIGHTS, k=1)[0]
            mode = choose_shipping_mode(rng, float(total_freight))
            co2_kg = estimate_co2_kg(mode, total_freight)
            rows_to_insert.append((order_id, packaging, mode, co2_kg))

        insert_sql = """
            INSERT IGNORE INTO shipping_sustainability
                (order_id, packaging_type, shipping_mode, est_co2_kg)
            VALUES (%s, %s, %s, %s)
        """
        inserted = 0
        for start in range(0, len(rows_to_insert), BATCH_SIZE):
            chunk = rows_to_insert[start : start + BATCH_SIZE]
            cursor.executemany(insert_sql, chunk)
            inserted += max(cursor.rowcount, 0)
        conn.commit()

        print(f"Inserted {inserted} simulated shipping_sustainability rows.")

        # Print quick summary breakdown from SQL
        cursor.execute("""
            SELECT shipping_mode, packaging_type, COUNT(*) AS orders_cnt, ROUND(AVG(est_co2_kg), 3) AS avg_co2_kg
            FROM shipping_sustainability
            GROUP BY shipping_mode, packaging_type
            ORDER BY shipping_mode, packaging_type
        """)
        print("\nSimulated breakdown (from MySQL):")
        for mode, pkg, cnt, avg_co2 in cursor.fetchall():
            print(f"  mode={mode:<10} packaging={pkg:<10} count={cnt:<7} avg_co2_kg={avg_co2}")
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    main()
