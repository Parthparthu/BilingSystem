"""Compatibility facade delegating payment recording to PaymentService."""
from __future__ import annotations

from pathlib import Path

from app.config import AppPaths
from app.database.connection import DatabaseManager
from app.database.migrations import ensure_migrated
from app.models import Invoice, Payment
from app.services.payment_service import PaymentService


def record_payment(
    bill_id: int,
    amount: object,
    method: str,
    db_path: str | Path | None = None,
) -> tuple[Payment, Invoice]:
    """Record a validated payment transactionally via PaymentService."""
    paths = AppPaths.resolve(db_path=db_path)
    db = DatabaseManager(paths.db_path)
    ensure_migrated(db, backups_dir=paths.backups_dir)
    return PaymentService(db).record_payment(invoice_id=bill_id, amount=amount, method=method)
