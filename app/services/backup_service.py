"""Database backup, restore, legacy sample_data.db bootstrap, and explicit demo seeding."""
from __future__ import annotations

import logging
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from app.config import AppPaths
from app.database.connection import DatabaseManager
from app.database.migrations import CURRENT_SCHEMA_VERSION, ensure_migrated

logger = logging.getLogger("billing_system.backup")


class BackupError(RuntimeError):
    """Raised when backup or restore validation fails."""


def bootstrap_database(paths: AppPaths) -> DatabaseManager:
    """Initialize app data directories, safely copy legacy sample_data.db on first run, and migrate."""
    paths.ensure_directories()

    if not paths.db_path.exists() and paths.legacy_sample_db.is_file():
        # Copy legacy sample_data.db without altering the original file.
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        archive_copy = paths.backups_dir / f"legacy_sample_data_{timestamp}.db"
        shutil.copy2(paths.legacy_sample_db, archive_copy)
        shutil.copy2(paths.legacy_sample_db, paths.db_path)
        logger.info("Copied legacy database %s to %s (original left untouched)", paths.legacy_sample_db, paths.db_path)

    db = DatabaseManager(paths.db_path)
    ensure_migrated(db, backups_dir=paths.backups_dir)
    return db


class BackupService:
    def __init__(self, db: DatabaseManager, backups_dir: Path) -> None:
        self.db = db
        self.backups_dir = Path(backups_dir)

    def create_backup(self, destination: Path | None = None) -> Path:
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        if destination is None:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = self.backups_dir / f"billing_backup_{stamp}.db"
        else:
            target = Path(destination).resolve()
        self.db.backup_to(target)
        logger.info("Created database backup at %s", target)
        return target

    def restore_backup(self, source_path: Path) -> Path:
        src = Path(source_path).resolve()
        if not src.is_file():
            raise BackupError(f"Backup file does not exist: {src}")
        if src == self.db.db_path.resolve():
            raise BackupError("Cannot restore a database onto itself.")

        # Validate the source backup before touching the live database.
        try:
            src_conn = sqlite3.connect(str(src))
            try:
                check = src_conn.execute("PRAGMA integrity_check;").fetchone()
                if not check or check[0].lower() != "ok":
                    raise BackupError("Selected backup file failed SQLite integrity verification.")
                tables = {
                    r[0].lower()
                    for r in src_conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                    ).fetchall()
                }
                is_v2 = "schema_migrations" in tables and {"customers", "products", "invoices", "payments"}.issubset(tables)
                is_v1 = {"customers", "products", "bills", "payments"}.issubset(tables)
                if not (is_v2 or is_v1):
                    raise BackupError("Selected file is not a valid Billing System database backup.")
            finally:
                src_conn.close()
        except sqlite3.DatabaseError as exc:
            raise BackupError(f"Selected file is not a valid SQLite database: {exc}") from exc

        safety_backup = self.create_backup(
            self.backups_dir / f"pre_restore_safety_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        )

        temp_restore = self.db.db_path.with_suffix(".restoring.db")
        shutil.copy2(src, temp_restore)
        try:
            temp_db = DatabaseManager(temp_restore)
            ensure_migrated(temp_db, backups_dir=self.backups_dir)
            # Copy safely into the active DB via SQLite online backup API
            temp_db.backup_to(self.db.db_path)
            version = ensure_migrated(self.db, backups_dir=self.backups_dir)
            if version < CURRENT_SCHEMA_VERSION:
                raise BackupError("Restored database failed version verification.")
        finally:
            if temp_restore.exists():
                try:
                    temp_restore.unlink()
                except OSError:
                    pass

        logger.info("Restored database from %s (safety backup at %s)", src, safety_backup)
        return safety_backup


def seed_demo_data(db: DatabaseManager) -> tuple[int, int]:
    """Explicit, idempotent demo data loader (never invoked automatically on launch)."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    demo_customers = [
        ("Raj Sharma", "9876543210", "raj@example.com", "MG Road, Bengaluru", ""),
        ("Ananya Verma", "9811223344", "ananya.verma@example.com", "Connaught Place, New Delhi", ""),
    ]
    demo_products = [
        ("ELEC-LAP-01", "Laptop", "Electronics", "8471", 4500000, 1800),
        ("ACC-MOU-01", "Mouse", "Accessories", "8471", 80000, 1800),
        ("ACC-KEY-01", "Mechanical Keyboard", "Accessories", "8471", 320000, 1800),
        ("SVC-SUP-01", "Annual Support Plan", "Services", "9983", 500000, 1800),
    ]

    inserted_customers = 0
    inserted_products = 0
    with db.transaction() as conn:
        for name, contact, email, address, gstin in demo_customers:
            exists = conn.execute(
                "SELECT 1 FROM customers WHERE name = ? AND contact = ?",
                (name, contact),
            ).fetchone()
            if not exists:
                conn.execute(
                    """
                    INSERT INTO customers (name, contact, email, address, gstin, is_active, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                    """,
                    (name, contact, email, address, gstin, now, now),
                )
                inserted_customers += 1

        for sku, name, category, hsn, price_paise, tax_bps in demo_products:
            exists = conn.execute(
                "SELECT 1 FROM products WHERE name = ? AND price_paise = ?",
                (name, price_paise),
            ).fetchone()
            if not exists:
                conn.execute(
                    """
                    INSERT INTO products (sku, name, category, hsn_sac, price_paise, tax_rate_bps, is_active, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
                    """,
                    (sku, name, category, hsn, price_paise, tax_bps, now, now),
                )
                inserted_products += 1

    return inserted_customers, inserted_products
