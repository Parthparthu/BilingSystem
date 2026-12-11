"""Invoices view: Invoice Registry and itemized New Invoice Builder."""
from __future__ import annotations

import os
import subprocess
import tkinter as tk
from datetime import date, timedelta
from pathlib import Path
from tkinter import ttk
from typing import Callable

from app.models import Customer, InvoiceItemInput, Product, TAX_MODE_LABELS, TAX_MODES
from app.services.customer_service import CustomerService
from app.services.invoice_service import InvoicePreview, InvoiceService
from app.services.payment_service import PaymentService
from app.services.product_service import ProductService
from app.services.settings_service import SettingsService
from app.ui.components.dialogs import InvoiceDetailDialog, InvoicePreviewDialog
from app.ui.components.widgets import Card, DataTable, SearchBar, format_status_label
from app.ui.theme import COLORS, FONTS
from app.utils.currency import bps_to_percent, format_inr, paise_to_rupees, rupees_to_paise


def _open_file_in_os(path: Path) -> None:
    if os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif os.name == "posix":
        subprocess.Popen(["xdg-open", str(path)])


class InvoicesView(tk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        invoice_service: InvoiceService,
        customer_service: CustomerService,
        product_service: ProductService,
        payment_service: PaymentService,
        settings_service: SettingsService,
        notify: Callable[[str, str], None],
        on_record_payment: Callable[[int], None],
        on_data_changed: Callable[[], None],
    ) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.invoice_service = invoice_service
        self.customer_service = customer_service
        self.product_service = product_service
        self.payment_service = payment_service
        self.settings_service = settings_service
        self.notify = notify
        self.on_record_payment = on_record_payment
        self.on_data_changed = on_data_changed

        self._customers_map: dict[str, Customer] = {}
        self._products_map: dict[str, Product] = {}
        self._draft_items: list[dict] = []

        self._build_ui()

    def _build_ui(self) -> None:
        self.notebook = ttk.Notebook(self, style="App.TNotebook")
        self.notebook.pack(fill="both", expand=True, padx=20, pady=(14, 20))

        self.registry_tab = ttk.Frame(self.notebook, style="TFrame")
        self.builder_tab = ttk.Frame(self.notebook, style="TFrame")
        self.notebook.add(self.registry_tab, text="Invoice Registry")
        self.notebook.add(self.builder_tab, text="+ Create New Invoice")

        self._build_registry_tab()
        self._build_builder_tab()

    def _build_registry_tab(self) -> None:
        toolbar = Card(self.registry_tab, padding=12)
        toolbar.pack(fill="x", pady=(12, 10))
        row = tk.Frame(toolbar.body, bg=COLORS["surface"])
        row.pack(fill="x")

        self.search_bar = SearchBar(row, placeholder="Search invoice # or customer...", on_change=lambda _q: self.refresh_registry())
        self.search_bar.pack(side="left", fill="x", expand=True, padx=(0, 12))

        self.status_var = tk.StringVar(value="All")
        status_cb = ttk.Combobox(
            row,
            textvariable=self.status_var,
            values=["All", "Unpaid", "Partially Paid", "Paid", "Overdue"],
            state="readonly",
            width=15,
        )
        status_cb.pack(side="left", padx=(0, 12))
        status_cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh_registry())

        ttk.Button(row, text="+ New Invoice", style="Primary.TButton", command=self.open_new_invoice_builder).pack(side="right")

        actions = tk.Frame(self.registry_tab, bg=COLORS["bg"])
        actions.pack(fill="x", pady=(0, 8))
        self.btn_detail = ttk.Button(actions, text="View Details", style="Secondary.TButton", command=self.view_selected_invoice)
        self.btn_detail.pack(side="left", padx=(0, 8))
        self.btn_pay = ttk.Button(actions, text="Record Payment", style="Success.TButton", command=self.pay_selected_invoice)
        self.btn_pay.pack(side="left", padx=(0, 8))
        self.btn_pdf = ttk.Button(actions, text="Generate / Refresh PDF", style="Secondary.TButton", command=self.export_selected_pdf)
        self.btn_pdf.pack(side="left", padx=(0, 8))
        self.btn_open_pdf = ttk.Button(actions, text="Open PDF", style="Secondary.TButton", command=self.open_selected_pdf)
        self.btn_open_pdf.pack(side="left")

        self.registry_table = DataTable(
            self.registry_tab,
            columns=[
                ("num", "Invoice #", 105, "w"),
                ("date", "Issue Date", 105, "w"),
                ("due", "Due Date", 100, "w"),
                ("cust", "Customer", 180, "w"),
                ("total", "Total", 115, "e"),
                ("paid", "Paid", 115, "e"),
                ("balance", "Balance", 115, "e"),
                ("status", "Status", 125, "center"),
            ],
            empty_title="No invoices found",
            empty_message="Create a new invoice or adjust your status/search filters.",
            on_select=lambda _p: self._update_registry_buttons(),
            on_double_click=lambda inv_id: self.open_invoice_detail(inv_id),
        )
        self.registry_table.pack(fill="both", expand=True)
        self._update_registry_buttons()

    def _build_builder_tab(self) -> None:
        container = tk.Frame(self.builder_tab, bg=COLORS["bg"])
        container.pack(fill="both", expand=True, pady=(12, 0))
        container.grid_columnconfigure(0, weight=3)
        container.grid_columnconfigure(1, weight=2)
        container.grid_rowconfigure(1, weight=1)

        # Top Metadata Card
        meta_card = Card(container, padding=14)
        meta_card.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        meta = tk.Frame(meta_card.body, bg=COLORS["surface"])
        meta.pack(fill="x")
        for col in range(4):
            meta.grid_columnconfigure(col, weight=1)

        ttk.Label(meta, text="Customer *", style="FieldLabel.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 10))
        ttk.Label(meta, text="Issue Date (YYYY-MM-DD)", style="FieldLabel.TLabel").grid(row=0, column=1, sticky="w", padx=(0, 10))
        ttk.Label(meta, text="Due Date (YYYY-MM-DD)", style="FieldLabel.TLabel").grid(row=0, column=2, sticky="w", padx=(0, 10))
        ttk.Label(meta, text="Tax Treatment", style="FieldLabel.TLabel").grid(row=0, column=3, sticky="w")

        self.builder_cust_var = tk.StringVar()
        self.builder_cust_cb = ttk.Combobox(meta, textvariable=self.builder_cust_var, state="readonly")
        self.builder_cust_cb.grid(row=1, column=0, sticky="ew", padx=(0, 10), pady=(4, 0))

        self.issue_date_var = tk.StringVar(value=date.today().isoformat())
        ttk.Entry(meta, textvariable=self.issue_date_var).grid(row=1, column=1, sticky="ew", padx=(0, 10), pady=(4, 0))

        self.due_date_var = tk.StringVar(value=(date.today() + timedelta(days=15)).isoformat())
        ttk.Entry(meta, textvariable=self.due_date_var).grid(row=1, column=2, sticky="ew", padx=(0, 10), pady=(4, 0))

        self.tax_mode_var = tk.StringVar()
        tax_labels = [TAX_MODE_LABELS[m] for m in TAX_MODES]
        self.tax_mode_cb = ttk.Combobox(meta, textvariable=self.tax_mode_var, values=tax_labels, state="readonly")
        self.tax_mode_cb.grid(row=1, column=3, sticky="ew", pady=(4, 0))
        self.tax_mode_cb.bind("<<ComboboxSelected>>", lambda _e: self._recalculate_preview())

        # Left column: Add Line Item + Line Items Table
        left_card = Card(container, padding=14)
        left_card.grid(row=1, column=0, sticky="nsew", padx=(0, 10))

        tk.Label(left_card.body, text="Line Items", bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h3"], anchor="w").pack(fill="x", pady=(0, 8))

        add_bar = tk.Frame(left_card.body, bg=COLORS["surface_muted"], padx=10, pady=10)
        add_bar.pack(fill="x", pady=(0, 10))
        add_bar.grid_columnconfigure(0, weight=3)
        add_bar.grid_columnconfigure(1, weight=1)
        add_bar.grid_columnconfigure(2, weight=1)

        ttk.Label(add_bar, text="Product", style="FieldLabel.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 8))
        ttk.Label(add_bar, text="Qty", style="FieldLabel.TLabel").grid(row=0, column=1, sticky="w", padx=(0, 8))
        ttk.Label(add_bar, text="Unit Price Override (\u20b9)", style="FieldLabel.TLabel").grid(row=0, column=2, sticky="w", padx=(0, 8))

        self.prod_pick_var = tk.StringVar()
        self.prod_pick_cb = ttk.Combobox(add_bar, textvariable=self.prod_pick_var, state="readonly")
        self.prod_pick_cb.grid(row=1, column=0, sticky="ew", padx=(0, 8), pady=(4, 0))
        self.prod_pick_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_product_selected())

        self.qty_var = tk.StringVar(value="1")
        ttk.Entry(add_bar, textvariable=self.qty_var, width=8).grid(row=1, column=1, sticky="ew", padx=(0, 8), pady=(4, 0))

        self.unit_price_var = tk.StringVar()
        ttk.Entry(add_bar, textvariable=self.unit_price_var, width=12).grid(row=1, column=2, sticky="ew", padx=(0, 8), pady=(4, 0))

        ttk.Button(add_bar, text="+ Add Item", style="Primary.TButton", command=self._add_draft_item).grid(row=1, column=3, pady=(4, 0))

        self.draft_table = DataTable(
            left_card.body,
            columns=[
                ("name", "Product", 200, "w"),
                ("qty", "Qty", 55, "e"),
                ("unit", "Unit Price", 95, "e"),
                ("tax_rate", "Tax %", 65, "e"),
                ("tax", "Tax", 85, "e"),
                ("total", "Line Total", 105, "e"),
            ],
            empty_title="No line items added",
            empty_message="Select a product above and click '+ Add Item' to build this invoice.",
            height=9,
        )
        self.draft_table.pack(fill="both", expand=True)

        item_btns = tk.Frame(left_card.body, bg=COLORS["surface"])
        item_btns.pack(fill="x", pady=(8, 0))
        ttk.Button(item_btns, text="+1 Qty", style="Secondary.TButton", command=lambda: self._adjust_qty(1)).pack(side="left", padx=(0, 6))
        ttk.Button(item_btns, text="-1 Qty", style="Secondary.TButton", command=lambda: self._adjust_qty(-1)).pack(side="left", padx=(0, 6))
        ttk.Button(item_btns, text="Remove Item", style="Danger.TButton", command=self._remove_draft_item).pack(side="left")
        ttk.Button(item_btns, text="Clear All", style="Secondary.TButton", command=self._clear_draft).pack(side="right")

        # Right column: Discount, Notes, Live Summary & Actions
        right_card = Card(container, padding=14)
        right_card.grid(row=1, column=1, sticky="nsew")

        tk.Label(right_card.body, text="Summary & Confirmation", bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h3"], anchor="w").pack(fill="x", pady=(0, 10))

        ttk.Label(right_card.body, text="Invoice Discount (\u20b9)", style="FieldLabel.TLabel").pack(anchor="w")
        self.discount_var = tk.StringVar(value="0.00")
        disc_entry = ttk.Entry(right_card.body, textvariable=self.discount_var)
        disc_entry.pack(fill="x", pady=(4, 10))
        disc_entry.bind("<KeyRelease>", lambda _e: self._recalculate_preview())

        ttk.Label(right_card.body, text="Notes (Optional)", style="FieldLabel.TLabel").pack(anchor="w")
        self.notes_var = tk.StringVar()
        ttk.Entry(right_card.body, textvariable=self.notes_var).pack(fill="x", pady=(4, 12))

        self.summary_box = tk.Frame(right_card.body, bg=COLORS["surface_muted"], highlightbackground=COLORS["border"], highlightthickness=1)
        self.summary_box.pack(fill="x", pady=(0, 14))
        self.summary_inner = tk.Frame(self.summary_box, bg=COLORS["surface_muted"])
        self.summary_inner.pack(fill="x", padx=14, pady=12)

        self.lbl_subtotal = self._summary_row("Subtotal")
        self.lbl_discount = self._summary_row("Discount")
        self.lbl_taxable = self._summary_row("Taxable Amount")
        self.lbl_tax_1 = self._summary_row("CGST")
        self.lbl_tax_2 = self._summary_row("SGST")
        self.lbl_total = self._summary_row("Grand Total", emphasize=True)

        self.builder_error_lbl = tk.Label(
            right_card.body,
            text="",
            bg=COLORS["surface"],
            fg=COLORS["error"],
            font=FONTS["caption_bold"],
            wraplength=320,
            justify="left",
            anchor="w",
        )
        self.builder_error_lbl.pack(fill="x", pady=(0, 8))

        btn_stack = tk.Frame(right_card.body, bg=COLORS["surface"])
        btn_stack.pack(fill="x", side="bottom")
        ttk.Button(btn_stack, text="Preview Invoice", style="Secondary.TButton", command=self._preview_invoice).pack(fill="x", pady=(0, 8))
        ttk.Button(btn_stack, text="Confirm & Generate Invoice + PDF", style="Success.TButton", command=lambda: self._submit_invoice(generate_pdf=True)).pack(fill="x")

    def _summary_row(self, label: str, emphasize: bool = False) -> tuple[tk.Label, tk.Label]:
        row = tk.Frame(self.summary_inner, bg=COLORS["surface_muted"])
        row.pack(fill="x", pady=2)
        k_lbl = tk.Label(
            row,
            text=label,
            bg=COLORS["surface_muted"],
            fg=COLORS["primary"] if emphasize else COLORS["text_secondary"],
            font=FONTS["h3"] if emphasize else FONTS["body"],
        )
        k_lbl.pack(side="left")
        v_lbl = tk.Label(
            row,
            text=format_inr(0),
            bg=COLORS["surface_muted"],
            fg=COLORS["primary"] if emphasize else COLORS["text"],
            font=FONTS["h2"] if emphasize else FONTS["body_bold"],
        )
        v_lbl.pack(side="right")
        return k_lbl, v_lbl

    def open_new_invoice_builder(self) -> None:
        self.notebook.select(self.builder_tab)
        self.refresh_builder_sources()

    def refresh(self) -> None:
        self.refresh_registry()
        self.refresh_builder_sources()

    def refresh_registry(self) -> None:
        invoices = self.invoice_service.list_invoices(
            search=self.search_bar.get(),
            status_filter=self.status_var.get(),
        )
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
                        inv.customer_name,
                        format_inr(inv.total_paise),
                        format_inr(inv.paid_paise),
                        format_inr(inv.balance_paise),
                        format_status_label(inv.effective_status),
                    ),
                    inv.id,
                    tag,
                )
            )
        self.registry_table.set_rows(rows)
        self._update_registry_buttons()

    def refresh_builder_sources(self) -> None:
        customers = self.customer_service.list_customers(active_filter="active")
        self._customers_map = {f"{c.name} ({c.contact}) [#{c.id}]": c for c in customers}
        cust_labels = list(self._customers_map.keys())
        self.builder_cust_cb.configure(values=cust_labels)
        if self.builder_cust_var.get() not in self._customers_map:
            self.builder_cust_var.set(cust_labels[0] if cust_labels else "")

        products = self.product_service.list_products(active_filter="active")
        self._products_map = {
            f"{p.name} ({format_inr(p.price_paise)} | {bps_to_percent(p.tax_rate_bps):.0f}% GST) [#{p.id}]": p
            for p in products
        }
        prod_labels = list(self._products_map.keys())
        self.prod_pick_cb.configure(values=prod_labels)
        if self.prod_pick_var.get() not in self._products_map:
            self.prod_pick_var.set(prod_labels[0] if prod_labels else "")
            self._on_product_selected()

        settings = self.settings_service.get_settings()
        if not self.tax_mode_var.get():
            self.tax_mode_var.set(TAX_MODE_LABELS.get(settings.default_tax_mode, TAX_MODE_LABELS["CGST_SGST"]))
        self._recalculate_preview()

    def _on_product_selected(self) -> None:
        prod = self._products_map.get(self.prod_pick_var.get())
        if prod:
            self.unit_price_var.set(f"{paise_to_rupees(prod.price_paise):.2f}")

    def _selected_tax_mode_code(self) -> str:
        rev_map = {label: code for code, label in TAX_MODE_LABELS.items()}
        return rev_map.get(self.tax_mode_var.get(), "CGST_SGST")

    def _add_draft_item(self) -> None:
        self.builder_error_lbl.configure(text="")
        prod = self._products_map.get(self.prod_pick_var.get())
        if not prod or prod.id is None:
            self.builder_error_lbl.configure(text="Please select an active product first.")
            return
        try:
            qty = int(self.qty_var.get().strip())
            if qty <= 0:
                raise ValueError
        except ValueError:
            self.builder_error_lbl.configure(text="Quantity must be a positive whole number.")
            return

        try:
            unit_paise = rupees_to_paise(self.unit_price_var.get(), "Unit price")
            if unit_paise <= 0:
                raise ValueError("Unit price must be greater than \u20b90.00.")
        except ValueError as exc:
            self.builder_error_lbl.configure(text=str(exc))
            return

        # Merge if same product + same unit price already in draft
        for item in self._draft_items:
            if item["product_id"] == prod.id and item["unit_price_paise"] == unit_paise:
                item["quantity"] += qty
                break
        else:
            self._draft_items.append(
                {
                    "product_id": prod.id,
                    "quantity": qty,
                    "unit_price_paise": unit_paise,
                    "tax_rate_bps": prod.tax_rate_bps,
                }
            )
        self.qty_var.set("1")
        self._recalculate_preview()

    def _adjust_qty(self, delta: int) -> None:
        idx = self.draft_table.selected_payload()
        if idx is None or not (0 <= idx < len(self._draft_items)):
            return
        new_qty = self._draft_items[idx]["quantity"] + delta
        if new_qty <= 0:
            self._draft_items.pop(idx)
        else:
            self._draft_items[idx]["quantity"] = new_qty
        self._recalculate_preview()

    def _remove_draft_item(self) -> None:
        idx = self.draft_table.selected_payload()
        if idx is None or not (0 <= idx < len(self._draft_items)):
            return
        self._draft_items.pop(idx)
        self._recalculate_preview()

    def _clear_draft(self) -> None:
        self._draft_items.clear()
        self.discount_var.set("0.00")
        self.notes_var.set("")
        self.builder_error_lbl.configure(text="")
        self._recalculate_preview()

    def _build_current_preview(self) -> InvoicePreview | None:
        cust = self._customers_map.get(self.builder_cust_var.get())
        if not cust or cust.id is None or not self._draft_items:
            return None
        items_in = [
            InvoiceItemInput(
                product_id=it["product_id"],
                quantity=it["quantity"],
                unit_price_paise=it["unit_price_paise"],
                tax_rate_bps=it["tax_rate_bps"],
            )
            for it in self._draft_items
        ]
        return self.invoice_service.build_preview(
            customer_id=cust.id,
            items_input=items_in,
            tax_mode=self._selected_tax_mode_code(),
            discount_rupees=self.discount_var.get() or "0",
            issue_date=self.issue_date_var.get(),
            due_date=self.due_date_var.get(),
            notes=self.notes_var.get(),
        )

    def _recalculate_preview(self) -> None:
        self.builder_error_lbl.configure(text="")
        if not self._draft_items:
            self.draft_table.set_rows([])
            for lbl_pair in (self.lbl_subtotal, self.lbl_discount, self.lbl_taxable, self.lbl_tax_1, self.lbl_tax_2, self.lbl_total):
                lbl_pair[1].configure(text=format_inr(0))
            return

        try:
            preview = self._build_current_preview()
        except Exception as exc:
            self.builder_error_lbl.configure(text=str(exc))
            return

        if preview is None:
            return

        self.draft_table.set_rows(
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

        self.lbl_subtotal[1].configure(text=format_inr(preview.subtotal_paise))
        self.lbl_discount[1].configure(text=f"- {format_inr(preview.discount_paise)}")
        self.lbl_taxable[1].configure(text=format_inr(preview.taxable_paise))
        if preview.tax_mode == "CGST_SGST":
            self.lbl_tax_1[0].configure(text="CGST")
            self.lbl_tax_1[1].configure(text=format_inr(preview.cgst_paise))
            self.lbl_tax_2[0].configure(text="SGST")
            self.lbl_tax_2[1].configure(text=format_inr(preview.sgst_paise))
        elif preview.tax_mode == "IGST":
            self.lbl_tax_1[0].configure(text="IGST")
            self.lbl_tax_1[1].configure(text=format_inr(preview.igst_paise))
            self.lbl_tax_2[0].configure(text="SGST / Other")
            self.lbl_tax_2[1].configure(text=format_inr(0))
        else:
            self.lbl_tax_1[0].configure(text="Tax")
            self.lbl_tax_1[1].configure(text=format_inr(0))
            self.lbl_tax_2[0].configure(text="")
            self.lbl_tax_2[1].configure(text="")

        self.lbl_total[1].configure(text=format_inr(preview.total_paise))

    def _preview_invoice(self) -> None:
        try:
            preview = self._build_current_preview()
            if preview is None:
                self.builder_error_lbl.configure(text="Select a customer and add at least one line item.")
                return
        except Exception as exc:
            self.builder_error_lbl.configure(text=str(exc))
            return

        dlg = InvoicePreviewDialog(self, preview)
        if dlg.confirmed:
            self._submit_invoice(generate_pdf=True)

    def _submit_invoice(self, generate_pdf: bool = True) -> None:
        cust = self._customers_map.get(self.builder_cust_var.get())
        if not cust or cust.id is None:
            self.builder_error_lbl.configure(text="Please select a customer.")
            return
        if not self._draft_items:
            self.builder_error_lbl.configure(text="Add at least one line item.")
            return
        try:
            items_in = [
                InvoiceItemInput(
                    product_id=it["product_id"],
                    quantity=it["quantity"],
                    unit_price_paise=it["unit_price_paise"],
                    tax_rate_bps=it["tax_rate_bps"],
                )
                for it in self._draft_items
            ]
            created = self.invoice_service.create_invoice(
                customer_id=cust.id,
                items_input=items_in,
                tax_mode=self._selected_tax_mode_code(),
                discount_rupees=self.discount_var.get() or "0",
                issue_date=self.issue_date_var.get(),
                due_date=self.due_date_var.get(),
                notes=self.notes_var.get(),
                generate_pdf=generate_pdf,
            )
            self._clear_draft()
            self.notebook.select(self.registry_tab)
            self.on_data_changed()
            self.notify(f"Invoice {created.invoice_number} created ({format_inr(created.total_paise)}) and PDF saved.", "success")
        except Exception as exc:
            self.builder_error_lbl.configure(text=str(exc))
            self.notify(f"Invoice creation failed: {exc}", "error")

    def _update_registry_buttons(self) -> None:
        inv_id = self.registry_table.selected_payload()
        has_sel = inv_id is not None
        for btn in (self.btn_detail, self.btn_pay, self.btn_pdf, self.btn_open_pdf):
            if has_sel:
                btn.state(["!disabled"])
            else:
                btn.state(["disabled"])

    def view_selected_invoice(self) -> None:
        inv_id = self.registry_table.selected_payload()
        if inv_id is not None:
            self.open_invoice_detail(inv_id)

    def open_invoice_detail(self, invoice_id: int) -> None:
        invoice = self.invoice_service.get_invoice(invoice_id)
        payments = self.payment_service.list_payments(invoice_id=invoice_id)
        InvoiceDetailDialog(
            self,
            invoice=invoice,
            payments=payments,
            on_export_pdf=self._export_pdf_by_id,
            on_record_payment=self.on_record_payment,
        )

    def pay_selected_invoice(self) -> None:
        inv_id = self.registry_table.selected_payload()
        if inv_id is not None:
            self.on_record_payment(inv_id)

    def export_selected_pdf(self) -> None:
        inv_id = self.registry_table.selected_payload()
        if inv_id is not None:
            self._export_pdf_by_id(inv_id)

    def _export_pdf_by_id(self, invoice_id: int) -> None:
        try:
            pdf_path = self.invoice_service.export_invoice_pdf(invoice_id)
            self.refresh_registry()
            self.notify(f"PDF exported to {pdf_path.name}.", "success")
        except Exception as exc:
            self.notify(f"PDF export failed: {exc}", "error")

    def open_selected_pdf(self) -> None:
        inv_id = self.registry_table.selected_payload()
        if inv_id is None:
            return
        inv = self.invoice_service.get_invoice(inv_id)
        pdf_path = Path(inv.pdf_path) if inv.pdf_path else None
        if not pdf_path or not pdf_path.is_file():
            try:
                pdf_path = self.invoice_service.export_invoice_pdf(inv_id)
                self.refresh_registry()
            except Exception as exc:
                self.notify(f"Could not generate PDF: {exc}", "error")
                return
        try:
            _open_file_in_os(pdf_path)
        except Exception as exc:
            self.notify(f"Could not open PDF viewer: {exc}", "error")
