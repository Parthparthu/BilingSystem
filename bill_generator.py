"""Compatibility facade delegating invoice PDF generation to PdfService."""
from __future__ import annotations

from pathlib import Path

from app.config import AppPaths
from app.models import AppSettings, Invoice, InvoiceItem, InvoiceStatus, TaxMode
from app.services.pdf_service import PdfService
from app.utils.currency import rupees_to_paise


def generate_invoice(
    bill_id: int,
    customer_name: str,
    products: list[tuple[str, object]],
    total_amount: object,
    gst_amount: object,
    final_amount: object,
    output_dir: str | Path | None = None,
) -> Path:
    """Generate a PDF invoice using the modern PdfService layout."""
    paths = AppPaths.resolve()
    target_dir = Path(output_dir) if output_dir else paths.invoices_dir
    subtotal_p = rupees_to_paise(total_amount, "subtotal")
    gst_p = rupees_to_paise(gst_amount, "gst")
    final_p = rupees_to_paise(final_amount, "final_amount")

    items = [
        InvoiceItem(
            id=None,
            invoice_id=bill_id,
            product_id=None,
            product_name=str(name),
            product_category="",
            hsn_sac="",
            quantity=1,
            unit_price_paise=rupees_to_paise(price, "price"),
            tax_rate_bps=1800,
            line_subtotal_paise=rupees_to_paise(price, "price"),
            line_tax_paise=0,
            line_total_paise=rupees_to_paise(price, "price"),
        )
        for name, price in products
    ]

    invoice = Invoice(
        id=bill_id,
        invoice_number=f"INV-{int(bill_id):04d}",
        customer_id=0,
        customer_name=customer_name,
        customer_contact="",
        customer_email="",
        customer_address="",
        customer_gstin="",
        issue_date="",
        due_date="",
        tax_mode=TaxMode.CGST_SGST.value if gst_p > 0 else TaxMode.NONE.value,
        subtotal_paise=subtotal_p,
        discount_paise=0,
        taxable_paise=subtotal_p,
        cgst_paise=gst_p // 2,
        sgst_paise=gst_p - (gst_p // 2),
        igst_paise=0,
        tax_total_paise=gst_p,
        total_paise=final_p,
        paid_paise=0,
        status=InvoiceStatus.UNPAID.value,
        effective_status=InvoiceStatus.UNPAID.value,
        items=items,
    )
    return PdfService().generate_invoice_pdf(invoice, AppSettings(), target_dir, f"invoice_{bill_id}.pdf")
