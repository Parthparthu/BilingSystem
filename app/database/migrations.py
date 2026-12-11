"""Database schema definition, version detection, backup, and safe v1 -> v2 migration."""
from __future__ import annotations

import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from app.database.connection import DatabaseManager
from app.models import PAYMENT_METHODS
from app.utils.currency import rupees_to_paise

logger = logging.getLogger("billing_system.migrations")

CURRENT_SCHEMA_VERSION = 2

DEFAULT_SETTINGS = {
    "business_name": "",
    "business_address": "",
    "business_phone": "",
    "business_email": "",
    "business_gstin": "",
    "payment_instructions": "",
    "invoice_prefix": "INV-",
    "default_tax_rate_percent": "18.00",
    "default_tax_mode": "CGST_SGST",
    "default_due_days": "15",
}


class MigrationError(RuntimeError):
    """Raised when schema migration or integrity verification fails."""


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _normalize_legacy_datetime(raw: str | None) -> tuple[str, str]:
    cleaned = (raw or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt.strftime("%Y-%m-%d %H:%M:%S"), (dt.date() + timedelta(days=15)).isoformat()
        except ValueError:
            continue
    now = datetime.now()
    return now.strftime("%Y-%m-%d %H:%M:%S"), (now.date() + timedelta(days=15)).isoformat()


def _normalize_legacy_method(raw: str | None) -> tuple[str, str]:
    cleaned = (raw or "").strip()
    by_lower = {m.lower(): m for m in PAYMENT_METHODS}
    if cleaned.lower() in by_lower:
        return by_lower[cleaned.lower()], ""
    note = f"Legacy payment method: {cleaned}" if cleaned else "Legacy payment method unspecified"
    return "Cash", note


def _create_v2_tables(conn: sqlite3.Connection, suffix: str = "") -> None:
    cust_t = f"customers{suffix}"
    prod_t = f"products{suffix}"
    inv_t = f"invoices{suffix}"
    item_t = f"invoice_items{suffix}"
    pay_t = f"payments{suffix}"

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL,
            description TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS app_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {cust_t} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            contact TEXT NOT NULL,
            email TEXT NOT NULL DEFAULT '',
            address TEXT NOT NULL DEFAULT '',
            gstin TEXT NOT NULL DEFAULT '',
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {prod_t} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sku TEXT NOT NULL DEFAULT '',
            name TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'General',
            hsn_sac TEXT NOT NULL DEFAULT '',
            price_paise INTEGER NOT NULL CHECK (price_paise >= 0),
            tax_rate_bps INTEGER NOT NULL DEFAULT 1800 CHECK (tax_rate_bps >= 0 AND tax_rate_bps <= 10000),
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {inv_t} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_number TEXT NOT NULL UNIQUE,
            customer_id INTEGER NOT NULL REFERENCES {cust_t}(id) ON DELETE RESTRICT,
            customer_name_snapshot TEXT NOT NULL,
            customer_contact_snapshot TEXT NOT NULL,
            customer_email_snapshot TEXT NOT NULL DEFAULT '',
            customer_address_snapshot TEXT NOT NULL DEFAULT '',
            customer_gstin_snapshot TEXT NOT NULL DEFAULT '',
            issue_date TEXT NOT NULL,
            due_date TEXT NOT NULL,
            tax_mode TEXT NOT NULL DEFAULT 'CGST_SGST' CHECK (tax_mode IN ('CGST_SGST', 'IGST', 'NONE')),
            subtotal_paise INTEGER NOT NULL CHECK (subtotal_paise >= 0),
            discount_paise INTEGER NOT NULL DEFAULT 0 CHECK (discount_paise >= 0),
            taxable_paise INTEGER NOT NULL CHECK (taxable_paise >= 0),
            cgst_paise INTEGER NOT NULL DEFAULT 0 CHECK (cgst_paise >= 0),
            sgst_paise INTEGER NOT NULL DEFAULT 0 CHECK (sgst_paise >= 0),
            igst_paise INTEGER NOT NULL DEFAULT 0 CHECK (igst_paise >= 0),
            tax_total_paise INTEGER NOT NULL DEFAULT 0 CHECK (tax_total_paise >= 0),
            total_paise INTEGER NOT NULL CHECK (total_paise >= 0),
            paid_paise INTEGER NOT NULL DEFAULT 0 CHECK (paid_paise >= 0),
            status TEXT NOT NULL CHECK (status IN ('Unpaid', 'Partially Paid', 'Paid')),
            notes TEXT NOT NULL DEFAULT '',
            pdf_path TEXT NOT NULL DEFAULT '',
            is_legacy INTEGER NOT NULL DEFAULT 0 CHECK (is_legacy IN (0, 1)),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {item_t} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_id INTEGER NOT NULL REFERENCES {inv_t}(id) ON DELETE CASCADE,
            product_id INTEGER REFERENCES {prod_t}(id) ON DELETE RESTRICT,
            product_name_snapshot TEXT NOT NULL,
            product_category_snapshot TEXT NOT NULL DEFAULT '',
            hsn_sac_snapshot TEXT NOT NULL DEFAULT '',
            quantity INTEGER NOT NULL CHECK (quantity > 0),
            unit_price_paise INTEGER NOT NULL CHECK (unit_price_paise >= 0),
            tax_rate_bps INTEGER NOT NULL DEFAULT 0 CHECK (tax_rate_bps >= 0 AND tax_rate_bps <= 10000),
            line_subtotal_paise INTEGER NOT NULL CHECK (line_subtotal_paise >= 0),
            line_tax_paise INTEGER NOT NULL CHECK (line_tax_paise >= 0),
            line_total_paise INTEGER NOT NULL CHECK (line_total_paise >= 0)
        )
        """
    )
    conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {pay_t} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_id INTEGER NOT NULL REFERENCES {inv_t}(id) ON DELETE RESTRICT,
            amount_paise INTEGER NOT NULL CHECK (amount_paise > 0),
            payment_date TEXT NOT NULL,
            method TEXT NOT NULL CHECK (method IN ('Cash', 'UPI', 'Card', 'Bank Transfer', 'Cheque')),
            reference TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
        """
    )


def _create_indexes(conn: sqlite3.Connection) -> None:
    statements = [
        "CREATE INDEX IF NOT EXISTS idx_customers_name ON customers(name)",
        "CREATE INDEX IF NOT EXISTS idx_customers_contact ON customers(contact)",
        "CREATE INDEX IF NOT EXISTS idx_customers_active ON customers(is_active)",
        "CREATE INDEX IF NOT EXISTS idx_products_name ON products(name)",
        "CREATE INDEX IF NOT EXISTS idx_products_category ON products(category)",
        "CREATE INDEX IF NOT EXISTS idx_products_active ON products(is_active)",
        "CREATE INDEX IF NOT EXISTS idx_invoices_customer ON invoices(customer_id)",
        "CREATE INDEX IF NOT EXISTS idx_invoices_status ON invoices(status)",
        "CREATE INDEX IF NOT EXISTS idx_invoices_issue_date ON invoices(issue_date)",
        "CREATE INDEX IF NOT EXISTS idx_invoices_due_date ON invoices(due_date)",
        "CREATE INDEX IF NOT EXISTS idx_invoice_items_invoice ON invoice_items(invoice_id)",
        "CREATE INDEX IF NOT EXISTS idx_invoice_items_product ON invoice_items(product_id)",
        "CREATE INDEX IF NOT EXISTS idx_payments_invoice ON payments(invoice_id)",
        "CREATE INDEX IF NOT EXISTS idx_payments_date ON payments(payment_date)",
        "CREATE INDEX IF NOT EXISTS idx_payments_method ON payments(method)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_payments_unique_ref ON payments(invoice_id, reference) WHERE reference != ''",
    ]
    for stmt in statements:
        conn.execute(stmt)


def _seed_default_settings(conn: sqlite3.Connection) -> None:
    now = _now_str()
    for key, value in DEFAULT_SETTINGS.items():
        conn.execute(
            "INSERT OR IGNORE INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)",
            (key, value, now),
        )


def _table_names_lower(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    return {row[0].lower() for row in rows}


def _verify_integrity(conn: sqlite3.Connection) -> None:
    fk_issues = conn.execute("PRAGMA foreign_key_check;").fetchall()
    if fk_issues:
        raise MigrationError(f"Foreign key check failed after migration: {len(fk_issues)} violation(s).")
    integrity = conn.execute("PRAGMA integrity_check;").fetchone()
    if not integrity or integrity[0].lower() != "ok":
        raise MigrationError(f"SQLite integrity_check failed: {integrity}")


def _migrate_v1_to_v2(db: DatabaseManager, backups_dir: Path | None) -> None:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if backups_dir is not None and db.db_path.exists():
        backup_path = backups_dir / f"pre_migration_v1_{timestamp}.db"
        db.backup_to(backup_path)
        logger.info("Created pre-migration backup at %s", backup_path)

    conn = db.connect()
    try:
        # Clean up any leftover temp v2 tables from a previously aborted attempt.
        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.execute("BEGIN IMMEDIATE;")

        for stale in ("payments_v2", "invoice_items_v2", "invoices_v2", "products_v2", "customers_v2"):
            conn.execute(f"DROP TABLE IF EXISTS {stale}")

        legacy_cust_count = conn.execute("SELECT COUNT(*) FROM Customers").fetchone()[0]
        legacy_prod_count = conn.execute("SELECT COUNT(*) FROM Products").fetchone()[0]
        legacy_bill_count = conn.execute("SELECT COUNT(*) FROM Bills").fetchone()[0]
        legacy_pay_count = conn.execute("SELECT COUNT(*) FROM Payments").fetchone()[0]

        _create_v2_tables(conn, suffix="_v2")
        now = _now_str()

        # 1. Migrate Customers
        customers = conn.execute("SELECT id, name, contact, email FROM Customers ORDER BY id").fetchall()
        cust_map: dict[int, tuple[str, str, str]] = {}
        for row in customers:
            cid = int(row["id"])
            name = (row["name"] or "Unknown Customer").strip() or "Unknown Customer"
            contact = (row["contact"] or "").strip()
            email = (row["email"] or "").strip()
            cust_map[cid] = (name, contact, email)
            conn.execute(
                """
                INSERT INTO customers_v2 (id, name, contact, email, address, gstin, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, '', '', 1, ?, ?)
                """,
                (cid, name, contact, email, now, now),
            )

        # 2. Migrate Products
        products = conn.execute("SELECT id, name, price, category FROM Products ORDER BY id").fetchall()
        for row in products:
            pid = int(row["id"])
            name = (row["name"] or "Unnamed Product").strip() or "Unnamed Product"
            price_paise = max(0, rupees_to_paise(row["price"] if row["price"] is not None else 0))
            category = (row["category"] or "General").strip() or "General"
            conn.execute(
                """
                INSERT INTO products_v2 (id, sku, name, category, hsn_sac, price_paise, tax_rate_bps, is_active, created_at, updated_at)
                VALUES (?, '', ?, ?, '', ?, 1800, 1, ?, ?)
                """,
                (pid, name, category, price_paise, now, now),
            )

        # Compute actual paid amounts from Payments per bill_id
        legacy_payments = conn.execute(
            "SELECT payment_id, bill_id, amount, payment_date, method FROM Payments ORDER BY payment_id"
        ).fetchall()
        paid_by_bill: dict[int, int] = {}
        valid_bill_ids = {
            int(r["bill_id"])
            for r in conn.execute("SELECT bill_id FROM Bills").fetchall()
        }
        for prow in legacy_payments:
            bid = int(prow["bill_id"])
            amt_paise = rupees_to_paise(prow["amount"] if prow["amount"] is not None else 0)
            if amt_paise > 0 and bid in valid_bill_ids:
                paid_by_bill[bid] = paid_by_bill.get(bid, 0) + amt_paise

        # 3. Migrate Bills -> invoices_v2
        bills = conn.execute(
            "SELECT bill_id, customer_id, date, total_amount, status FROM Bills ORDER BY bill_id"
        ).fetchall()
        for brow in bills:
            bid = int(brow["bill_id"])
            cid = int(brow["customer_id"])
            if cid not in cust_map:
                raise MigrationError(f"Legacy bill #{bid} references nonexistent customer_id {cid}.")
            cname, ccontact, cemail = cust_map[cid]
            issue_date, due_date = _normalize_legacy_datetime(brow["date"])
            total_paise = max(0, rupees_to_paise(brow["total_amount"] if brow["total_amount"] is not None else 0))
            paid_paise = paid_by_bill.get(bid, 0)

            if paid_paise >= total_paise and (total_paise > 0 or paid_paise > 0):
                derived_status = "Paid"
            elif paid_paise > 0:
                derived_status = "Partially Paid"
            else:
                derived_status = "Unpaid"

            conn.execute(
                """
                INSERT INTO invoices_v2 (
                    id, invoice_number, customer_id,
                    customer_name_snapshot, customer_contact_snapshot, customer_email_snapshot,
                    customer_address_snapshot, customer_gstin_snapshot,
                    issue_date, due_date, tax_mode,
                    subtotal_paise, discount_paise, taxable_paise,
                    cgst_paise, sgst_paise, igst_paise, tax_total_paise,
                    total_paise, paid_paise, status, notes, pdf_path, is_legacy,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, '', '', ?, ?, 'NONE', ?, 0, ?, 0, 0, 0, 0, ?, ?, ?, ?, '', 1, ?, ?)
                """,
                (
                    bid,
                    f"INV-{bid:04d}",
                    cid,
                    cname,
                    ccontact,
                    cemail,
                    issue_date,
                    due_date,
                    total_paise,
                    total_paise,
                    total_paise,
                    paid_paise,
                    derived_status,
                    "Migrated from v1 Bills record (pre-v2 itemized lines not recorded).",
                    issue_date,
                    now,
                ),
            )

        # 4. Migrate Payments -> payments_v2
        for prow in legacy_payments:
            pid = int(prow["payment_id"])
            bid = int(prow["bill_id"])
            if bid not in valid_bill_ids:
                raise MigrationError(f"Legacy payment #{pid} references nonexistent bill_id {bid}.")
            amt_paise = rupees_to_paise(prow["amount"] if prow["amount"] is not None else 0)
            if amt_paise <= 0:
                raise MigrationError(f"Legacy payment #{pid} has non-positive amount {prow['amount']}.")
            pdate, _ = _normalize_legacy_datetime(prow["payment_date"])
            method, note = _normalize_legacy_method(prow["method"])
            conn.execute(
                """
                INSERT INTO payments_v2 (id, invoice_id, amount_paise, payment_date, method, reference, notes, created_at)
                VALUES (?, ?, ?, ?, ?, '', ?, ?)
                """,
                (pid, bid, amt_paise, pdate, method, note, pdate),
            )

        # Verify counts before swapping tables
        assert_counts = [
            ("customers", legacy_cust_count, conn.execute("SELECT COUNT(*) FROM customers_v2").fetchone()[0]),
            ("products", legacy_prod_count, conn.execute("SELECT COUNT(*) FROM products_v2").fetchone()[0]),
            ("invoices", legacy_bill_count, conn.execute("SELECT COUNT(*) FROM invoices_v2").fetchone()[0]),
            ("payments", legacy_pay_count, conn.execute("SELECT COUNT(*) FROM payments_v2").fetchone()[0]),
        ]
        for label, before_cnt, after_cnt in assert_counts:
            if before_cnt != after_cnt:
                raise MigrationError(f"Row count mismatch migrating {label}: {before_cnt} != {after_cnt}")

        # Drop old v1 tables and rename *_v2 -> canonical names
        conn.execute("DROP TABLE Payments")
        conn.execute("DROP TABLE Bills")
        conn.execute("DROP TABLE Products")
        conn.execute("DROP TABLE Customers")

        conn.execute("ALTER TABLE customers_v2 RENAME TO customers")
        conn.execute("ALTER TABLE products_v2 RENAME TO products")
        conn.execute("ALTER TABLE invoices_v2 RENAME TO invoices")
        conn.execute("ALTER TABLE invoice_items_v2 RENAME TO invoice_items")
        conn.execute("ALTER TABLE payments_v2 RENAME TO payments")

        _create_indexes(conn)
        _seed_default_settings(conn)
        conn.execute(
            "INSERT INTO schema_migrations (version, applied_at, description) VALUES (?, ?, ?)",
            (CURRENT_SCHEMA_VERSION, now, "Migrated legacy v1 schema (Customers/Products/Bills/Payments) to v2"),
        )
        conn.commit()
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()

    with db.read_only() as verify_conn:
        _verify_integrity(verify_conn)
    logger.info("Successfully migrated legacy v1 database to schema v%s", CURRENT_SCHEMA_VERSION)


def ensure_migrated(db: DatabaseManager, backups_dir: Path | None = None) -> int:
    """Inspect schema version and initialize or migrate safely."""
    with db.read_only() as conn:
        tables = _table_names_lower(conn)

    if not tables:
        with db.transaction() as conn:
            _create_v2_tables(conn)
            _create_indexes(conn)
            _seed_default_settings(conn)
            conn.execute(
                "INSERT INTO schema_migrations (version, applied_at, description) VALUES (?, ?, ?)",
                (CURRENT_SCHEMA_VERSION, _now_str(), "Initial v2 schema"),
            )
            _verify_integrity(conn)
        return CURRENT_SCHEMA_VERSION

    if "schema_migrations" in tables:
        with db.read_only() as conn:
            row = conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
            version = int(row[0]) if row and row[0] is not None else 0
            if version >= CURRENT_SCHEMA_VERSION:
                _seed_default_settings_in_tx(db)
                return version
            raise MigrationError(f"Unsupported intermediate schema version {version}.")

    if {"customers", "products", "bills", "payments"}.issubset(tables):
        _migrate_v1_to_v2(db, backups_dir=backups_dir)
        return CURRENT_SCHEMA_VERSION

    raise MigrationError(f"Unrecognized database schema tables: {sorted(tables)}")


def _seed_default_settings_in_tx(db: DatabaseManager) -> None:
    with db.transaction() as conn:
        _seed_default_settings(conn)
