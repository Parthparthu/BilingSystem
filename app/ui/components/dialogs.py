"""Modal dialogs for customers, products, invoice preview/detail, payments, and confirmations."""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import ttk
from typing import Callable, Sequence

from app.models import Customer, Invoice, PAYMENT_METHODS, Product, TAX_MODE_LABELS
from app.services.invoice_service import InvoicePreview
from app.ui.components.widgets import DataTable, format_status_label
from app.ui.theme import COLORS, FONTS
from app.utils.currency import bps_to_percent, format_inr, paise_to_rupees


def _center_modal(win: tk.Toplevel, parent: tk.Misc, width: int, height: int) -> None:
    win.transient(parent.winfo_toplevel())
    win.grab_set()
    win.resizable(True, True)
    win.minsize(min(width, 420), min(height, 320))
    px = parent.winfo_rootx()
    py = parent.winfo_rooty()
    pw = parent.winfo_width() or 1000
    ph = parent.winfo_height() or 700
    x = max(20, px + (pw - width) // 2)
    y = max(20, py + (ph - height) // 2)
    win.geometry(f"{width}x{height}+{x}+{y}")


class ConfirmDialog(tk.Toplevel):
    """Accessible confirmation dialog for destructive or high-impact operations."""

    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        message: str,
        confirm_text: str = "Confirm",
        destructive: bool = False,
    ) -> None:
        super().__init__(parent)
        self.result = False
        self.title(title)
        self.configure(bg=COLORS["surface"])
        _center_modal(self, parent, 440, 200)

        body = tk.Frame(self, bg=COLORS["surface"])
        body.pack(fill="both", expand=True, padx=20, pady=18)

        tk.Label(body, text=title, bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h2"], anchor="w").pack(fill="x")
        tk.Label(body, text=message, bg=COLORS["surface"], fg=COLORS["text_secondary"], font=FONTS["body"], wraplength=390, justify="left", anchor="w").pack(fill="x", pady=(8, 18))

        btn_row = tk.Frame(body, bg=COLORS["surface"])
        btn_row.pack(fill="x", side="bottom")
        ttk.Button(btn_row, text="Cancel", style="Secondary.TButton", command=self._cancel).pack(side="right", padx=(8, 0))
        ttk.Button(
            btn_row,
            text=confirm_text,
            style="Danger.TButton" if destructive else "Primary.TButton",
            command=self._confirm,
        ).pack(side="right")

        self.bind("<Escape>", lambda _e: self._cancel())
        self.wait_window(self)

    def _confirm(self) -> None:
        self.result = True
        self.destroy()

    def _cancel(self) -> None:
        self.result = False
        self.destroy()


class CustomerDialog(tk.Toplevel):
    """Add or edit a customer record with inline validation feedback."""

    def __init__(
        self,
        parent: tk.Misc,
        on_save: Callable[[dict], None],
        customer: Customer | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_save = on_save
        self._customer = customer
        self.saved = False
        self.title("Edit Customer" if customer else "Add Customer")
        self.configure(bg=COLORS["surface"])
        _center_modal(self, parent, 480, 440)

        wrap = tk.Frame(self, bg=COLORS["surface"])
        wrap.pack(fill="both", expand=True, padx=20, pady=16)

        tk.Label(wrap, text=self.title(), bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h2"], anchor="w").pack(fill="x", pady=(0, 10))

        self.error_lbl = tk.Label(wrap, text="", bg=COLORS["error_bg"], fg=COLORS["error"], font=FONTS["caption_bold"], anchor="w", wraplength=420, padx=10, pady=6)

        form = tk.Frame(wrap, bg=COLORS["surface"])
        form.pack(fill="both", expand=True)
        form.grid_columnconfigure(1, weight=1)

        self.name_var = tk.StringVar(value=customer.name if customer else "")
        self.contact_var = tk.StringVar(value=customer.contact if customer else "")
        self.email_var = tk.StringVar(value=customer.email if customer else "")
        self.address_var = tk.StringVar(value=customer.address if customer else "")
        self.gstin_var = tk.StringVar(value=customer.gstin if customer else "")

        fields = [
            ("Full Name *", self.name_var),
            ("10-Digit Contact *", self.contact_var),
            ("Email Address", self.email_var),
            ("Address", self.address_var),
            ("GSTIN (Optional)", self.gstin_var),
        ]
        first_entry = None
        for idx, (label, var) in enumerate(fields):
            ttk.Label(form, text=label, style="FieldLabel.TLabel").grid(row=idx, column=0, sticky="w", pady=7, padx=(0, 12))
            ent = ttk.Entry(form, textvariable=var)
            ent.grid(row=idx, column=1, sticky="ew", pady=7)
            if first_entry is None:
                first_entry = ent

        btns = tk.Frame(wrap, bg=COLORS["surface"])
        btns.pack(fill="x", side="bottom", pady=(14, 0))
        ttk.Button(btns, text="Cancel", style="Secondary.TButton", command=self.destroy).pack(side="right", padx=(8, 0))
        ttk.Button(btns, text="Save Customer", style="Primary.TButton", command=self._submit).pack(side="right")

        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", lambda _e: self._submit())
        if first_entry:
            first_entry.focus_set()

    def _submit(self) -> None:
        try:
            self._on_save(
                {
                    "name": self.name_var.get(),
                    "contact": self.contact_var.get(),
                    "email": self.email_var.get(),
                    "address": self.address_var.get(),
                    "gstin": self.gstin_var.get(),
                }
            )
            self.saved = True
            self.destroy()
        except Exception as exc:
            self.error_lbl.configure(text=str(exc))
            self.error_lbl.pack(fill="x", pady=(0, 10), after=self.winfo_children()[0].winfo_children()[0])


class ProductDialog(tk.Toplevel):
    """Add or edit a product catalog item."""

    def __init__(
        self,
        parent: tk.Misc,
        on_save: Callable[[dict], None],
        product: Product | None = None,
        default_tax_percent: str = "18.00",
    ) -> None:
        super().__init__(parent)
        self._on_save = on_save
        self.saved = False
        self.title("Edit Product" if product else "Add Product")
        self.configure(bg=COLORS["surface"])
        _center_modal(self, parent, 490, 470)

        wrap = tk.Frame(self, bg=COLORS["surface"])
        wrap.pack(fill="both", expand=True, padx=20, pady=16)

        self.heading_lbl = tk.Label(wrap, text=self.title(), bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h2"], anchor="w")
        self.heading_lbl.pack(fill="x", pady=(0, 10))
        self.error_lbl = tk.Label(wrap, text="", bg=COLORS["error_bg"], fg=COLORS["error"], font=FONTS["caption_bold"], anchor="w", wraplength=430, padx=10, pady=6)

        form = tk.Frame(wrap, bg=COLORS["surface"])
        form.pack(fill="both", expand=True)
        form.grid_columnconfigure(1, weight=1)

        self.name_var = tk.StringVar(value=product.name if product else "")
        self.sku_var = tk.StringVar(value=product.sku if product else "")
        self.cat_var = tk.StringVar(value=product.category if product else "General")
        self.hsn_var = tk.StringVar(value=product.hsn_sac if product else "")
        self.price_var = tk.StringVar(value=f"{paise_to_rupees(product.price_paise):.2f}" if product else "")
        self.tax_var = tk.StringVar(value=f"{bps_to_percent(product.tax_rate_bps):.2f}" if product else default_tax_percent)
        self.active_var = tk.BooleanVar(value=product.is_active if product else True)

        fields = [
            ("Product Name *", self.name_var),
            ("Unit Price (₹) *", self.price_var),
            ("Category", self.cat_var),
            ("Tax Rate (%)", self.tax_var),
            ("SKU (Optional)", self.sku_var),
            ("HSN / SAC (Optional)", self.hsn_var),
        ]
        first_entry = None
        for idx, (label, var) in enumerate(fields):
            ttk.Label(form, text=label, style="FieldLabel.TLabel").grid(row=idx, column=0, sticky="w", pady=6, padx=(0, 12))
            ent = ttk.Entry(form, textvariable=var)
            ent.grid(row=idx, column=1, sticky="ew", pady=6)
            if first_entry is None:
                first_entry = ent

        if product is not None:
            ttk.Checkbutton(form, text="Active (available for new invoices)", variable=self.active_var).grid(row=len(fields), column=1, sticky="w", pady=8)

        btns = tk.Frame(wrap, bg=COLORS["surface"])
        btns.pack(fill="x", side="bottom", pady=(12, 0))
        ttk.Button(btns, text="Cancel", style="Secondary.TButton", command=self.destroy).pack(side="right", padx=(8, 0))
        ttk.Button(btns, text="Save Product", style="Primary.TButton", command=self._submit).pack(side="right")

        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", lambda _e: self._submit())
        if first_entry:
            first_entry.focus_set()

    def _submit(self) -> None:
        try:
            self._on_save(
                {
                    "name": self.name_var.get(),
                    "price": self.price_var.get(),
                    "category": self.cat_var.get(),
                    "tax_rate_percent": self.tax_var.get(),
                    "sku": self.sku_var.get(),
                    "hsn_sac": self.hsn_var.get(),
                    "is_active": self.active_var.get(),
                }
            )
            self.saved = True
            self.destroy()
        except Exception as exc:
            self.error_lbl.configure(text=str(exc))
            self.error_lbl.pack(fill="x", pady=(0, 10), after=self.heading_lbl)


class CustomerDetailDialog(tk.Toplevel):
    """Customer profile and full invoice history viewer."""

    def __init__(
        self,
        parent: tk.Misc,
        customer: Customer,
        invoices: Sequence[Invoice],
        on_open_invoice: Callable[[int], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.title(f"Customer Details — {customer.name}")
        self.configure(bg=COLORS["bg"])
        _center_modal(self, parent, 780, 540)

        wrap = tk.Frame(self, bg=COLORS["bg"])
        wrap.pack(fill="both", expand=True, padx=18, pady=16)

        header = tk.Frame(wrap, bg=COLORS["surface"], highlightbackground=COLORS["border"], highlightthickness=1)
        header.pack(fill="x", pady=(0, 12))
        inner = tk.Frame(header, bg=COLORS["surface"])
        inner.pack(fill="x", padx=16, pady=12)

        tk.Label(inner, text=customer.name, bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h2"]).pack(anchor="w")
        details = f"Contact: {customer.contact}"
        if customer.email:
            details += f"   |   Email: {customer.email}"
        if customer.gstin:
            details += f"   |   GSTIN: {customer.gstin}"
        tk.Label(inner, text=details, bg=COLORS["surface"], fg=COLORS["text_secondary"], font=FONTS["body"]).pack(anchor="w", pady=(3, 2))
        if customer.address:
            tk.Label(inner, text=f"Address: {customer.address}", bg=COLORS["surface"], fg=COLORS["text_muted"], font=FONTS["caption"]).pack(anchor="w")

        summary = (
            f"Invoices: {customer.invoice_count}   •   "
            f"Total Billed: {format_inr(customer.total_billed_paise)}   •   "
            f"Outstanding: {format_inr(customer.outstanding_paise)}"
        )
        tk.Label(inner, text=summary, bg=COLORS["surface"], fg=COLORS["primary"], font=FONTS["body_bold"]).pack(anchor="w", pady=(8, 0))

        table = DataTable(
            wrap,
            columns=[
                ("num", "Invoice #", 110, "w"),
                ("date", "Issue Date", 110, "w"),
                ("due", "Due Date", 100, "w"),
                ("total", "Total", 115, "e"),
                ("paid", "Paid", 115, "e"),
                ("bal", "Balance", 115, "e"),
                ("status", "Status", 120, "center"),
            ],
            empty_title="No invoices for this customer",
            empty_message="Invoices issued to this customer will appear here.",
            on_double_click=(lambda inv_id: on_open_invoice(inv_id)) if on_open_invoice else None,
        )
        table.pack(fill="both", expand=True)
        rows = []
        for inv in invoices:
            tag = {
                "Paid": "status_paid",
                "Overdue": "status_overdue",
                "Partially Paid": "status_partial",
            }.get(inv.effective_status)
            rows.append(
                (
                    (
                        inv.invoice_number,
                        inv.issue_date[:10],
                        inv.due_date[:10],
                        format_inr(inv.total_paise),
                        format_inr(inv.paid_paise),
                        format_inr(inv.balance_paise),
                        format_status_label(inv.effective_status),
                    ),
                    inv.id,
                    tag,
                )
            )
        table.set_rows(rows)

        footer = tk.Frame(wrap, bg=COLORS["bg"])
        footer.pack(fill="x", pady=(10, 0))
        ttk.Button(footer, text="Close", style="Secondary.TButton", command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda _e: self.destroy())


class InvoicePreviewDialog(tk.Toplevel):
    """Pre-confirmation invoice review modal."""

    def __init__(self, parent: tk.Misc, preview: InvoicePreview) -> None:
        super().__init__(parent)
        self.confirmed = False
        self.title("Invoice Preview — Review Before Confirming")
        self.configure(bg=COLORS["surface"])
        _center_modal(self, parent, 780, 600)

        wrap = tk.Frame(self, bg=COLORS["surface"])
        wrap.pack(fill="both", expand=True, padx=20, pady=16)

        tk.Label(wrap, text="Review Invoice Details", bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h2"], anchor="w").pack(fill="x")
        tk.Label(
            wrap,
            text=f"Customer: {preview.customer_name} ({preview.customer_contact})  •  Issue: {preview.issue_date[:10]}  •  Due: {preview.due_date}  •  Tax: {TAX_MODE_LABELS.get(preview.tax_mode, preview.tax_mode)}",
            bg=COLORS["surface"],
            fg=COLORS["text_secondary"],
            font=FONTS["body"],
            anchor="w",
        ).pack(fill="x", pady=(4, 12))

        table = DataTable(
            wrap,
            columns=[
                ("item", "Product", 240, "w"),
                ("qty", "Qty", 60, "e"),
                ("unit", "Unit Price", 110, "e"),
                ("tax_rate", "Tax %", 70, "e"),
                ("tax_amt", "Tax", 100, "e"),
                ("total", "Line Total", 120, "e"),
            ],
            height=9,
        )
        table.pack(fill="both", expand=True)
        table.set_rows(
            [
                (
                    (
                        it.product_name,
                        it.quantity,
                        format_inr(it.unit_price_paise),
                        f"{bps_to_percent(it.tax_rate_bps):.2f}%",
                        format_inr(it.line_tax_paise),
                        format_inr(it.line_total_paise),
                    ),
                    idx,
                    None,
                )
                for idx, it in enumerate(preview.items)
            ]
        )

        totals = tk.Frame(wrap, bg=COLORS["surface_muted"], highlightbackground=COLORS["border"], highlightthickness=1)
        totals.pack(fill="x", pady=(12, 10))
        t_inner = tk.Frame(totals, bg=COLORS["surface_muted"])
        t_inner.pack(fill="x", padx=14, pady=10)

        summary_pairs = [("Subtotal", format_inr(preview.subtotal_paise))]
        if preview.discount_paise > 0:
            summary_pairs.append(("Discount", f"- {format_inr(preview.discount_paise)}"))
            summary_pairs.append(("Taxable Value", format_inr(preview.taxable_paise)))
        if preview.cgst_paise or preview.sgst_paise:
            summary_pairs.append(("CGST", format_inr(preview.cgst_paise)))
            summary_pairs.append(("SGST", format_inr(preview.sgst_paise)))
        elif preview.igst_paise:
            summary_pairs.append(("IGST", format_inr(preview.igst_paise)))
        summary_pairs.append(("Grand Total", format_inr(preview.total_paise)))

        for k, v in summary_pairs:
            row = tk.Frame(t_inner, bg=COLORS["surface_muted"])
            row.pack(fill="x", pady=1)
            is_grand = k == "Grand Total"
            tk.Label(row, text=k, bg=COLORS["surface_muted"], fg=COLORS["primary"] if is_grand else COLORS["text_secondary"], font=FONTS["h3"] if is_grand else FONTS["body"]).pack(side="left")
            tk.Label(row, text=v, bg=COLORS["surface_muted"], fg=COLORS["primary"] if is_grand else COLORS["text"], font=FONTS["h3"] if is_grand else FONTS["body_bold"]).pack(side="right")

        btns = tk.Frame(wrap, bg=COLORS["surface"])
        btns.pack(fill="x", side="bottom", pady=(6, 0))
        ttk.Button(btns, text="Back to Edit", style="Secondary.TButton", command=self.destroy).pack(side="right", padx=(8, 0))
        ttk.Button(btns, text="Confirm & Generate Invoice", style="Success.TButton", command=self._confirm).pack(side="right")

        self.bind("<Escape>", lambda _e: self.destroy())
        self.wait_window(self)

    def _confirm(self) -> None:
        self.confirmed = True
        self.destroy()


class PaymentDialog(tk.Toplevel):
    """Record a payment against an invoice with balance awareness and inline validation."""

    def __init__(
        self,
        parent: tk.Misc,
        invoices: Sequence[Invoice],
        on_save: Callable[[dict], None],
        preselected_invoice_id: int | None = None,
    ) -> None:
        super().__init__(parent)
        self._invoices_by_label: dict[str, Invoice] = {}
        self._on_save = on_save
        self.saved = False

        self.title("Record Payment")
        self.configure(bg=COLORS["surface"])
        _center_modal(self, parent, 520, 480)

        wrap = tk.Frame(self, bg=COLORS["surface"])
        wrap.pack(fill="both", expand=True, padx=20, pady=16)

        self.heading_lbl = tk.Label(wrap, text="Record Payment", bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h2"], anchor="w")
        self.heading_lbl.pack(fill="x", pady=(0, 8))
        self.error_lbl = tk.Label(wrap, text="", bg=COLORS["error_bg"], fg=COLORS["error"], font=FONTS["caption_bold"], anchor="w", wraplength=460, padx=10, pady=6)

        open_invoices = [inv for inv in invoices if inv.balance_paise > 0]
        labels = []
        selected_label = ""
        for inv in open_invoices:
            lbl = f"{inv.invoice_number} — {inv.customer_name} (Due: {format_inr(inv.balance_paise)})"
            self._invoices_by_label[lbl] = inv
            labels.append(lbl)
            if preselected_invoice_id and inv.id == preselected_invoice_id:
                selected_label = lbl

        if not selected_label and labels:
            selected_label = labels[0]

        form = tk.Frame(wrap, bg=COLORS["surface"])
        form.pack(fill="both", expand=True)
        form.grid_columnconfigure(1, weight=1)

        self.inv_var = tk.StringVar(value=selected_label)
        self.amount_var = tk.StringVar()
        self.method_var = tk.StringVar(value=PAYMENT_METHODS[0])
        self.date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        self.ref_var = tk.StringVar()
        self.notes_var = tk.StringVar()

        ttk.Label(form, text="Invoice *", style="FieldLabel.TLabel").grid(row=0, column=0, sticky="w", pady=6, padx=(0, 12))
        self.inv_combo = ttk.Combobox(form, textvariable=self.inv_var, values=labels, state="readonly")
        self.inv_combo.grid(row=0, column=1, sticky="ew", pady=6)
        self.inv_combo.bind("<<ComboboxSelected>>", lambda _e: self._refresh_invoice_summary())

        self.info_lbl = tk.Label(form, text="", bg=COLORS["surface_muted"], fg=COLORS["text_secondary"], font=FONTS["caption"], anchor="w", padx=10, pady=8)
        self.info_lbl.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 8))

        ttk.Label(form, text="Amount (₹) *", style="FieldLabel.TLabel").grid(row=2, column=0, sticky="w", pady=6, padx=(0, 12))
        amt_row = tk.Frame(form, bg=COLORS["surface"])
        amt_row.grid(row=2, column=1, sticky="ew", pady=6)
        amt_row.grid_columnconfigure(0, weight=1)
        ttk.Entry(amt_row, textvariable=self.amount_var).grid(row=0, column=0, sticky="ew")
        ttk.Button(amt_row, text="Pay Full Balance", style="Secondary.TButton", command=self._fill_full).grid(row=0, column=1, padx=(8, 0))

        ttk.Label(form, text="Payment Method *", style="FieldLabel.TLabel").grid(row=3, column=0, sticky="w", pady=6, padx=(0, 12))
        ttk.Combobox(form, textvariable=self.method_var, values=list(PAYMENT_METHODS), state="readonly").grid(row=3, column=1, sticky="ew", pady=6)

        ttk.Label(form, text="Payment Date", style="FieldLabel.TLabel").grid(row=4, column=0, sticky="w", pady=6, padx=(0, 12))
        ttk.Entry(form, textvariable=self.date_var).grid(row=4, column=1, sticky="ew", pady=6)

        ttk.Label(form, text="Reference / UTR", style="FieldLabel.TLabel").grid(row=5, column=0, sticky="w", pady=6, padx=(0, 12))
        ttk.Entry(form, textvariable=self.ref_var).grid(row=5, column=1, sticky="ew", pady=6)

        ttk.Label(form, text="Notes", style="FieldLabel.TLabel").grid(row=6, column=0, sticky="w", pady=6, padx=(0, 12))
        ttk.Entry(form, textvariable=self.notes_var).grid(row=6, column=1, sticky="ew", pady=6)

        self._refresh_invoice_summary()

        btns = tk.Frame(wrap, bg=COLORS["surface"])
        btns.pack(fill="x", side="bottom", pady=(12, 0))
        ttk.Button(btns, text="Cancel", style="Secondary.TButton", command=self.destroy).pack(side="right", padx=(8, 0))
        self.submit_btn = ttk.Button(btns, text="Record Payment", style="Success.TButton", command=self._submit)
        self.submit_btn.pack(side="right")
        if not labels:
            self.submit_btn.state(["disabled"])

        self.bind("<Escape>", lambda _e: self.destroy())

    def _selected_invoice(self) -> Invoice | None:
        return self._invoices_by_label.get(self.inv_var.get())

    def _refresh_invoice_summary(self) -> None:
        inv = self._selected_invoice()
        if not inv:
            self.info_lbl.configure(text="No unpaid or partially paid invoices available.")
            return
        self.info_lbl.configure(
            text=(
                f"Total: {format_inr(inv.total_paise)}   •   Paid: {format_inr(inv.paid_paise)}   •   "
                f"Balance: {format_inr(inv.balance_paise)}   •   Status: {inv.effective_status}"
            )
        )

    def _fill_full(self) -> None:
        inv = self._selected_invoice()
        if inv:
            self.amount_var.set(f"{paise_to_rupees(inv.balance_paise):.2f}")

    def _submit(self) -> None:
        inv = self._selected_invoice()
        if not inv or inv.id is None:
            self._show_error("Please select an invoice with an outstanding balance.")
            return
        try:
            self._on_save(
                {
                    "invoice_id": inv.id,
                    "amount": self.amount_var.get(),
                    "method": self.method_var.get(),
                    "payment_date": self.date_var.get(),
                    "reference": self.ref_var.get(),
                    "notes": self.notes_var.get(),
                }
            )
            self.saved = True
            self.destroy()
        except Exception as exc:
            self._show_error(str(exc))

    def _show_error(self, msg: str) -> None:
        self.error_lbl.configure(text=msg)
        self.error_lbl.pack(fill="x", pady=(0, 8), after=self.heading_lbl)


class InvoiceDetailDialog(tk.Toplevel):
    """View invoice breakdown, payment history, and trigger PDF or payment actions."""

    def __init__(
        self,
        parent: tk.Misc,
        invoice: Invoice,
        payments: Sequence,
        on_export_pdf: Callable[[int], None],
        on_record_payment: Callable[[int], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.title(f"Invoice {invoice.invoice_number}")
        self.configure(bg=COLORS["bg"])
        _center_modal(self, parent, 820, 620)

        wrap = tk.Frame(self, bg=COLORS["bg"])
        wrap.pack(fill="both", expand=True, padx=18, pady=16)

        header = tk.Frame(wrap, bg=COLORS["surface"], highlightbackground=COLORS["border"], highlightthickness=1)
        header.pack(fill="x", pady=(0, 12))
        hi = tk.Frame(header, bg=COLORS["surface"])
        hi.pack(fill="x", padx=16, pady=12)

        top_row = tk.Frame(hi, bg=COLORS["surface"])
        top_row.pack(fill="x")
        tk.Label(top_row, text=f"{invoice.invoice_number} — {invoice.customer_name}", bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h2"]).pack(side="left")
        tk.Label(top_row, text=format_status_label(invoice.effective_status), bg=COLORS["surface"], fg=COLORS["primary"], font=FONTS["body_bold"]).pack(side="right")

        meta = (
            f"Contact: {invoice.customer_contact}  •  Issue: {invoice.issue_date[:10]}  •  "
            f"Due: {invoice.due_date[:10]}  •  Total: {format_inr(invoice.total_paise)}  •  "
            f"Paid: {format_inr(invoice.paid_paise)}  •  Balance: {format_inr(invoice.balance_paise)}"
        )
        tk.Label(hi, text=meta, bg=COLORS["surface"], fg=COLORS["text_secondary"], font=FONTS["body"], anchor="w").pack(fill="x", pady=(4, 0))
        if invoice.is_legacy and not invoice.items:
            tk.Label(hi, text="Legacy v1 invoice record (itemized lines were not persisted before v2).", bg=COLORS["surface"], fg=COLORS["warning"], font=FONTS["caption_bold"], anchor="w").pack(fill="x", pady=(4, 0))

        tk.Label(wrap, text="Line Items", bg=COLORS["bg"], fg=COLORS["text"], font=FONTS["h3"], anchor="w").pack(fill="x", pady=(2, 4))
        items_tbl = DataTable(
            wrap,
            columns=[
                ("name", "Product", 240, "w"),
                ("qty", "Qty", 60, "e"),
                ("unit", "Unit Price", 110, "e"),
                ("tax_rate", "Tax %", 70, "e"),
                ("tax", "Tax", 100, "e"),
                ("total", "Total", 120, "e"),
            ],
            empty_title="No itemized lines",
            empty_message="This invoice has no itemized line records.",
            height=7,
        )
        items_tbl.pack(fill="both", expand=True)
        items_tbl.set_rows(
            [
                (
                    (
                        it.product_name,
                        it.quantity,
                        format_inr(it.unit_price_paise),
                        f"{bps_to_percent(it.tax_rate_bps):.2f}%",
                        format_inr(it.line_tax_paise),
                        format_inr(it.line_total_paise),
                    ),
                    it.id,
                    None,
                )
                for it in invoice.items
            ]
        )

        tk.Label(wrap, text="Payments Recorded", bg=COLORS["bg"], fg=COLORS["text"], font=FONTS["h3"], anchor="w").pack(fill="x", pady=(10, 4))
        pay_tbl = DataTable(
            wrap,
            columns=[
                ("date", "Date", 150, "w"),
                ("method", "Method", 110, "w"),
                ("ref", "Reference", 150, "w"),
                ("amount", "Amount", 120, "e"),
                ("notes", "Notes", 200, "w"),
            ],
            empty_title="No payments recorded",
            empty_message="Payments applied to this invoice will appear here.",
            height=5,
        )
        pay_tbl.pack(fill="both", expand=True)
        pay_tbl.set_rows(
            [
                ((p.payment_date, p.method, p.reference or "—", format_inr(p.amount_paise), p.notes), p.id, "status_paid")
                for p in payments
            ]
        )

        btns = tk.Frame(wrap, bg=COLORS["bg"])
        btns.pack(fill="x", pady=(12, 0))
        ttk.Button(btns, text="Close", style="Secondary.TButton", command=self.destroy).pack(side="right", padx=(8, 0))
        ttk.Button(btns, text="Export / Regenerate PDF", style="Primary.TButton", command=lambda: on_export_pdf(invoice.id)).pack(side="right", padx=(8, 0))
        if on_record_payment and invoice.balance_paise > 0:
            ttk.Button(
                btns,
                text="Record Payment",
                style="Success.TButton",
                command=lambda: (self.destroy(), on_record_payment(invoice.id)),
            ).pack(side="right")

        self.bind("<Escape>", lambda _e: self.destroy())
