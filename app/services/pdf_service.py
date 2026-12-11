"""Professional multi-page PDF generation for invoices and reports."""
from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path
from typing import Sequence

from fpdf import FPDF

from app.models import AppSettings, Invoice, InvoiceStatus
from app.utils.currency import bps_to_percent, format_inr
from app.utils.validation import ValidationError, safe_path_within

logger = logging.getLogger("billing_system.pdf")


class PdfGenerationError(RuntimeError):
    """Raised when generating or writing a PDF document fails."""


def _find_unicode_font_pair() -> tuple[str, str] | None:
    """Locate a regular + bold TrueType font supporting Unicode (including ₹)."""
    candidates = [
        (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\segoeuib.ttf"),
        (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
        (r"C:\Windows\Fonts\calibri.ttf", r"C:\Windows\Fonts\calibrib.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
    ]
    for reg, bold in candidates:
        if os.path.isfile(reg):
            return reg, (bold if os.path.isfile(bold) else reg)
    return None


class _BasePdf(FPDF):
    def __init__(self, doc_title: str = "Document") -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.doc_title = doc_title
        self.set_auto_page_break(auto=False)
        self.alias_nb_pages()
        pair = _find_unicode_font_pair()
        if pair is not None:
            reg_path, bold_path = pair
            self.add_font("AppSans", "", reg_path, uni=True)
            self.add_font("AppSans", "B", bold_path, uni=True)
            self.font_family_name = "AppSans"
            self.currency_symbol = "₹"
        else:
            self.font_family_name = "Arial"
            self.currency_symbol = "INR "

    def safe_text(self, text: str) -> str:
        if self.currency_symbol != "₹":
            text = text.replace("₹", "INR ")
            return text.encode("latin-1", errors="replace").decode("latin-1")
        return text

    def fmt_money(self, paise: int) -> str:
        return format_inr(paise, symbol=self.currency_symbol)

    def footer(self) -> None:
        self.set_y(-14)
        self.set_draw_color(226, 232, 240)
        self.line(12, self.get_y(), 198, self.get_y())
        self.ln(2)
        self.set_font(self.font_family_name, "", 8)
        self.set_text_color(100, 116, 139)
        self.cell(120, 5, self.safe_text(f"{self.doc_title}"), 0, 0, "L")
        self.cell(66, 5, self.safe_text(f"Page {self.page_no()} of {{nb}}"), 0, 0, "R")


def _wrap_text(pdf: _BasePdf, text: str, max_width_mm: float) -> list[str]:
    clean = pdf.safe_text(text or "")
    if not clean:
        return [""]
    lines: list[str] = []
    for paragraph in clean.splitlines() or [""]:
        words = paragraph.split(" ")
        current = ""
        for word in words:
            candidate = word if not current else f"{current} {word}"
            if pdf.get_string_width(candidate) <= max_width_mm:
                current = candidate
            else:
                if current:
                    lines.append(current)
                    current = word
                else:
                    # Break very long unbroken tokens character-by-character.
                    chunk = ""
                    for ch in word:
                        if pdf.get_string_width(chunk + ch) <= max_width_mm:
                            chunk += ch
                        else:
                            if chunk:
                                lines.append(chunk)
                            chunk = ch
                    current = chunk
        lines.append(current)
    return lines or [""]


def _write_pdf_atomically(pdf: _BasePdf, target_path: Path) -> Path:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_pdf_", suffix=".pdf", dir=str(target_path.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        pdf.output(str(tmp_path))
        if not tmp_path.exists() or tmp_path.stat().st_size == 0:
            raise PdfGenerationError("Generated PDF file was empty.")
        os.replace(tmp_path, target_path)
        return target_path
    except Exception as exc:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        if isinstance(exc, PdfGenerationError):
            raise
        raise PdfGenerationError(f"Failed to write PDF file: {exc}") from exc


class PdfService:
    """Generates print-ready invoice and report PDFs."""

    def generate_invoice_pdf(
        self,
        invoice: Invoice,
        settings: AppSettings,
        output_dir: Path,
        output_filename: str | None = None,
    ) -> Path:
        filename = output_filename or f"{invoice.invoice_number}.pdf"
        try:
            target_path = safe_path_within(output_dir, filename)
        except ValidationError as exc:
            raise PdfGenerationError(str(exc)) from exc

        try:
            pdf = _BasePdf(doc_title=f"Invoice {invoice.invoice_number}")
            pdf.add_page()
            self._render_invoice_header(pdf, invoice, settings)
            self._render_bill_to(pdf, invoice)
            self._render_items_table(pdf, invoice)
            self._render_totals_and_notes(pdf, invoice, settings)
            return _write_pdf_atomically(pdf, target_path)
        except PdfGenerationError:
            raise
        except Exception as exc:
            logger.exception("PDF generation error for invoice %s", invoice.invoice_number)
            raise PdfGenerationError(f"Could not generate PDF for {invoice.invoice_number}: {exc}") from exc

    def _render_invoice_header(self, pdf: _BasePdf, invoice: Invoice, settings: AppSettings) -> None:
        # Top accent bar
        pdf.set_fill_color(15, 23, 42)
        pdf.rect(12, 10, 186, 3, "F")

        pdf.set_xy(12, 16)
        biz_title = settings.business_name.strip() or "INVOICE"
        pdf.set_font(pdf.font_family_name, "B", 16)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(110, 8, pdf.safe_text(biz_title), 0, 1, "L")

        pdf.set_font(pdf.font_family_name, "", 9)
        pdf.set_text_color(71, 85, 105)
        if settings.business_address.strip():
            for line in _wrap_text(pdf, settings.business_address, 105):
                pdf.set_x(12)
                pdf.cell(110, 4.5, line, 0, 1, "L")
        contact_parts = []
        if settings.business_phone.strip():
            contact_parts.append(f"Phone: {settings.business_phone.strip()}")
        if settings.business_email.strip():
            contact_parts.append(f"Email: {settings.business_email.strip()}")
        if contact_parts:
            pdf.set_x(12)
            pdf.cell(110, 4.5, pdf.safe_text(" | ".join(contact_parts)), 0, 1, "L")
        if settings.business_gstin.strip():
            pdf.set_x(12)
            pdf.cell(110, 4.5, pdf.safe_text(f"GSTIN: {settings.business_gstin.strip()}"), 0, 1, "L")

        left_bottom = pdf.get_y()

        # Right side invoice metadata card
        pdf.set_xy(126, 16)
        pdf.set_font(pdf.font_family_name, "B", 15)
        pdf.set_text_color(29, 78, 216)
        pdf.cell(72, 7, pdf.safe_text("TAX INVOICE" if invoice.tax_total_paise > 0 else "INVOICE"), 0, 1, "R")

        meta_rows = [
            ("Invoice #:", invoice.invoice_number),
            ("Issue Date:", invoice.issue_date[:10]),
            ("Due Date:", invoice.due_date[:10]),
            ("Status:", invoice.effective_status),
        ]
        for label, val in meta_rows:
            pdf.set_x(126)
            pdf.set_font(pdf.font_family_name, "B", 9)
            pdf.set_text_color(71, 85, 105)
            pdf.cell(28, 5, pdf.safe_text(label), 0, 0, "R")
            if label == "Status:":
                if val == InvoiceStatus.PAID.value:
                    pdf.set_text_color(21, 128, 61)
                elif val == InvoiceStatus.OVERDUE.value:
                    pdf.set_text_color(185, 28, 28)
                else:
                    pdf.set_text_color(180, 83, 9)
            else:
                pdf.set_text_color(15, 23, 42)
            pdf.set_font(pdf.font_family_name, "B" if label in ("Invoice #:", "Status:") else "", 9)
            pdf.cell(44, 5, pdf.safe_text(val), 0, 1, "R")

        y_after = max(left_bottom, pdf.get_y()) + 4
        pdf.set_draw_color(226, 232, 240)
        pdf.line(12, y_after, 198, y_after)
        pdf.set_y(y_after + 4)

    def _render_bill_to(self, pdf: _BasePdf, invoice: Invoice) -> None:
        start_y = pdf.get_y()
        pdf.set_fill_color(248, 250, 252)
        pdf.set_draw_color(226, 232, 240)

        lines = [invoice.customer_name]
        if invoice.customer_contact:
            lines.append(f"Contact: {invoice.customer_contact}")
        if invoice.customer_email:
            lines.append(f"Email: {invoice.customer_email}")
        if invoice.customer_address:
            lines.extend(_wrap_text(pdf, invoice.customer_address, 108))
        if invoice.customer_gstin:
            lines.append(f"GSTIN: {invoice.customer_gstin}")

        box_h = max(18, 9 + len(lines) * 4.8)
        pdf.rect(12, start_y, 186, box_h, "DF")

        pdf.set_xy(16, start_y + 2.5)
        pdf.set_font(pdf.font_family_name, "B", 8.5)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(100, 4.5, "BILL TO", 0, 1, "L")

        for idx, line in enumerate(lines):
            pdf.set_x(16)
            pdf.set_font(pdf.font_family_name, "B" if idx == 0 else "", 9.5 if idx == 0 else 9)
            pdf.set_text_color(15, 23, 42)
            pdf.cell(178, 4.6, pdf.safe_text(line), 0, 1, "L")

        pdf.set_y(start_y + box_h + 6)

    def _draw_items_table_header(self, pdf: _BasePdf) -> None:
        pdf.set_fill_color(15, 23, 42)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font(pdf.font_family_name, "B", 8.5)
        cols = [
            ("#", 10, "C"),
            ("Item Description", 74, "L"),
            ("Qty", 14, "R"),
            ("Unit Price", 28, "R"),
            ("Tax %", 16, "R"),
            ("Tax Amt", 20, "R"),
            ("Total", 24, "R"),
        ]
        pdf.set_x(12)
        for title, width, align in cols:
            pdf.cell(width, 7.5, title, 0, 0, align, fill=True)
        pdf.ln(7.5)

    def _render_items_table(self, pdf: _BasePdf, invoice: Invoice) -> None:
        self._draw_items_table_header(pdf)

        if not invoice.items:
            pdf.set_x(12)
            pdf.set_fill_color(248, 250, 252)
            pdf.set_draw_color(226, 232, 240)
            pdf.set_text_color(71, 85, 105)
            pdf.set_font(pdf.font_family_name, "", 9)
            label = (
                "Legacy v1 invoice record (itemized line breakdown was not stored prior to v2)."
                if invoice.is_legacy
                else "No line items recorded."
            )
            pdf.cell(162, 9, pdf.safe_text(label), 1, 0, "L", fill=True)
            pdf.set_font(pdf.font_family_name, "B", 9)
            pdf.set_text_color(15, 23, 42)
            pdf.cell(24, 9, pdf.fmt_money(invoice.total_paise), 1, 1, "R", fill=True)
            pdf.ln(4)
            return

        for idx, item in enumerate(invoice.items, start=1):
            desc = item.product_name
            if item.hsn_sac:
                desc = f"{desc} (HSN/SAC: {item.hsn_sac})"
            pdf.set_font(pdf.font_family_name, "", 8.8)
            wrapped_desc = _wrap_text(pdf, desc, 71)
            row_h = max(7.0, len(wrapped_desc) * 4.5 + 2.5)

            if pdf.get_y() + row_h > 266:
                pdf.add_page()
                self._draw_items_table_header(pdf)

            y0 = pdf.get_y()
            fill = idx % 2 == 0
            if fill:
                pdf.set_fill_color(248, 250, 252)
            else:
                pdf.set_fill_color(255, 255, 255)
            pdf.set_draw_color(226, 232, 240)
            pdf.rect(12, y0, 186, row_h, "DF")

            pdf.set_text_color(15, 23, 42)
            pdf.set_xy(12, y0 + 1.2)
            pdf.cell(10, 5, str(idx), 0, 0, "C")

            # Draw wrapped description lines
            for l_idx, line in enumerate(wrapped_desc):
                pdf.set_xy(23, y0 + 1.2 + l_idx * 4.5)
                pdf.cell(72, 4.5, line, 0, 0, "L")

            tax_pct_str = "0%" if invoice.tax_mode == "NONE" else f"{bps_to_percent(item.tax_rate_bps):.2f}%"
            pdf.set_xy(96, y0 + 1.2)
            pdf.cell(14, 5, str(item.quantity), 0, 0, "R")
            pdf.cell(28, 5, pdf.fmt_money(item.unit_price_paise), 0, 0, "R")
            pdf.cell(16, 5, tax_pct_str, 0, 0, "R")
            pdf.cell(20, 5, pdf.fmt_money(item.line_tax_paise), 0, 0, "R")
            pdf.set_font(pdf.font_family_name, "B", 8.8)
            pdf.cell(24, 5, pdf.fmt_money(item.line_total_paise), 0, 0, "R")

            pdf.set_y(y0 + row_h)

        pdf.ln(5)

    def _render_totals_and_notes(self, pdf: _BasePdf, invoice: Invoice, settings: AppSettings) -> None:
        summary_rows: list[tuple[str, str, bool]] = [
            ("Subtotal", pdf.fmt_money(invoice.subtotal_paise), False),
        ]
        if invoice.discount_paise > 0:
            summary_rows.append(("Discount", f"- {pdf.fmt_money(invoice.discount_paise)}", False))
            summary_rows.append(("Taxable Value", pdf.fmt_money(invoice.taxable_paise), False))
        if invoice.tax_mode == "CGST_SGST" and invoice.tax_total_paise > 0:
            summary_rows.append(("CGST", pdf.fmt_money(invoice.cgst_paise), False))
            summary_rows.append(("SGST", pdf.fmt_money(invoice.sgst_paise), False))
        elif invoice.tax_mode == "IGST" and invoice.tax_total_paise > 0:
            summary_rows.append(("IGST", pdf.fmt_money(invoice.igst_paise), False))
        elif invoice.tax_total_paise > 0:
            summary_rows.append(("Tax", pdf.fmt_money(invoice.tax_total_paise), False))

        summary_rows.append(("Grand Total", pdf.fmt_money(invoice.total_paise), True))
        summary_rows.append(("Amount Paid", pdf.fmt_money(invoice.paid_paise), False))
        summary_rows.append(("Balance Due", pdf.fmt_money(invoice.balance_paise), True))

        needed_h = len(summary_rows) * 6.5 + 30
        if pdf.get_y() + needed_h > 272:
            pdf.add_page()

        top_y = pdf.get_y()

        # Left side: Notes & Payment instructions
        left_y = top_y
        if settings.payment_instructions.strip():
            pdf.set_xy(12, left_y)
            pdf.set_font(pdf.font_family_name, "B", 8.5)
            pdf.set_text_color(71, 85, 105)
            pdf.cell(96, 5, "PAYMENT INSTRUCTIONS", 0, 1, "L")
            pdf.set_font(pdf.font_family_name, "", 8.5)
            pdf.set_text_color(15, 23, 42)
            for line in _wrap_text(pdf, settings.payment_instructions, 94):
                pdf.set_x(12)
                pdf.cell(96, 4.5, line, 0, 1, "L")
            left_y = pdf.get_y() + 4

        if invoice.notes.strip():
            pdf.set_xy(12, left_y)
            pdf.set_font(pdf.font_family_name, "B", 8.5)
            pdf.set_text_color(71, 85, 105)
            pdf.cell(96, 5, "NOTES", 0, 1, "L")
            pdf.set_font(pdf.font_family_name, "", 8.5)
            pdf.set_text_color(15, 23, 42)
            for line in _wrap_text(pdf, invoice.notes, 94):
                pdf.set_x(12)
                pdf.cell(96, 4.5, line, 0, 1, "L")
            left_y = pdf.get_y() + 4

        # Right side: Totals summary box
        pdf.set_y(top_y)
        for label, value, bold in summary_rows:
            pdf.set_x(116)
            if label == "Grand Total":
                pdf.set_fill_color(239, 246, 255)
                pdf.set_text_color(29, 78, 216)
                fill = True
            elif label == "Balance Due":
                pdf.set_fill_color(248, 250, 252)
                pdf.set_text_color(185, 28, 28) if invoice.balance_paise > 0 else pdf.set_text_color(21, 128, 61)
                fill = True
            else:
                pdf.set_fill_color(255, 255, 255)
                pdf.set_text_color(51, 65, 85)
                fill = False

            pdf.set_draw_color(226, 232, 240)
            pdf.set_font(pdf.font_family_name, "B" if bold else "", 9.5 if bold else 9)
            pdf.cell(42, 6.5, pdf.safe_text(label), "B", 0, "L", fill=fill)
            pdf.cell(40, 6.5, pdf.safe_text(value), "B", 1, "R", fill=fill)

        pdf.set_y(max(left_y, pdf.get_y()) + 4)

    def generate_report_pdf(
        self,
        title: str,
        subtitle: str,
        headers: Sequence[str],
        rows: Sequence[Sequence[str]],
        summary_lines: Sequence[str],
        output_path: Path,
        settings: AppSettings,
    ) -> Path:
        try:
            resolved_out = safe_path_within(output_path.parent, output_path.name)
        except ValidationError as exc:
            raise PdfGenerationError(str(exc)) from exc

        try:
            pdf = _BasePdf(doc_title=title)
            pdf.add_page()
            pdf.set_fill_color(15, 23, 42)
            pdf.rect(12, 10, 186, 3, "F")
            pdf.set_xy(12, 16)
            if settings.business_name.strip():
                pdf.set_font(pdf.font_family_name, "B", 11)
                pdf.set_text_color(71, 85, 105)
                pdf.cell(186, 5.5, pdf.safe_text(settings.business_name.strip()), 0, 1, "L")

            pdf.set_font(pdf.font_family_name, "B", 15)
            pdf.set_text_color(15, 23, 42)
            pdf.cell(186, 7.5, pdf.safe_text(title), 0, 1, "L")

            pdf.set_font(pdf.font_family_name, "", 9)
            pdf.set_text_color(100, 116, 139)
            pdf.cell(186, 5, pdf.safe_text(subtitle), 0, 1, "L")
            pdf.ln(3)

            col_count = max(1, len(headers))
            col_width = 186.0 / col_count

            def draw_header() -> None:
                pdf.set_fill_color(15, 23, 42)
                pdf.set_text_color(255, 255, 255)
                pdf.set_font(pdf.font_family_name, "B", 8)
                pdf.set_x(12)
                for h in headers:
                    pdf.cell(col_width, 7, pdf.safe_text(str(h))[:28], 0, 0, "L", fill=True)
                pdf.ln(7)

            draw_header()
            if not rows:
                pdf.set_x(12)
                pdf.set_text_color(100, 116, 139)
                pdf.set_font(pdf.font_family_name, "", 9)
                pdf.cell(186, 9, "No matching records found for the selected filters.", 1, 1, "C")
            else:
                for idx, row in enumerate(rows):
                    pdf.set_font(pdf.font_family_name, "", 8)
                    wrapped_cols = [_wrap_text(pdf, str(cell), col_width - 2) for cell in row]
                    max_lines = max(len(w) for w in wrapped_cols) if wrapped_cols else 1
                    row_h = max(6.5, max_lines * 4.2 + 2)
                    if pdf.get_y() + row_h > 268:
                        pdf.add_page()
                        draw_header()

                    y0 = pdf.get_y()
                    if idx % 2 == 1:
                        pdf.set_fill_color(248, 250, 252)
                    else:
                        pdf.set_fill_color(255, 255, 255)
                    pdf.set_draw_color(226, 232, 240)
                    pdf.rect(12, y0, 186, row_h, "DF")
                    pdf.set_text_color(15, 23, 42)
                    for c_idx, lines in enumerate(wrapped_cols):
                        x = 12 + c_idx * col_width + 1
                        for l_idx, line in enumerate(lines):
                            pdf.set_xy(x, y0 + 1 + l_idx * 4.2)
                            pdf.cell(col_width - 2, 4.2, line, 0, 0, "L")
                    pdf.set_y(y0 + row_h)

            if summary_lines:
                pdf.ln(5)
                if pdf.get_y() + len(summary_lines) * 6 + 6 > 272:
                    pdf.add_page()
                pdf.set_font(pdf.font_family_name, "B", 9.5)
                pdf.set_text_color(15, 23, 42)
                for line in summary_lines:
                    pdf.set_x(12)
                    pdf.cell(186, 6, pdf.safe_text(line), 0, 1, "L")

            return _write_pdf_atomically(pdf, resolved_out)
        except PdfGenerationError:
            raise
        except Exception as exc:
            logger.exception("Report PDF generation failed for %s", title)
            raise PdfGenerationError(f"Could not generate report PDF: {exc}") from exc
