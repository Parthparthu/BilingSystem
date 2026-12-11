"""Payment management and payment history view."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from app.models import PAYMENT_METHODS
from app.services.invoice_service import InvoiceService
from app.services.payment_service import PaymentService
from app.ui.components.dialogs import PaymentDialog
from app.ui.components.widgets import Card, DataTable, SearchBar, StatCard
from app.ui.theme import COLORS
from app.utils.currency import format_inr


class PaymentsView(tk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        payment_service: PaymentService,
        invoice_service: InvoiceService,
        notify: Callable[[str, str], None],
        on_data_changed: Callable[[], None],
    ) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.payment_service = payment_service
        self.invoice_service = invoice_service
        self.notify = notify
        self.on_data_changed = on_data_changed
        self._build_ui()

    def _build_ui(self) -> None:
        kpi_row = tk.Frame(self, bg=COLORS["bg"])
        kpi_row.pack(fill="x", padx=20, pady=(16, 12))
        for col in range(3):
            kpi_row.grid_columnconfigure(col, weight=1, uniform="pkpi")

        self.card_total_collected = StatCard(kpi_row, "TOTAL COLLECTED", accent=COLORS["success"])
        self.card_total_collected.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        self.card_tx_count = StatCard(kpi_row, "PAYMENT TRANSACTIONS", accent=COLORS["primary"])
        self.card_tx_count.grid(row=0, column=1, sticky="nsew", padx=8)

        self.card_open_balance = StatCard(kpi_row, "OPEN RECEIVABLES", accent=COLORS["warning"])
        self.card_open_balance.grid(row=0, column=2, sticky="nsew", padx=(8, 0))

        toolbar = Card(self, padding=12)
        toolbar.pack(fill="x", padx=20, pady=(0, 12))
        row = tk.Frame(toolbar.body, bg=COLORS["surface"])
        row.pack(fill="x")

        self.search_bar = SearchBar(row, placeholder="Search invoice #, customer, reference...", on_change=lambda _q: self.refresh())
        self.search_bar.pack(side="left", fill="x", expand=True, padx=(0, 12))

        self.method_var = tk.StringVar(value="All")
        method_cb = ttk.Combobox(
            row,
            textvariable=self.method_var,
            values=["All", *PAYMENT_METHODS],
            state="readonly",
            width=15,
        )
        method_cb.pack(side="left", padx=(0, 12))
        method_cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

        ttk.Button(row, text="+ Record Payment", style="Success.TButton", command=lambda: self.open_record_dialog(None)).pack(side="right")

        self.table = DataTable(
            self,
            columns=[
                ("id", "ID", 55, "center"),
                ("date", "Payment Date", 145, "w"),
                ("inv", "Invoice #", 105, "w"),
                ("cust", "Customer", 185, "w"),
                ("method", "Method", 110, "w"),
                ("ref", "Reference", 140, "w"),
                ("amount", "Amount", 120, "e"),
                ("notes", "Notes", 180, "w"),
            ],
            empty_title="No payments found",
            empty_message="Record a payment against an unpaid or partially paid invoice.",
        )
        self.table.pack(fill="both", expand=True, padx=20, pady=(0, 20))

    def refresh(self) -> None:
        payments = self.payment_service.list_payments(
            search=self.search_bar.get(),
            method_filter=self.method_var.get(),
        )
        all_invoices = self.invoice_service.list_invoices()
        open_balance = sum(inv.balance_paise for inv in all_invoices)
        total_collected = sum(p.amount_paise for p in payments)

        self.card_total_collected.update_data(format_inr(total_collected), "Matching current filter")
        self.card_tx_count.update_data(str(len(payments)), "Verified transactions")
        self.card_open_balance.update_data(format_inr(open_balance), "Across unpaid/partial invoices")

        self.table.set_rows(
            [
                (
                    (
                        p.id,
                        p.payment_date,
                        p.invoice_number,
                        p.customer_name,
                        p.method,
                        p.reference or "-",
                        format_inr(p.amount_paise),
                        p.notes,
                    ),
                    p.id,
                    "status_paid",
                )
                for p in payments
            ]
        )

    def open_record_dialog(self, invoice_id: int | None = None) -> None:
        invoices = self.invoice_service.list_invoices()
        open_invs = [inv for inv in invoices if inv.balance_paise > 0]
        if not open_invs:
            self.notify("All existing invoices are already paid in full.", "info")
            return

        def save(data: dict) -> None:
            payment, updated_inv = self.payment_service.record_payment(**data)
            self.on_data_changed()
            self.notify(
                f"Recorded {format_inr(payment.amount_paise)} via {payment.method} for {updated_inv.invoice_number} "
                f"(Status: {updated_inv.effective_status}).",
                "success",
            )

        PaymentDialog(self, invoices=invoices, on_save=save, preselected_invoice_id=invoice_id)
