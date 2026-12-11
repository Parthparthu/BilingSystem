"""Dashboard view showing live KPIs, charts, top products, and recent activity."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from app.services.report_service import ReportService
from app.ui.components.charts import InvoiceStatusChart, MonthlyRevenueChart
from app.ui.components.widgets import Card, DataTable, StatCard, format_status_label
from app.ui.theme import COLORS, FONTS
from app.utils.currency import format_inr


class DashboardView(tk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        report_service: ReportService,
        on_navigate: Callable[[str], None],
        on_open_invoice: Callable[[int], None],
    ) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.report_service = report_service
        self.on_navigate = on_navigate
        self.on_open_invoice = on_open_invoice

        self._build_ui()

    def _build_ui(self) -> None:
        canvas = tk.Canvas(self, bg=COLORS["bg"], highlightthickness=0, bd=0)
        vsb = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        self.inner = tk.Frame(canvas, bg=COLORS["bg"])
        win_id = canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win_id, width=e.width))

        # KPI Row 1 (4 cards)
        kpi_grid = tk.Frame(self.inner, bg=COLORS["bg"])
        kpi_grid.pack(fill="x", padx=20, pady=(16, 12))
        for col in range(4):
            kpi_grid.grid_columnconfigure(col, weight=1, uniform="kpi")

        self.card_revenue = StatCard(kpi_grid, "TOTAL BILLED REVENUE", accent=COLORS["primary"])
        self.card_revenue.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=(0, 8))

        self.card_collected = StatCard(kpi_grid, "COLLECTED PAYMENTS", accent=COLORS["success"])
        self.card_collected.grid(row=0, column=1, sticky="nsew", padx=8, pady=(0, 8))

        self.card_outstanding = StatCard(kpi_grid, "OUTSTANDING BALANCE", accent=COLORS["warning"])
        self.card_outstanding.grid(row=0, column=2, sticky="nsew", padx=8, pady=(0, 8))

        self.card_invoices = StatCard(kpi_grid, "INVOICES", accent=COLORS["info"])
        self.card_invoices.grid(row=0, column=3, sticky="nsew", padx=(8, 0), pady=(0, 8))

        # KPI Row 2 (4 smaller summary cards)
        self.card_overdue = StatCard(kpi_grid, "OVERDUE INVOICES", accent=COLORS["error"])
        self.card_overdue.grid(row=1, column=0, sticky="nsew", padx=(0, 8))

        self.card_pending = StatCard(kpi_grid, "UNPAID / PARTIAL", accent=COLORS["warning"])
        self.card_pending.grid(row=1, column=1, sticky="nsew", padx=8)

        self.card_customers = StatCard(kpi_grid, "ACTIVE CUSTOMERS", accent=COLORS["primary"])
        self.card_customers.grid(row=1, column=2, sticky="nsew", padx=8)

        self.card_products = StatCard(kpi_grid, "ACTIVE PRODUCTS", accent=COLORS["success"])
        self.card_products.grid(row=1, column=3, sticky="nsew", padx=(8, 0))

        # Charts Row
        charts_row = tk.Frame(self.inner, bg=COLORS["bg"])
        charts_row.pack(fill="x", padx=20, pady=(0, 14))
        charts_row.grid_columnconfigure(0, weight=3)
        charts_row.grid_columnconfigure(1, weight=2)

        trend_card = Card(charts_row, padding=14)
        trend_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(trend_card.body, text="Monthly Revenue vs Collections", bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h3"], anchor="w").pack(fill="x", pady=(0, 6))
        self.monthly_chart = MonthlyRevenueChart(trend_card.body, height=230)
        self.monthly_chart.pack(fill="both", expand=True)

        right_col = tk.Frame(charts_row, bg=COLORS["bg"])
        right_col.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        status_card = Card(right_col, padding=14)
        status_card.pack(fill="x", pady=(0, 12))
        tk.Label(status_card.body, text="Invoice Status Breakdown", bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h3"], anchor="w").pack(fill="x")
        self.status_chart = InvoiceStatusChart(status_card.body, height=110)
        self.status_chart.pack(fill="x")

        top_card = Card(right_col, padding=14)
        top_card.pack(fill="both", expand=True)
        tk.Label(top_card.body, text="Top-Selling Products", bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h3"], anchor="w").pack(fill="x", pady=(0, 6))
        self.top_products_table = DataTable(
            top_card.body,
            columns=[
                ("name", "Product", 150, "w"),
                ("qty", "Units", 55, "e"),
                ("rev", "Revenue", 100, "e"),
            ],
            empty_title="No itemized sales yet",
            empty_message="Create new invoices to track top products.",
            height=4,
        )
        self.top_products_table.pack(fill="both", expand=True)

        # Recent Invoices & Recent Payments
        tables_row = tk.Frame(self.inner, bg=COLORS["bg"])
        tables_row.pack(fill="both", expand=True, padx=20, pady=(0, 20))
        tables_row.grid_columnconfigure(0, weight=1)
        tables_row.grid_columnconfigure(1, weight=1)

        inv_card = Card(tables_row, padding=14)
        inv_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        inv_hdr = tk.Frame(inv_card.body, bg=COLORS["surface"])
        inv_hdr.pack(fill="x", pady=(0, 8))
        tk.Label(inv_hdr, text="Recent Invoices", bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h3"]).pack(side="left")
        ttk.Button(inv_hdr, text="View All", style="Secondary.TButton", command=lambda: self.on_navigate("invoices")).pack(side="right")

        self.recent_invoices_table = DataTable(
            inv_card.body,
            columns=[
                ("num", "Invoice #", 95, "w"),
                ("cust", "Customer", 130, "w"),
                ("total", "Total", 95, "e"),
                ("status", "Status", 110, "center"),
            ],
            empty_title="No invoices yet",
            empty_message="Click '+ New Invoice' to create your first bill.",
            on_double_click=self.on_open_invoice,
            height=6,
        )
        self.recent_invoices_table.pack(fill="both", expand=True)

        pay_card = Card(tables_row, padding=14)
        pay_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        pay_hdr = tk.Frame(pay_card.body, bg=COLORS["surface"])
        pay_hdr.pack(fill="x", pady=(0, 8))
        tk.Label(pay_hdr, text="Recent Payments", bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h3"]).pack(side="left")
        ttk.Button(pay_hdr, text="View All", style="Secondary.TButton", command=lambda: self.on_navigate("payments")).pack(side="right")

        self.recent_payments_table = DataTable(
            pay_card.body,
            columns=[
                ("inv", "Invoice #", 90, "w"),
                ("cust", "Customer", 120, "w"),
                ("method", "Method", 85, "w"),
                ("amt", "Amount", 95, "e"),
            ],
            empty_title="No payments recorded",
            empty_message="Recorded payments will appear here.",
            height=6,
        )
        self.recent_payments_table.pack(fill="both", expand=True)

    def refresh(self) -> None:
        summary = self.report_service.get_dashboard_summary()

        self.card_revenue.update_data(format_inr(summary.total_revenue_paise), f"Across {summary.total_invoices} invoice(s)")
        pct = (summary.collected_paise / summary.total_revenue_paise * 100.0) if summary.total_revenue_paise > 0 else 0.0
        self.card_collected.update_data(format_inr(summary.collected_paise), f"{pct:.1f}% collection rate")
        self.card_outstanding.update_data(format_inr(summary.outstanding_paise), "Pending receivables")
        self.card_invoices.update_data(str(summary.total_invoices), f"{summary.paid_invoices} paid in full")

        self.card_overdue.update_data(str(summary.overdue_invoices), "Past due date")
        self.card_pending.update_data(str(summary.unpaid_invoices + summary.partial_invoices), f"{summary.partial_invoices} partial, {summary.unpaid_invoices} unpaid")
        self.card_customers.update_data(str(summary.active_customers), "Active profiles")
        self.card_products.update_data(str(summary.active_products), "Active catalog items")

        self.monthly_chart.set_data(summary.monthly_series)
        self.status_chart.set_counts(
            summary.paid_invoices,
            summary.partial_invoices,
            summary.unpaid_invoices,
            summary.overdue_invoices,
        )
        self.top_products_table.set_rows(
            [((name, qty, format_inr(rev)), name, None) for name, qty, rev in summary.top_products]
        )

        inv_rows = []
        for inv in summary.recent_invoices:
            tag = {"Paid": "status_paid", "Overdue": "status_overdue", "Partially Paid": "status_partial"}.get(inv.effective_status)
            inv_rows.append(
                (
                    (inv.invoice_number, inv.customer_name, format_inr(inv.total_paise), format_status_label(inv.effective_status)),
                    inv.id,
                    tag,
                )
            )
        self.recent_invoices_table.set_rows(inv_rows)

        self.recent_payments_table.set_rows(
            [
                ((p.invoice_number, p.customer_name, p.method, format_inr(p.amount_paise)), p.id, "status_paid")
                for p in summary.recent_payments
            ]
        )
