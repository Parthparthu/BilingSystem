"""Tests for SQLite FK enforcement, transactions, v1->v2 migration, and backup/restore."""
from __future__ import annotations

import hashlib
import shutil
import sqlite3
from pathlib import Path

import pytest

from app.config import PROJECT_ROOT
from app.database.connection import DatabaseManager
from app.database.migrations import CURRENT_SCHEMA_VERSION, ensure_migrated
from app.services.backup_service import BackupService, seed_demo_data
from app.services.customer_service import CustomerService
from app.services.invoice_service import InvoiceService
from app.services.payment_service import PaymentService


def test_foreign_key_enforcement_and_transaction_rollback(db: DatabaseManager) -> None:
    with db.read_only() as conn:
        fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        assert fk == 1

    with pytest.raises(sqlite3.IntegrityError):
        with db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO invoices (
                    invoice_number, customer_id, customer_name_snapshot, customer_contact_snapshot,
                    issue_date, due_date, tax_mode, subtotal_paise, discount_paise, taxable_paise,
                    cgst_paise, sgst_paise, igst_paise, tax_total_paise, total_paise, paid_paise,
                    status, notes, pdf_path, is_legacy, created_at, updated_at
                )
                VALUES ('INV-BAD', 999999, 'Ghost', '9999999999', '2026-01-01', '2026-01-15',
                        'NONE', 100, 0, 100, 0, 0, 0, 0, 100, 0, 'Unpaid', '', '', 0, '2026-01-01', '2026-01-01')
                """
            )


def test_migration_of_real_legacy_sample_db_copy_preserves_all_records(tmp_path: Path) -> None:
    source_legacy = PROJECT_ROOT / "sample_data.db"
    assert source_legacy.is_file(), "sample_data.db must exist untouched in project root"

    before_hash = hashlib.sha256(source_legacy.read_bytes()).hexdigest()

    # Work strictly on an isolated copy in tmp_path
    test_db_path = tmp_path / "copied_sample.db"
    backups_dir = tmp_path / "backups"
    shutil.copy2(source_legacy, test_db_path)

    db = DatabaseManager(test_db_path)
    version = ensure_migrated(db, backups_dir=backups_dir)
    assert version == CURRENT_SCHEMA_VERSION

    # Pre-migration backup must have been created
    backup_files = list(backups_dir.glob("pre_migration_v1_*.db"))
    assert len(backup_files) == 1

    # Verify all existing data preserved accurately
    customers = CustomerService(db).list_customers(active_filter="all")
    assert len(customers) == 9
    parth = next(c for c in customers if c.id == 4)
    assert parth.name == "Parth"
    assert parth.contact == "9871875800"

    invoices = InvoiceService(db, tmp_path / "invoices").list_invoices()
    assert len(invoices) == 4
    inv1 = next(i for i in invoices if i.id == 1)
    assert inv1.total_paise == 10891400
    assert inv1.paid_paise == 10891400
    assert inv1.status == "Paid"
    inv2 = next(i for i in invoices if i.id == 2)
    assert inv2.paid_paise == 0
    assert inv2.status == "Unpaid"

    payments = PaymentService(db).list_payments()
    assert len(payments) == 1
    assert payments[0].amount_paise == 10891400
    assert payments[0].method == "Cash"

    # Original sample_data.db was never modified
    after_hash = hashlib.sha256(source_legacy.read_bytes()).hexdigest()
    assert before_hash == after_hash


def test_backup_restore_and_idempotent_demo_seed(services: dict, tmp_path: Path) -> None:
    db = services["db"]
    c_added_1, p_added_1 = seed_demo_data(db)
    assert c_added_1 == 2
    assert p_added_1 == 4

    # Second call must not duplicate rows
    c_added_2, p_added_2 = seed_demo_data(db)
    assert c_added_2 == 0
    assert p_added_2 == 0

    backup_svc: BackupService = services["backup"]
    backup_file = backup_svc.create_backup(tmp_path / "manual_backup.db")
    assert backup_file.is_file()

    # Mutate database after backup
    services["customers"].create_customer("After Backup", "9899999999")
    assert len(services["customers"].list_customers()) == 3

    # Restore backup -> state reverts to 2 customers and creates pre-restore safety backup
    safety = backup_svc.restore_backup(backup_file)
    assert safety.is_file()
    assert len(services["customers"].list_customers()) == 2
