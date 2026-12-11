"""Reporting and analytics view with filters, reconciliation totals, and CSV/PDF export."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Callable

from app.models import Customer, PAYMENT_METHODS
from app.services.customer_service import CustomerService
from app.services.report_service import ReportService
from app.ui.components.widgets import Card, DataTable, format_status_label
from app.ui.theme import COLORS, FONTS
from app.utils.currency import format_inr
from app.utils.validation import validate_iso_date


class ReportsView(tk.Frame):
    REPORT_TYPES = (
        "Invoice Report",
        "Outstanding Payments",
        "Monthly Summary",
        "Customer-wise Billing",
        "Product-wise Sales",
        "Payment-method Breakdown",
    )

    def __init__(
        self,
        parent: tk.Misc,
        report_service: ReportService,
        customer_service: CustomerService,
        notify: Callable[[str, str], None],
    ) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.report_service = report_service
        self.customer_service = customer_service
        self.notify = notify

        self._customers_map: dict[str, Customer] = {}
        self._current_headers: list[str] = []
        self._current_rows: list[list[str]] = []
        self._current_summary: list[str] = []
        self._build_ui()

    def _build_ui(self) -> None:
        filter_card = Card(self, padding=14)
        filter_card.pack(fill="x", padx=20, pady=(16, 12))

        grid = tk.Frame(filter_card.body, bg=COLORS["surface"])
        grid.pack(fill="x")
        for col in range(5):
            grid.grid_columnconfigure(col, weight=1)

        ttk.Label(grid, text="Report Type", style="FieldLabel.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 8))
        ttk.Label(grid, text="From Date (YYYY-MM-DD)", style="FieldLabel.TLabel").grid(row=0, column=1, sticky="w", padx=(0, 8))
        ttk.Label(grid, text="To Date (YYYY-MM-DD)", style="FieldLabel.TLabel").grid(row=0, column=2, sticky="w", padx=(0, 8))
        ttk.Label(grid, text="Customer", style="FieldLabel.TLabel").grid(row=0, column=3, sticky="w", padx=(0, 8))
        ttk.Label(grid, text="Status / Method", style="FieldLabel.TLabel").grid(row=0, column=4, sticky="w")

        self.report_var = tk.StringVar(value=self.REPORT_TYPES[0])
        rep_cb = ttk.Combobox(grid, textvariable=self.report_var, values=list(self.REPORT_TYPES), state="readonly")
        rep_cb.grid(row=1, column=0, sticky="ew", padx=(0, 8), pady=(4, 0))
        rep_cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

        self.from_var = tk.StringVar()
        ttk.Entry(grid, textvariable=self.from_var).grid(row=1, column=1, sticky="ew", padx=(0, 8), pady=(4, 0))

        self.to_var = tk.StringVar()
        ttk.Entry(grid, textvariable=self.to_var).grid(row=1, column=2, sticky="ew", padx=(0, 8), pady=(4, 0))

        self.cust_var = tk.StringVar(value="All Customers")
        self.cust_cb = ttk.Combobox(grid, textvariable=self.cust_var, values=["All Customers"], state="readonly")
        self.cust_cb.grid(row=1, column=3, sticky="ew", padx=(0, 8), pady=(4, 0))

        self.status_or_method_var = tk.StringVar(value="All")
        self.sm_cb = ttk.Combobox(
            grid,
            textvariable=self.status_or_method_var,
            values=["All", "Unpaid", "Partially Paid", "Paid", "Overdue", *PAYMENT_METHODS],
            state="readonly",
        )
        self.sm_cb.grid(row=1, column=4, sticky="ew", pady=(4, 0))

        btn_row = tk.Frame(filter_card.body, bg=COLORS["surface"])
        btn_row.pack(fill="x", pady=(10, 0))
        ttk.Button(btn_row, text="Run Report", style="Primary.TButton", command=self.refresh).pack(side="left", padx=(0, 8))
        ttk.Button(btn_row, text="Reset Filters", style="Secondary.TButton", command=self._reset_filters).pack(side="left")
        ttk.Button(btn_row, text="Export PDF", style="Secondary.TButton", command=self._export_pdf).pack(side="right", padx=(8, 0))
        ttk.Button(btn_row, text="Export CSV", style="Secondary.TButton", command=self._export_csv).pack(side="right")

        self.table_container = tk.Frame(self, bg=COLORS["bg"])
        self.table_container.pack(fill="both", expand=True, padx=20, pady=(0, 10))
        self.data_table: DataTable | None = None

        self.summary_card = Card(self, padding=12)
        self.summary_card.pack(fill="x", padx=20, pady=(0, 20))
        self.summary_lbl = tk.Label(self.summary_card.body, text="", bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["body_bold"], anchor="w")
        self.summary_lbl.pack(fill="x")

    def _reset_filters(self) -> None:
        self.from_var.set("")
        self.to_var.set("")
        self.cust_var.set("All Customers")
        self.status_or_method_var.set("All")
        self.refresh()

    def _rebuild_table(self, columns: list[tuple[str, str, int, str]]) -> None:
        if self.data_table is not None:
            self.data_table.destroy()
        self.data_table = DataTable(
            self.table_container,
            columns=columns,
            empty_title="No report data",
            empty_message="No persisted records match the current report filters.",
        )
        self.data_table.pack(fill="both", expand=True)

    def refresh(self) -> None:
        customers = self.customer_service.list_customers(active_filter="all")
        self._customers_map = {f"{c.name} [#{c.id}]": c for c in customers}
        cust_values = ["All Customers", *self._customers_map.keys()]
        self.cust_cb.configure(values=cust_values)
        if self.cust_var.get() not in cust_values:
            self.cust_var.set("All Customers")

        date_from = self.from_var.get().strip()
        date_to = self.to_var.get().strip()
        try:
            if date_from:
                date_from = validate_iso_date(date_from, "From Date")
            if date_to:
                date_to = validate_iso_date(date_to, "To Date")
        except Exception as exc:
            self.notify(str(exc), "error")
            return

        selected_cust = self._customers_map.get(self.cust_var.get())
        cust_id = selected_cust.id if selected_cust else None
        sm_val = self.status_or_method_var.get()
        rtype = self.report_var.get()

        if rtype == "Invoice Report":
            status_f = sm_val if sm_val in ("All", "Unpaid", "Partially Paid", "Paid", "Overdue") else "All"
            invoices, totals = self.report_service.invoice_report(date_from, date_to, cust_id, status_f)
            cols = [
                ("num", "Invoice #", 105, "w"),
                ("date", "Date", 100, "w"),
                ("cust", "Customer", 175, "w"),
                ("sub", "Subtotal", 105, "e"),
                ("tax", "Tax", 95, "e"),
                ("total", "Total", 110, "e"),
                ("paid", "Paid", 105, "e"),
                ("bal", "Balance", 105, "e"),
                ("status", "Status", 115, "center"),
            ]
            self._rebuild_table(cols)
            rows_data = [
                (
                    (
                        i.invoice_number,
                        i.issue_date[:10],
                        i.customer_name,
                        format_inr(i.subtotal_paise),
                        format_inr(i.tax_total_paise),
                        format_inr(i.total_paise),
                        format_inr(i.paid_paise),
                        format_inr(i.balance_paise),
                        format_status_label(i.effective_status),
                    ),
                    i.id,
                    None,
                )
                for i in invoices
            ]
            self._current_headers = [c[1] for c in cols]
            self._current_rows = [[str(v) for v in r[0]] for r in rows_data]
            self._current_summary = [
                f"Invoices: {totals['count']}   |   Total Billed: {format_inr(totals['total_paise'])}   |   "
                f"Tax: {format_inr(totals['tax_paise'])}   |   Paid: {format_inr(totals['paid_paise'])}   |   "
                f"Outstanding: {format_inr(totals['balance_paise'])}"
            ]

        elif rtype == "Outstanding Payments":
            invoices, totals = self.report_service.outstanding_report(date_from, date_to, cust_id)
            cols = [
                ("num", "Invoice #", 105, "w"),
                ("cust", "Customer", 185, "w"),
                ("issue", "Issue Date", 100, "w"),
                ("due", "Due Date", 100, "w"),
                ("total", "Total", 115, "e"),
                ("paid", "Paid", 115, "e"),
                ("bal", "Balance Due", 120, "e"),
                ("status", "Status", 120, "center"),
            ]
            self._rebuild_table(cols)
            rows_data = [
                (
                    (
                        i.invoice_number,
                        i.customer_name,
                        i.issue_date[:10],
                        i.due_date[:10],
                        format_inr(i.total_paise),
                        format_inr(i.paid_paise),
                        format_inr(i.balance_paise),
                        format_status_label(i.effective_status),
                    ),
                    i.id,
                    "status_overdue" if i.effective_status == "Overdue" else None,
                )
                for i in invoices
            ]
            self._current_headers = [c[1] for c in cols]
            self._current_rows = [[str(v) for v in r[0]] for r in rows_data]
            self._current_summary = [
                f"Open Invoices: {totals['count']}   |   Total Outstanding: {format_inr(totals['balance_paise'])}   |   "
                f"Overdue Portion: {format_inr(totals['overdue_paise'])}"
            ]

        elif rtype == "Monthly Summary":
            summary_rows, totals = self.report_service.monthly_summary_report()
            cols = [
                ("period", "Month (YYYY-MM)", 140, "w"),
                ("count", "Invoices", 100, "e"),
                ("billed", "Total Billed", 150, "e"),
                ("tax", "Total Tax", 140, "e"),
                ("collected", "Collected", 150, "e"),
            ]
            self._rebuild_table(cols)
            rows_data = [
                (
                    (
                        r["period"],
                        r["invoice_count"],
                        format_inr(int(r["billed_paise"])),
                        format_inr(int(r["tax_paise"])),
                        format_inr(int(r["collected_paise"])),
                    ),
                    r["period"],
                    None,
                )
                for r in summary_rows
            ]
            self._current_headers = [c[1] for c in cols]
            self._current_rows = [[str(v) for v in r[0]] for r in rows_data]
            self._current_summary = [
                f"Total Invoices: {totals['invoice_count']}   |   Total Billed: {format_inr(totals['billed_paise'])}   |   "
                f"Total Tax: {format_inr(totals['tax_paise'])}   |   Total Collected: {format_inr(totals['collected_paise'])}"
            ]

        elif rtype == "Customer-wise Billing":
            cust_rows, totals = self.report_service.customer_billing_report(date_from, date_to)
            cols = [
                ("name", "Customer", 200, "w"),
                ("contact", "Contact", 120, "w"),
                ("count", "Invoices", 90, "e"),
                ("billed", "Total Billed", 130, "e"),
                ("paid", "Total Paid", 130, "e"),
                ("bal", "Outstanding", 130, "e"),
            ]
            self._rebuild_table(cols)
            rows_data = [
                (
                    (
                        r["customer_name"],
                        r["customer_contact"],
                        r["invoice_count"],
                        format_inr(int(r["billed_paise"])),
                        format_inr(int(r["paid_paise"])),
                        format_inr(int(r["balance_paise"])),
                    ),
                    r["customer_id"],
                    None,
                )
                for r in cust_rows
            ]
            self._current_headers = [c[1] for c in cols]
            self._current_rows = [[str(v) for v in r[0]] for r in rows_data]
            self._current_summary = [
                f"Customers: {totals['customers']}   |   Invoices: {totals['invoice_count']}   |   "
                f"Billed: {format_inr(totals['billed_paise'])}   |   Paid: {format_inr(totals['paid_paise'])}   |   "
                f"Outstanding: {format_inr(totals['balance_paise'])}"
            ]

        elif rtype == "Product-wise Sales":
            prod_rows, totals = self.report_service.product_sales_report(date_from, date_to, cust_id)
            cols = [
                ("name", "Product", 220, "w"),
                ("cat", "Category", 130, "w"),
                ("inv", "Invoices", 85, "e"),
                ("units", "Units Sold", 95, "e"),
                ("sub", "Subtotal", 120, "e"),
                ("tax", "Tax", 105, "e"),
                ("total", "Total Sales", 130, "e"),
            ]
            self._rebuild_table(cols)
            rows_data = [
                (
                    (
                        r["product_name"],
                        r["category"],
                        r["invoice_count"],
                        r["units_sold"],
                        format_inr(int(r["subtotal_paise"])),
                        format_inr(int(r["tax_paise"])),
                        format_inr(int(r["total_paise"])),
                    ),
                    r["product_name"],
                    None,
                )
                for r in prod_rows
            ]
            self._current_headers = [c[1] for c in cols]
            self._current_rows = [[str(v) for v in r[0]] for r in rows_data]
            self._current_summary = [
                f"Products Sold: {totals['products']}   |   Total Units: {totals['units_sold']}   |   "
                f"Total Sales: {format_inr(totals['total_paise'])}"
            ]

        else:  # Payment-method Breakdown
            method_f = sm_val if sm_val in ("All", *PAYMENT_METHODS) else "All"
            pm_rows, totals = self.report_service.payment_method_report(date_from, date_to, method_f)
            cols = [
                ("method", "Payment Method", 220, "w"),
                ("cnt", "Transactions", 140, "e"),
                ("amt", "Total Collected", 180, "e"),
            ]
            self._rebuild_table(cols)
            rows_data = [
                ((r["method"], r["tx_count"], format_inr(int(r["amount_paise"]))), r["method"], "status_paid")
                for r in pm_rows
            ]
            self._current_headers = [c[1] for c in cols]
            self._current_rows = [[str(v) for v in r[0]] for r in rows_data]
            self._current_summary = [
                f"Total Transactions: {totals['tx_count']}   |   Total Collected: {format_inr(totals['amount_paise'])}"
            ]

        if self.data_table is not None:
            self.data_table.set_rows(rows_data)
        self.summary_lbl.configure(text="   ".join(self._current_summary))

    def _export_csv(self) -> None:
        if not self._current_headers:
            return
        default_name = self.report_var.get().lower().replace(" ", "_") + ".csv"
        chosen = filedialog.asksaveasfilename(
            title="Export Report to CSV",
            defaultextension=".csv",
            initialfile=default_name,
            filetypes=[("CSV files", "*.csv")],
        )
        if not chosen:
            return
        try:
            saved = self.report_service.export_csv(self._current_headers, self._current_rows, Path(chosen))
            self.notify(f"Report CSV exported to {saved.name}.", "success")
        except Exception as exc:
            self.notify(f"CSV export failed: {exc}", "error")

    def _export_pdf(self) -> None:
        if not self._current_headers:
            return
        default_name = self.report_var.get().lower().replace(" ", "_") + ".pdf"
        chosen = filedialog.asksaveasfilename(
            title="Export Report to PDF",
            defaultextension=".pdf",
            initialfile=default_name,
            filetypes=[("PDF files", "*.pdf")],
        )
        if not chosen:
            return
        try:
            subtitle = f"Filters: From={self.from_var.get() or 'Any'} | To={self.to_var.get() or 'Any'} | Customer={self.cust_var.get()}"
            saved = self.report_service.export_report_pdf(
                title=self.report_var.get(),
                subtitle=subtitle,
                headers=self._current_headers,
                rows=self._current_rows,
                summary_lines=self._current_summary,
                output_path=Path(chosen),
            )
            self.notify(f"Report PDF exported to {saved.name}.", "success")
        except Exception as exc:
            self.notify(f"Report PDF export failed: {exc}", "error")
