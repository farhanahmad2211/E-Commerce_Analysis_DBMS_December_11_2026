"""
Stage 3: Database connection and SQL execution helpers.

Reads MySQL 8 credentials exclusively from the root-level .env file and
provides parameterized query execution with JSON-safe value conversion.
"""

from datetime import date, datetime
from decimal import Decimal
import os
from pathlib import Path
import time

import mysql.connector
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
VIEWS_SQL_PATH = PROJECT_ROOT / "sql" / "05_views.sql"


def get_connection():
    """Load credentials from root .env and return a new MySQL connection."""
    load_dotenv(PROJECT_ROOT / ".env")
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "ecommerce_db"),
        charset="utf8mb4",
    )


def ensure_views():
    """
    Create or replace database views defined in /sql/05_views.sql.
    Uses CREATE OR REPLACE VIEW so existing tables and data are never modified.
    """
    if not VIEWS_SQL_PATH.exists():
        return

    raw_sql = VIEWS_SQL_PATH.read_text(encoding="utf-8")
    cleaned_lines = [
        line for line in raw_sql.splitlines() if not line.lstrip().startswith("--")
    ]
    statements = [s.strip() for s in "\n".join(cleaned_lines).split(";") if s.strip()]

    conn = get_connection()
    cursor = conn.cursor()
    try:
        for stmt in statements:
            cursor.execute(stmt)
        conn.commit()
    finally:
        cursor.close()
        conn.close()


def ensure_stage4_migrations():
    """
    Apply Stage 4 non-destructive schema migration if not yet present:
    adds products.current_price (nullable) so catalog prices can be updated
    without altering historical order_items.price records.
    """
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            SELECT COUNT(*)
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'products'
              AND COLUMN_NAME = 'current_price'
            """
        )
        exists = cursor.fetchone()[0] > 0
        if not exists:
            cursor.execute(
                """
                ALTER TABLE products
                    ADD COLUMN current_price DECIMAL(10,2) NULL AFTER product_width_cm,
                    ADD CONSTRAINT chk_products_current_price CHECK (
                        current_price IS NULL OR current_price >= 0
                    )
                """
            )
            conn.commit()
    finally:
        cursor.close()
        conn.close()


def format_mysql_error(exc):
    """Translate MySQL error codes into clear, user-friendly constraint messages."""
    errno = getattr(exc, "errno", None)
    raw = str(exc)
    if errno == 1062:
        return f"Duplicate value violates a UNIQUE or PRIMARY KEY constraint: {raw}"
    if errno == 1451:
        return (
            "Blocked by FOREIGN KEY constraint (ON DELETE RESTRICT): "
            "this record is referenced by existing orders or order_items."
        )
    if errno == 1452:
        return f"Referenced parent record does not exist (FOREIGN KEY constraint): {raw}"
    if errno == 1048:
        return f"A required field was missing (NOT NULL constraint): {raw}"
    if errno == 3819:
        return f"Value failed a database CHECK constraint: {raw}"
    if errno in (1264, 1406):
        return f"Input value is out of range or exceeds column length: {raw}"
    return f"Database error ({errno}): {raw}"


def serialize_value(value):
    """Convert MySQL driver types (Decimal, datetime, date) into JSON-safe values."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d %H:%M:%S") if isinstance(value, datetime) else value.isoformat()
    return value


def execute_select(sql, params=None):
    """
    Run a parameterized SELECT query and return columns, serialized rows,
    row_count, and runtime_ms.
    """
    bound_params = tuple(params) if params else ()
    conn = get_connection()
    cursor = conn.cursor()
    try:
        start = time.perf_counter()
        cursor.execute(sql, bound_params)
        raw_rows = cursor.fetchall()
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

        columns = [desc[0] for desc in cursor.description] if cursor.description else []
        rows = [[serialize_value(cell) for cell in row] for row in raw_rows]
        return {
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "runtime_ms": elapsed_ms,
        }
    finally:
        cursor.close()
        conn.close()


def test_db_health():
    """Run a live connection check and return basic table counts from MySQL."""
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT 1")
        cursor.fetchone()

        counts_sql = """
            SELECT
                (SELECT COUNT(*) FROM orders)    AS orders,
                (SELECT COUNT(*) FROM customers) AS customers,
                (SELECT COUNT(*) FROM products)  AS products,
                (SELECT COUNT(*) FROM sellers)   AS sellers
        """
        cursor.execute(counts_sql)
        row = cursor.fetchone()
        return {
            "connected": True,
            "database": conn.database,
            "counts": {
                "orders": int(row[0]),
                "customers": int(row[1]),
                "products": int(row[2]),
                "sellers": int(row[3]),
            },
        }
    finally:
        cursor.close()
        conn.close()
