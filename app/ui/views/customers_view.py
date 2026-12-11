"""Customer directory, management, and invoice history view."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from app.models import Customer
from app.services.customer_service import CustomerService
from app.services.invoice_service import InvoiceService
from app.ui.components.dialogs import ConfirmDialog, CustomerDetailDialog, CustomerDialog
from app.ui.components.widgets import Card, DataTable, SearchBar, format_status_label
from app.ui.theme import COLORS
from app.utils.currency import format_inr


class CustomersView(tk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        customer_service: CustomerService,
        invoice_service: InvoiceService,
        notify: Callable[[str, str], None],
        on_open_invoice: Callable[[int], None],
    ) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.customer_service = customer_service
        self.invoice_service = invoice_service
        self.notify = notify
        self.on_open_invoice = on_open_invoice
        self._customers: dict[int, Customer] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        toolbar = Card(self, padding=12)
        toolbar.pack(fill="x", padx=20, pady=(16, 12))

        row = tk.Frame(toolbar.body, bg=COLORS["surface"])
        row.pack(fill="x")

        self.search_bar = SearchBar(row, placeholder="Search name, contact, email, GSTIN...", on_change=lambda _q: self.refresh())
        self.search_bar.pack(side="left", fill="x", expand=True, padx=(0, 12))

        self.filter_var = tk.StringVar(value="active")
        filter_cb = ttk.Combobox(
            row,
            textvariable=self.filter_var,
            values=["active", "archived", "all"],
            state="readonly",
            width=12,
        )
        filter_cb.pack(side="left", padx=(0, 12))
        filter_cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

        ttk.Button(row, text="+ Add Customer", style="Primary.TButton", command=self.add_customer).pack(side="right")

        action_bar = tk.Frame(self, bg=COLORS["bg"])
        action_bar.pack(fill="x", padx=20, pady=(0, 8))
        self.btn_view = ttk.Button(action_bar, text="View Details & History", style="Secondary.TButton", command=self.view_selected)
        self.btn_view.pack(side="left", padx=(0, 8))
        self.btn_edit = ttk.Button(action_bar, text="Edit", style="Secondary.TButton", command=self.edit_selected)
        self.btn_edit.pack(side="left", padx=(0, 8))
        self.btn_archive = ttk.Button(action_bar, text="Archive / Restore", style="Secondary.TButton", command=self.toggle_archive_selected)
        self.btn_archive.pack(side="left", padx=(0, 8))
        self.btn_delete = ttk.Button(action_bar, text="Delete", style="Danger.TButton", command=self.delete_selected)
        self.btn_delete.pack(side="left")

        self.table = DataTable(
            self,
            columns=[
                ("id", "ID", 55, "center"),
                ("name", "Customer Name", 190, "w"),
                ("contact", "Contact", 115, "w"),
                ("email", "Email", 180, "w"),
                ("invoices", "Invoices", 75, "e"),
                ("billed", "Total Billed", 120, "e"),
                ("balance", "Outstanding", 120, "e"),
                ("status", "Status", 100, "center"),
            ],
            empty_title="No matching customers",
            empty_message="Add a customer using '+ Add Customer' or clear your search filter.",
            on_select=lambda _p: self._update_action_buttons(),
            on_double_click=lambda cid: self.view_customer(cid),
        )
        self.table.pack(fill="both", expand=True, padx=20, pady=(0, 20))
        self._update_action_buttons()

    def _update_action_buttons(self) -> None:
        cid = self.table.selected_payload()
        has_sel = cid is not None
        for btn in (self.btn_view, self.btn_edit, self.btn_archive, self.btn_delete):
            if has_sel:
                btn.state(["!disabled"])
            else:
                btn.state(["disabled"])
        if has_sel and cid in self._customers:
            cust = self._customers[cid]
            self.btn_archive.configure(text="Restore" if not cust.is_active else "Archive")

    def refresh(self) -> None:
        customers = self.customer_service.list_customers(
            search=self.search_bar.get(),
            active_filter=self.filter_var.get(),
        )
        self._customers = {c.id: c for c in customers if c.id is not None}
        rows = []
        for c in customers:
            status_str = "Active" if c.is_active else "Archived"
            tag = None if c.is_active else "status_archived"
            rows.append(
                (
                    (
                        c.id,
                        c.name,
                        c.contact,
                        c.email or "-",
                        c.invoice_count,
                        format_inr(c.total_billed_paise),
                        format_inr(c.outstanding_paise),
                        format_status_label(status_str),
                    ),
                    c.id,
                    tag,
                )
            )
        self.table.set_rows(rows)
        self._update_action_buttons()

    def add_customer(self) -> None:
        def save(data: dict) -> None:
            created = self.customer_service.create_customer(**data)
            self.notify(f"Customer '{created.name}' added.", "success")
            self.refresh()

        CustomerDialog(self, on_save=save)

    def edit_selected(self) -> None:
        cid = self.table.selected_payload()
        if cid is None:
            return
        customer = self.customer_service.get_customer(cid)

        def save(data: dict) -> None:
            updated = self.customer_service.update_customer(cid, **data, is_active=customer.is_active)
            self.notify(f"Customer '{updated.name}' updated.", "success")
            self.refresh()

        CustomerDialog(self, on_save=save, customer=customer)

    def view_selected(self) -> None:
        cid = self.table.selected_payload()
        if cid is not None:
            self.view_customer(cid)

    def view_customer(self, customer_id: int) -> None:
        customer = self.customer_service.get_customer(customer_id)
        invoices = self.invoice_service.list_invoices(customer_id=customer_id)
        CustomerDetailDialog(self, customer, invoices, on_open_invoice=self.on_open_invoice)

    def toggle_archive_selected(self) -> None:
        cid = self.table.selected_payload()
        if cid is None:
            return
        customer = self.customer_service.get_customer(cid)
        new_state = not customer.is_active
        verb = "Restore" if new_state else "Archive"
        dlg = ConfirmDialog(
            self,
            f"{verb} Customer",
            f"{verb} '{customer.name}'? Archived customers cannot receive new invoices but all historical records stay intact.",
            confirm_text=verb,
        )
        if dlg.result:
            try:
                self.customer_service.set_customer_active(cid, new_state)
                self.notify(f"Customer '{customer.name}' {'restored' if new_state else 'archived'}.", "success")
                self.refresh()
            except Exception as exc:
                self.notify(str(exc), "error")

    def delete_selected(self) -> None:
        cid = self.table.selected_payload()
        if cid is None:
            return
        customer = self.customer_service.get_customer(cid)
        dlg = ConfirmDialog(
            self,
            "Delete Customer",
            f"Permanently delete '{customer.name}'? Customers with existing invoices cannot be deleted.",
            confirm_text="Delete",
            destructive=True,
        )
        if dlg.result:
            try:
                self.customer_service.delete_customer(cid)
                self.notify(f"Customer '{customer.name}' deleted.", "success")
                self.refresh()
            except Exception as exc:
                self.notify(str(exc), "error")
