"""Tests for CustomerService CRUD, validation, archiving, and delete protection."""
from __future__ import annotations

import pytest

from app.models import InvoiceItemInput
from app.utils.validation import ValidationError


def test_customer_crud_and_search(services: dict) -> None:
    svc = services["customers"]
    c = svc.create_customer("Aarav Mehta", "9876543210", "aarav@example.com", "Mumbai", "")
    assert c.id is not None
    assert c.name == "Aarav Mehta"
    assert c.is_active is True

    updated = svc.update_customer(c.id, "Aarav M.", "9876500000", "aarav.m@example.com", "Pune", "")
    assert updated.name == "Aarav M."
    assert updated.contact == "9876500000"

    matches = svc.list_customers(search="9876500000")
    assert len(matches) == 1
    assert matches[0].id == c.id


def test_customer_validation_rejects_bad_inputs(services: dict) -> None:
    svc = services["customers"]
    with pytest.raises(ValidationError):
        svc.create_customer("   ", "9876543210")
    with pytest.raises(ValidationError):
        svc.create_customer("Valid Name", "12345")
    with pytest.raises(ValidationError):
        svc.create_customer("Valid Name", "9876543210", email="bad-email")


def test_customer_delete_blocked_when_invoices_exist(services: dict) -> None:
    cust = services["customers"].create_customer("Priya Nair", "9811122233")
    prod = services["products"].create_product("Monitor", "12000")
    assert cust.id is not None and prod.id is not None

    services["invoices"].create_invoice(
        cust.id,
        [InvoiceItemInput(product_id=prod.id, quantity=1)],
        generate_pdf=False,
    )

    with pytest.raises(ValidationError, match="historical invoice"):
        services["customers"].delete_customer(cust.id)

    archived = services["customers"].set_customer_active(cust.id, False)
    assert archived.is_active is False

    # Customer without invoices can be deleted cleanly
    temp_cust = services["customers"].create_customer("Temp User", "9800000001")
    assert temp_cust.id is not None
    services["customers"].delete_customer(temp_cust.id)
    with pytest.raises(ValidationError):
        services["customers"].get_customer(temp_cust.id)
