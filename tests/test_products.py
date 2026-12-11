"""Tests for ProductService CRUD, pricing validation, and historical invoice isolation."""
from __future__ import annotations

import pytest

from app.models import InvoiceItemInput
from app.utils.validation import ValidationError


def test_product_crud_and_validation(services: dict) -> None:
    svc = services["products"]
    p = svc.create_product("Laptop", "45000.00", "Electronics", "LAP-1", "8471", "18")
    assert p.price_paise == 4500000
    assert p.tax_rate_bps == 1800

    for bad_price in ("-5", "0", "notanumber"):
        with pytest.raises(ValidationError):
            svc.create_product("Bad", bad_price)

    with pytest.raises(ValidationError):
        svc.create_product("", "100")


def test_updating_product_preserves_historical_invoice_snapshot(services: dict) -> None:
    cust = services["customers"].create_customer("Rohan Das", "9822334455")
    prod = services["products"].create_product("Wireless Mouse", "800.00", "Accessories", tax_rate_percent="18")
    assert cust.id is not None and prod.id is not None

    inv = services["invoices"].create_invoice(
        cust.id,
        [InvoiceItemInput(product_id=prod.id, quantity=2)],
        generate_pdf=False,
    )
    assert inv.id is not None
    assert inv.subtotal_paise == 160000
    assert inv.total_paise == 188800

    # Update product name & price significantly
    services["products"].update_product(prod.id, "Pro Mouse v2", "1500.00", "Accessories", tax_rate_percent="12")

    # Historical invoice must keep original product name, unit price, and totals
    reloaded = services["invoices"].get_invoice(inv.id)
    assert reloaded.items[0].product_name == "Wireless Mouse"
    assert reloaded.items[0].unit_price_paise == 80000
    assert reloaded.items[0].tax_rate_bps == 1800
    assert reloaded.total_paise == 188800

    # Product referenced by invoice cannot be deleted
    with pytest.raises(ValidationError, match="historical invoice"):
        services["products"].delete_product(prod.id)
