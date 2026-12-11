"""Invoice calculation, snapshot persistence, and PDF workflow."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Sequence

from app.database.connection import DatabaseManager
from app.database.repositories import (
    CustomerRepository,
    InvoiceRepository,
    ProductRepository,
    SettingsRepository,
    derive_effective_status,
)
from app.models import Invoice, InvoiceItem, InvoiceItemInput, InvoiceStatus, TaxMode
from app.services.pdf_service import PdfService
from app.utils.currency import calculate_percentage_paise, rupees_to_paise
from app.utils.validation import (
    ValidationError,
    optional_text,
    validate_iso_date,
    validate_price_paise,
    validate_quantity,
    validate_tax_bps,
    validate_tax_mode,
)

logger = logging.getLogger("billing_system.invoices")


@dataclass
class InvoicePreview:
    customer_id: int
    customer_name: str
    customer_contact: str
    customer_email: str
    customer_address: str
    customer_gstin: str
    issue_date: str
    due_date: str
    tax_mode: str
    items: list[InvoiceItem]
    subtotal_paise: int
    discount_paise: int
    taxable_paise: int
    cgst_paise: int
    sgst_paise: int
    igst_paise: int
    tax_total_paise: int
    total_paise: int
    notes: str


class InvoiceService:
    def __init__(
        self,
        db: DatabaseManager,
        invoices_dir: Path,
        invoice_repo: InvoiceRepository | None = None,
        customer_repo: CustomerRepository | None = None,
        product_repo: ProductRepository | None = None,
        settings_repo: SettingsRepository | None = None,
        pdf_service: PdfService | None = None,
    ) -> None:
        self.db = db
        self.invoices_dir = Path(invoices_dir)
        self.invoice_repo = invoice_repo or InvoiceRepository()
        self.customer_repo = customer_repo or CustomerRepository()
        self.product_repo = product_repo or ProductRepository()
        self.settings_repo = settings_repo or SettingsRepository()
        self.pdf_service = pdf_service or PdfService()

    def list_invoices(
        self,
        search: str = "",
        status_filter: str = "All",
        customer_id: int | None = None,
        date_from: str = "",
        date_to: str = "",
        limit: int | None = None,
    ) -> list[Invoice]:
        with self.db.read_only() as conn:
            return self.invoice_repo.list_all(
                conn,
                search=search,
                status_filter=status_filter,
                customer_id=customer_id,
                date_from=date_from,
                date_to=date_to,
                limit=limit,
            )

    def get_invoice(self, invoice_id: int) -> Invoice:
        with self.db.read_only() as conn:
            inv = self.invoice_repo.get_by_id(conn, invoice_id)
            if not inv:
                raise ValidationError(f"Invoice #{invoice_id} was not found.")
            return inv

    def build_preview(
        self,
        customer_id: int,
        items_input: Sequence[InvoiceItemInput],
        tax_mode: str | None = None,
        discount_rupees: object = "0",
        issue_date: str | None = None,
        due_date: str | None = None,
        notes: str = "",
    ) -> InvoicePreview:
        if not isinstance(customer_id, int) or isinstance(customer_id, bool) or customer_id <= 0:
            raise ValidationError("Please select a valid customer.")
        if not items_input:
            raise ValidationError("Add at least one product line item before creating an invoice.")

        clean_notes = optional_text(notes, "Invoice notes", max_length=400)

        try:
            discount_paise = rupees_to_paise(discount_rupees, field_name="Discount")
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        if discount_paise < 0:
            raise ValidationError("Discount cannot be negative.")

        with self.db.read_only() as conn:
            customer = self.customer_repo.get_by_id(conn, customer_id)
            if not customer:
                raise ValidationError(f"Customer #{customer_id} does not exist.")
            if not customer.is_active:
                raise ValidationError(f"Customer '{customer.name}' is archived and cannot receive new invoices.")

            settings = self.settings_repo.load(conn)
            resolved_tax_mode = validate_tax_mode(tax_mode or settings.default_tax_mode)

            now_dt = datetime.now()
            if issue_date:
                clean_issue_day = validate_iso_date(issue_date, "Issue date")
                issue_str = f"{clean_issue_day} {now_dt.strftime('%H:%M:%S')}"
                base_day = date.fromisoformat(clean_issue_day)
            else:
                issue_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")
                base_day = now_dt.date()

            if due_date:
                clean_due_day = validate_iso_date(due_date, "Due date")
            else:
                clean_due_day = (base_day + timedelta(days=settings.default_due_days)).isoformat()

            if clean_due_day < base_day.isoformat():
                raise ValidationError("Due date cannot be earlier than the invoice issue date.")

            raw_lines: list[tuple[int, str, str, str, int, int, int, int]] = []
            subtotal_paise = 0

            for entry in items_input:
                if not isinstance(entry.product_id, int) or isinstance(entry.product_id, bool) or entry.product_id <= 0:
                    raise ValidationError("Every line item must reference a valid product.")
                qty = validate_quantity(entry.quantity)
                product = self.product_repo.get_by_id(conn, entry.product_id)
                if not product:
                    raise ValidationError(f"Product #{entry.product_id} does not exist.")
                if not product.is_active:
                    raise ValidationError(f"Product '{product.name}' is inactive and cannot be billed.")

                unit_price_paise = (
                    validate_price_paise(entry.unit_price_paise / 100, allow_zero=False)
                    if entry.unit_price_paise is not None
                    else product.price_paise
                )
                if entry.tax_rate_bps is not None:
                    tax_bps = validate_tax_bps(entry.tax_rate_bps / 100)
                else:
                    tax_bps = product.tax_rate_bps

                line_sub = unit_price_paise * qty
                subtotal_paise += line_sub
                raw_lines.append(
                    (
                        product.id or entry.product_id,
                        product.name,
                        product.category,
                        product.hsn_sac,
                        qty,
                        unit_price_paise,
                        0 if resolved_tax_mode == TaxMode.NONE.value else tax_bps,
                        line_sub,
                    )
                )

        if discount_paise > subtotal_paise:
            raise ValidationError("Discount cannot exceed the invoice subtotal.")

        taxable_paise = subtotal_paise - discount_paise

        # Allocate invoice-level discount proportionally across line items using exact integer arithmetic
        allocated_discount = 0
        items: list[InvoiceItem] = []
        tax_total_paise = 0

        for idx, (pid, pname, pcat, hsn, qty, unit_price, eff_bps, line_sub) in enumerate(raw_lines):
            if discount_paise == 0 or subtotal_paise == 0:
                line_disc = 0
            elif idx == len(raw_lines) - 1:
                line_disc = discount_paise - allocated_discount
            else:
                line_disc = (discount_paise * line_sub) // subtotal_paise
                allocated_discount += line_disc

            line_taxable = line_sub - line_disc
            line_tax = 0 if resolved_tax_mode == TaxMode.NONE.value else calculate_percentage_paise(line_taxable, eff_bps)
            line_total = line_taxable + line_tax
            tax_total_paise += line_tax

            items.append(
                InvoiceItem(
                    id=None,
                    invoice_id=None,
                    product_id=pid,
                    product_name=pname,
                    product_category=pcat,
                    hsn_sac=hsn,
                    quantity=qty,
                    unit_price_paise=unit_price,
                    tax_rate_bps=eff_bps,
                    line_subtotal_paise=line_sub,
                    line_tax_paise=line_tax,
                    line_total_paise=line_total,
                )
            )

        if resolved_tax_mode == TaxMode.CGST_SGST.value:
            cgst_paise = tax_total_paise // 2
            sgst_paise = tax_total_paise - cgst_paise
            igst_paise = 0
        elif resolved_tax_mode == TaxMode.IGST.value:
            cgst_paise = 0
            sgst_paise = 0
            igst_paise = tax_total_paise
        else:
            cgst_paise = 0
            sgst_paise = 0
            igst_paise = 0

        total_paise = taxable_paise + tax_total_paise

        return InvoicePreview(
            customer_id=customer.id or customer_id,
            customer_name=customer.name,
            customer_contact=customer.contact,
            customer_email=customer.email,
            customer_address=customer.address,
            customer_gstin=customer.gstin,
            issue_date=issue_str,
            due_date=clean_due_day,
            tax_mode=resolved_tax_mode,
            items=items,
            subtotal_paise=subtotal_paise,
            discount_paise=discount_paise,
            taxable_paise=taxable_paise,
            cgst_paise=cgst_paise,
            sgst_paise=sgst_paise,
            igst_paise=igst_paise,
            tax_total_paise=tax_total_paise,
            total_paise=total_paise,
            notes=clean_notes,
        )

    def create_invoice(
        self,
        customer_id: int,
        items_input: Sequence[InvoiceItemInput],
        tax_mode: str | None = None,
        discount_rupees: object = "0",
        issue_date: str | None = None,
        due_date: str | None = None,
        notes: str = "",
        generate_pdf: bool = True,
    ) -> Invoice:
        preview = self.build_preview(
            customer_id=customer_id,
            items_input=items_input,
            tax_mode=tax_mode,
            discount_rupees=discount_rupees,
            issue_date=issue_date,
            due_date=due_date,
            notes=notes,
        )
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        generated_pdf_path: Path | None = None

        try:
            with self.db.transaction() as conn:
                settings = self.settings_repo.load(conn)
                invoice_number = self.invoice_repo.next_invoice_number(conn, settings.invoice_prefix)
                effective_status = derive_effective_status(
                    InvoiceStatus.UNPAID.value,
                    preview.total_paise,
                    0,
                    preview.due_date,
                )
                invoice = Invoice(
                    id=None,
                    invoice_number=invoice_number,
                    customer_id=preview.customer_id,
                    customer_name=preview.customer_name,
                    customer_contact=preview.customer_contact,
                    customer_email=preview.customer_email,
                    customer_address=preview.customer_address,
                    customer_gstin=preview.customer_gstin,
                    issue_date=preview.issue_date,
                    due_date=preview.due_date,
                    tax_mode=preview.tax_mode,
                    subtotal_paise=preview.subtotal_paise,
                    discount_paise=preview.discount_paise,
                    taxable_paise=preview.taxable_paise,
                    cgst_paise=preview.cgst_paise,
                    sgst_paise=preview.sgst_paise,
                    igst_paise=preview.igst_paise,
                    tax_total_paise=preview.tax_total_paise,
                    total_paise=preview.total_paise,
                    paid_paise=0,
                    status=InvoiceStatus.UNPAID.value,
                    effective_status=effective_status,
                    notes=preview.notes,
                    pdf_path="",
                    is_legacy=False,
                    created_at=now,
                    updated_at=now,
                    items=preview.items,
                )
                invoice_id = self.invoice_repo.create(conn, invoice)
                invoice.id = invoice_id

                if generate_pdf:
                    generated_pdf_path = self.pdf_service.generate_invoice_pdf(
                        invoice=invoice,
                        settings=settings,
                        output_dir=self.invoices_dir,
                    )
                    self.invoice_repo.update_pdf_path(conn, invoice_id, str(generated_pdf_path), now=now)

                saved = self.invoice_repo.get_by_id(conn, invoice_id)
                assert saved is not None
        except Exception:
            if generated_pdf_path and generated_pdf_path.exists():
                try:
                    generated_pdf_path.unlink()
                except OSError:
                    pass
            raise

        logger.info(
            "Created invoice id=%s number=%s total_paise=%s pdf=%s",
            saved.id,
            saved.invoice_number,
            saved.total_paise,
            bool(saved.pdf_path),
        )
        return saved

    def export_invoice_pdf(self, invoice_id: int, output_dir: Path | None = None) -> Path:
        target_dir = Path(output_dir) if output_dir else self.invoices_dir
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.db.read_only() as conn:
            invoice = self.invoice_repo.get_by_id(conn, invoice_id)
            if not invoice:
                raise ValidationError(f"Invoice #{invoice_id} does not exist.")
            settings = self.settings_repo.load(conn)

        pdf_path = self.pdf_service.generate_invoice_pdf(
            invoice=invoice,
            settings=settings,
            output_dir=target_dir,
        )
        with self.db.transaction() as conn:
            self.invoice_repo.update_pdf_path(conn, invoice_id, str(pdf_path), now=now)
        logger.info("Exported PDF for invoice id=%s to %s", invoice_id, pdf_path)
        return pdf_path
