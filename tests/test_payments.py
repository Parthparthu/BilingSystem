"""Tests for PaymentService transitions, partial payments, overpayment & duplicate guards."""
from __future__ import annotations

import pytest

from app.models import InvoiceItemInput
from app.utils.validation import ValidationError


def _create_sample_invoice(
    services: dict,
    unit_price: str = "1000.00",
    issue_date: str | None = None,
    due_date: str | None = None,
):
    cust = services["customers"].create_customer("Pay Customer", "9812345678")
    prod = services["products"].create_product("Item", unit_price, tax_rate_percent="0")
    assert cust.id and prod.id
    return services["invoices"].create_invoice(
        cust.id,
        [InvoiceItemInput(prod.id, 1)],
        tax_mode="NONE",
        issue_date=issue_date,
        due_date=due_date,
        generate_pdf=False,
    )


def test_partial_and_full_payment_transitions(services: dict) -> None:
    inv = _create_sample_invoice(services, "1000.00", due_date="2099-12-31")
    assert inv.id is not None
    assert inv.status == "Unpaid"
    assert inv.balance_paise == 100000

    # First partial payment
    p1, inv_after_1 = services["payments"].record_payment(inv.id, "400.00", "UPI", reference="UTR-1")
    assert p1.amount_paise == 40000
    assert inv_after_1.paid_paise == 40000
    assert inv_after_1.balance_paise == 60000
    assert inv_after_1.status == "Partially Paid"
    assert inv_after_1.effective_status == "Partially Paid"

    # Second partial payment completing the balance
    _, inv_after_2 = services["payments"].record_payment(inv.id, "600.00", "Cash", reference="CASH-2")
    assert inv_after_2.paid_paise == 100000
    assert inv_after_2.balance_paise == 0
    assert inv_after_2.status == "Paid"
    assert inv_after_2.effective_status == "Paid"


def test_rejects_invalid_negative_zero_excess_and_duplicate_payments(services: dict) -> None:
    inv = _create_sample_invoice(services, "500.00", due_date="2099-12-31")
    assert inv.id is not None

    # Nonexistent invoice
    with pytest.raises(ValidationError):
        services["payments"].record_payment(99999, "100", "Cash")

    # Negative and zero payments
    for bad_amt in ("0", "-10", "abc"):
        with pytest.raises(ValidationError):
            services["payments"].record_payment(inv.id, bad_amt, "Cash")

    # Overpayment rejected
    with pytest.raises(ValidationError, match="exceeds the outstanding balance"):
        services["payments"].record_payment(inv.id, "500.01", "Cash")

    # Unsupported method rejected
    with pytest.raises(ValidationError):
        services["payments"].record_payment(inv.id, "100", "Crypto")

    # Duplicate reference prevented
    services["payments"].record_payment(inv.id, "200.00", "UPI", payment_date="2026-03-01 10:00:00", reference="DUP-REF-1")
    with pytest.raises(ValidationError, match="Duplicate payment"):
        services["payments"].record_payment(inv.id, "100.00", "UPI", payment_date="2026-03-01 10:05:00", reference="DUP-REF-1")

    # Invoice state must remain accurate (only the 200.00 payment persisted)
    reloaded = services["invoices"].get_invoice(inv.id)
    assert reloaded.paid_paise == 20000
    assert reloaded.balance_paise == 30000
    assert reloaded.status == "Partially Paid"


def test_overdue_effective_status_when_past_due_date(services: dict) -> None:
    inv = _create_sample_invoice(services, "500.00", issue_date="2019-12-15", due_date="2020-01-01")
    assert inv.id is not None
    assert inv.status == "Unpaid"
    assert inv.effective_status == "Overdue"

    # Full payment clears overdue -> Paid
    _, updated = services["payments"].record_payment(inv.id, "500.00", "Bank Transfer", reference="NEFT-1")
    assert updated.effective_status == "Paid"
