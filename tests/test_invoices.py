"""Tests for InvoiceService calculations, persistence, validation, and PDF rollback."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.database.connection import DatabaseManager
from app.models import InvoiceItemInput, TaxMode
from app.services.invoice_service import InvoiceService
from app.services.pdf_service import PdfGenerationError
from app.utils.validation import ValidationError


def test_multi_item_invoice_tax_and_discount_calculations(services: dict) -> None:
    cust = services["customers"].create_customer("Neha Kapoor", "9833445566")
    p1 = services["products"].create_product("Laptop", "45000.00", tax_rate_percent="18")
    p2 = services["products"].create_product("Mouse", "800.00", tax_rate_percent="18")
    assert cust.id and p1.id and p2.id

    inv = services["invoices"].create_invoice(
        customer_id=cust.id,
        items_input=[
            InvoiceItemInput(product_id=p1.id, quantity=1),
            InvoiceItemInput(product_id=p2.id, quantity=2),
        ],
        tax_mode=TaxMode.CGST_SGST.value,
        discount_rupees="600.00",
        generate_pdf=True,
    )

    assert inv.subtotal_paise == 4660000
    assert inv.discount_paise == 60000
    assert inv.taxable_paise == 4600000
    assert inv.tax_total_paise == 828000  # 18% of 46,000.00 = 8,280.00
    assert inv.cgst_paise == 414000
    assert inv.sgst_paise == 414000
    assert inv.igst_paise == 0
    assert inv.total_paise == 5428000
    assert inv.status == "Unpaid"
    assert len(inv.items) == 2
    assert Path(inv.pdf_path).is_file()


def test_igst_and_no_tax_modes(services: dict) -> None:
    cust = services["customers"].create_customer("Karan Singh", "9844556677")
    p = services["products"].create_product("Service", "1000.00", tax_rate_percent="18")
    assert cust.id and p.id

    igst_inv = services["invoices"].create_invoice(
        cust.id,
        [InvoiceItemInput(product_id=p.id, quantity=3)],
        tax_mode=TaxMode.IGST.value,
        generate_pdf=False,
    )
    assert igst_inv.igst_paise == 54000
    assert igst_inv.cgst_paise == 0
    assert igst_inv.total_paise == 354000

    none_inv = services["invoices"].create_invoice(
        cust.id,
        [InvoiceItemInput(product_id=p.id, quantity=3)],
        tax_mode=TaxMode.NONE.value,
        generate_pdf=False,
    )
    assert none_inv.tax_total_paise == 0
    assert none_inv.total_paise == 300000


def test_invalid_customer_or_product_rejected(services: dict) -> None:
    cust = services["customers"].create_customer("Active Cust", "9855667788")
    prod = services["products"].create_product("Active Prod", "500")
    assert cust.id and prod.id

    with pytest.raises(ValidationError):
        services["invoices"].create_invoice(9999, [InvoiceItemInput(prod.id, 1)], generate_pdf=False)
    with pytest.raises(ValidationError):
        services["invoices"].create_invoice(cust.id, [InvoiceItemInput(9999, 1)], generate_pdf=False)
    with pytest.raises(ValidationError):
        services["invoices"].create_invoice(cust.id, [], generate_pdf=False)


def test_pdf_failure_rolls_back_invoice_transaction(services: dict) -> None:
    cust = services["customers"].create_customer("Rollback Test", "9866778899")
    prod = services["products"].create_product("Desk", "2500.00")
    assert cust.id and prod.id

    class BrokenPdfService:
        def generate_invoice_pdf(self, *args, **kwargs):
            raise PdfGenerationError("Simulated disk full error")

    svc = InvoiceService(
        services["db"],
        invoices_dir=services["paths"].invoices_dir,
        pdf_service=BrokenPdfService(),  # type: ignore[arg-type]
    )

    with pytest.raises(PdfGenerationError):
        svc.create_invoice(cust.id, [InvoiceItemInput(prod.id, 1)], generate_pdf=True)

    # Transaction must have rolled back: zero invoices and zero invoice items saved
    assert services["invoices"].list_invoices() == []
    with services["db"].read_only() as conn:
        assert conn.execute("SELECT COUNT(*) FROM invoice_items").fetchone()[0] == 0


def test_invoice_persists_across_new_db_manager_instance(services: dict) -> None:
    cust = services["customers"].create_customer("Persist User", "9877889900")
    prod = services["products"].create_product("Chair", "3000.00")
    assert cust.id and prod.id

    created = services["invoices"].create_invoice(cust.id, [InvoiceItemInput(prod.id, 2)], generate_pdf=False)
    assert created.id is not None

    # Simulate application restart with a fresh DatabaseManager and InvoiceService
    fresh_db = DatabaseManager(services["paths"].db_path)
    fresh_svc = InvoiceService(fresh_db, invoices_dir=services["paths"].invoices_dir)
    loaded = fresh_svc.get_invoice(created.id)
    assert loaded.invoice_number == created.invoice_number
    assert loaded.total_paise == created.total_paise
    assert len(loaded.items) == 1
    assert loaded.items[0].quantity == 2
