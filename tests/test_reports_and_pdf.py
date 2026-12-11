"""Tests for reconciled reporting, CSV export safety, and multi-page PDF generation."""
from __future__ import annotations

import csv
from pathlib import Path

from app.models import InvoiceItemInput


def test_reports_reconcile_with_source_records(services: dict, tmp_path: Path) -> None:
    c1 = services["customers"].create_customer("Alpha Traders", "9811111111")
    c2 = services["customers"].create_customer("Beta Retail", "9822222222")
    p1 = services["products"].create_product("Printer", "10000.00", "Hardware", tax_rate_percent="18")
    p2 = services["products"].create_product("Paper Ream", "500.00", "Supplies", tax_rate_percent="5")
    assert c1.id and c2.id and p1.id and p2.id

    inv1 = services["invoices"].create_invoice(
        c1.id,
        [InvoiceItemInput(p1.id, 1), InvoiceItemInput(p2.id, 2)],
        issue_date="2026-02-10",
        due_date="2026-02-25",
        generate_pdf=False,
    )
    inv2 = services["invoices"].create_invoice(
        c2.id,
        [InvoiceItemInput(p2.id, 4)],
        issue_date="2026-03-05",
        due_date="2099-03-20",
        generate_pdf=False,
    )
    assert inv1.id and inv2.id

    # Partial payment on inv1, full payment on inv2
    services["payments"].record_payment(inv1.id, "5000.00", "UPI", payment_date="2026-02-12 10:00:00", reference="R1")
    services["payments"].record_payment(inv2.id, f"{inv2.total_paise / 100:.2f}", "Cash", payment_date="2026-03-06 11:00:00", reference="R2")

    dash = services["reports"].get_dashboard_summary()
    assert dash.total_invoices == 2
    assert dash.total_revenue_paise == inv1.total_paise + inv2.total_paise
    assert dash.collected_paise == 500000 + inv2.total_paise
    assert dash.outstanding_paise == dash.total_revenue_paise - dash.collected_paise
    assert dash.overdue_invoices == 1  # inv1 due 2026-02-25

    _, inv_totals = services["reports"].invoice_report()
    assert inv_totals["total_paise"] == dash.total_revenue_paise
    assert inv_totals["paid_paise"] == dash.collected_paise
    assert inv_totals["balance_paise"] == dash.outstanding_paise

    cust_rows, cust_totals = services["reports"].customer_billing_report()
    assert len(cust_rows) == 2
    assert cust_totals["billed_paise"] == dash.total_revenue_paise

    prod_rows, prod_totals = services["reports"].product_sales_report()
    assert len(prod_rows) == 2
    assert prod_totals["total_paise"] == dash.total_revenue_paise

    pm_rows, pm_totals = services["reports"].payment_method_report()
    assert len(pm_rows) == 2
    assert pm_totals["amount_paise"] == dash.collected_paise

    # CSV export neutralizes formula injection
    csv_path = services["reports"].export_csv(
        ["Customer", "Note"],
        [["=cmd|' /C calc'!A0", "ok"]],
        tmp_path / "export.csv",
    )
    with open(csv_path, encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    assert rows[1][0].startswith("'")


def test_long_multipage_invoice_pdf_generation(services: dict, tmp_path: Path) -> None:
    services["settings"].save_settings(
        business_name="Apex Solutions Pvt Ltd",
        business_address="123 MG Road, Bengaluru 560001",
        business_phone="9876543210",
        business_email="billing@apex.example",
        business_gstin="29ABCDE1234F1Z5",
        payment_instructions="Pay via UPI to apex@upi within 15 days.",
        invoice_prefix="INV-",
        default_tax_rate_percent="18.00",
        default_tax_mode="CGST_SGST",
        default_due_days=15,
    )
    cust = services["customers"].create_customer("Mega Corp", "9812345670", "ap@megacorp.example", "Hyderabad", "")

    items = []
    for i in range(45):
        p = services["products"].create_product(
            f"Enterprise Hardware Component #{i+1} with Extended Warranty and Long Descriptive Name",
            f"{1000 + i * 25}.00",
            "Hardware",
            hsn_sac="8471",
        )
        assert p.id is not None
        items.append(InvoiceItemInput(p.id, 1 + (i % 3)))

    assert cust.id is not None
    inv = services["invoices"].create_invoice(cust.id, items, generate_pdf=True)
    pdf_path = Path(inv.pdf_path)
    assert pdf_path.is_file()
    assert pdf_path.stat().st_size > 2000

    # Also test report PDF export
    rep_pdf = services["reports"].export_report_pdf(
        title="Test Report",
        subtitle="All records",
        headers=["Invoice", "Customer", "Amount"],
        rows=[[inv.invoice_number, inv.customer_name, "Rs. 1,000.00"]],
        summary_lines=["Total: 1 invoice"],
        output_path=tmp_path / "report.pdf",
    )
    assert rep_pdf.is_file()
    assert rep_pdf.stat().st_size > 1000
