"""Transactional payment processing and status state machine."""
from __future__ import annotations

import logging
from datetime import datetime

from app.database.connection import DatabaseManager
from app.database.repositories import InvoiceRepository, PaymentRepository
from app.models import Invoice, Payment
from app.utils.currency import format_inr
from app.utils.validation import (
    ValidationError,
    optional_text,
    validate_iso_datetime,
    validate_payment_amount_paise,
    validate_payment_method,
)

logger = logging.getLogger("billing_system.payments")


class PaymentService:
    def __init__(
        self,
        db: DatabaseManager,
        payment_repo: PaymentRepository | None = None,
        invoice_repo: InvoiceRepository | None = None,
    ) -> None:
        self.db = db
        self.payment_repo = payment_repo or PaymentRepository()
        self.invoice_repo = invoice_repo or InvoiceRepository()

    def list_payments(
        self,
        search: str = "",
        method_filter: str = "All",
        invoice_id: int | None = None,
        date_from: str = "",
        date_to: str = "",
        limit: int | None = None,
    ) -> list[Payment]:
        with self.db.read_only() as conn:
            return self.payment_repo.list_all(
                conn,
                search=search,
                method_filter=method_filter,
                invoice_id=invoice_id,
                date_from=date_from,
                date_to=date_to,
                limit=limit,
            )

    def record_payment(
        self,
        invoice_id: int,
        amount: object,
        method: str,
        payment_date: str | None = None,
        reference: str = "",
        notes: str = "",
        allow_duplicate_exact: bool = False,
    ) -> tuple[Payment, Invoice]:
        if not isinstance(invoice_id, int) or isinstance(invoice_id, bool) or invoice_id <= 0:
            raise ValidationError("Please select a valid invoice.")

        amount_paise = validate_payment_amount_paise(amount)
        clean_method = validate_payment_method(method)
        clean_ref = optional_text(reference, "Payment reference", max_length=100)
        clean_notes = optional_text(notes, "Notes", max_length=300)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        clean_date = validate_iso_datetime(payment_date, "Payment date") if payment_date else now

        with self.db.transaction() as conn:
            invoice = self.invoice_repo.get_by_id(conn, invoice_id)
            if not invoice:
                raise ValidationError(f"Invoice #{invoice_id} does not exist.")

            outstanding = invoice.balance_paise
            if outstanding <= 0:
                raise ValidationError(f"Invoice {invoice.invoice_number} is already fully paid.")

            if amount_paise > outstanding:
                raise ValidationError(
                    f"Payment of {format_inr(amount_paise)} exceeds the outstanding balance of "
                    f"{format_inr(outstanding)} for {invoice.invoice_number}."
                )

            if not allow_duplicate_exact and self.payment_repo.find_recent_duplicate(
                conn,
                invoice_id=invoice_id,
                amount_paise=amount_paise,
                method=clean_method,
                reference=clean_ref,
                payment_date=clean_date,
            ):
                raise ValidationError(
                    "Duplicate payment detected for this invoice (matching reference or identical payment timestamp/amount/method)."
                )

            payment_id = self.payment_repo.create(
                conn,
                invoice_id=invoice_id,
                amount_paise=amount_paise,
                payment_date=clean_date,
                method=clean_method,
                reference=clean_ref,
                notes=clean_notes,
                now=now,
            )
            updated_invoice = self.invoice_repo.recalculate_payment_state(conn, invoice_id, now=now)
            payments = self.payment_repo.list_all(conn, invoice_id=invoice_id)
            created_payment = next((p for p in payments if p.id == payment_id), None)
            assert created_payment is not None

        logger.info(
            "Recorded payment id=%s invoice_id=%s amount_paise=%s new_status=%s",
            payment_id,
            invoice_id,
            amount_paise,
            updated_invoice.status,
        )
        return created_payment, updated_invoice
