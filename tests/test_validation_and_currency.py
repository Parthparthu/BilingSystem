"""Tests for exact Decimal currency arithmetic and domain input validation."""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from app.utils.currency import (
    bps_to_percent,
    calculate_percentage_paise,
    format_inr,
    paise_to_rupees,
    percent_to_bps,
    rupees_to_paise,
)
from app.utils.validation import (
    ValidationError,
    safe_path_within,
    validate_contact,
    validate_email,
    validate_gstin,
    validate_iso_date,
    validate_payment_amount_paise,
    validate_payment_method,
    validate_price_paise,
    validate_quantity,
)


def test_decimal_currency_avoids_float_drift() -> None:
    # 0.1 + 0.2 in float is 0.30000000000000004; Decimal paise must be exact 30 paise
    p1 = rupees_to_paise("0.10")
    p2 = rupees_to_paise("0.20")
    assert p1 + p2 == 30
    assert paise_to_rupees(p1 + p2) == Decimal("0.30")
    assert rupees_to_paise("19.995") == 2000  # ROUND_HALF_UP
    assert calculate_percentage_paise(10000, 1800) == 1800
    assert percent_to_bps("18.5") == 1850
    assert bps_to_percent(1850) == Decimal("18.50")


def test_inr_indian_grouping_formatting() -> None:
    assert format_inr(0) == "₹0.00"
    assert format_inr(80000) == "₹800.00"
    assert format_inr(10891400) == "₹1,08,914.00"
    assert format_inr(123456789) == "₹12,34,567.89"
    assert format_inr(-50050) == "-₹500.50"


def test_contact_and_email_validation() -> None:
    assert validate_contact("9876543210") == "9876543210"
    assert validate_contact("+91 98765-43210") == "9876543210"
    with pytest.raises(ValidationError):
        validate_contact("12345")
    with pytest.raises(ValidationError):
        validate_contact("abcdefghij")

    assert validate_email("") == ""
    assert validate_email("User@Example.COM") == "user@example.com"
    with pytest.raises(ValidationError):
        validate_email("not-an-email")


def test_gstin_and_numeric_validation() -> None:
    assert validate_gstin("") == ""
    assert validate_gstin("27abcde1234f1z5") == "27ABCDE1234F1Z5"
    with pytest.raises(ValidationError):
        validate_gstin("INVALIDGST")

    assert validate_price_paise("45000.50") == 4500050
    for bad in ("-10", "0", "abc", "nan", "inf"):
        with pytest.raises(ValidationError):
            validate_price_paise(bad)

    assert validate_quantity("3") == 3
    for bad_qty in (0, -2, "1.5", True, "abc"):
        with pytest.raises(ValidationError):
            validate_quantity(bad_qty)

    assert validate_payment_amount_paise("250.25") == 25025
    with pytest.raises(ValidationError):
        validate_payment_amount_paise("0")
    with pytest.raises(ValidationError):
        validate_payment_amount_paise("-50")

    assert validate_payment_method("upi") == "UPI"
    with pytest.raises(ValidationError):
        validate_payment_method("Bitcoin")


def test_date_and_safe_path_validation(tmp_path: Path) -> None:
    assert validate_iso_date("2026-03-15") == "2026-03-15"
    with pytest.raises(ValidationError):
        validate_iso_date("2026-99-99")

    resolved = safe_path_within(tmp_path, "../../evil/INV-001.pdf")
    assert resolved.parent == tmp_path.resolve()
    assert resolved.name == "INV-001.pdf"
