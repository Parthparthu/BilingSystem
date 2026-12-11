"""Reporting, analytics, and CSV/PDF export services backed by persisted SQLite data."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Sequence

from app.database.connection import DatabaseManager
from app.database.repositories import InvoiceRepository, PaymentRepository, SettingsRepository
from app.models import Invoice, InvoiceStatus, Payment
from app.services.pdf_service import PdfService
from app.utils.currency import format_inr
from app.utils.validation import safe_path_within


@dataclass
class DashboardSummary:
    total_revenue_paise: int
    collected_paise: int
    outstanding_paise: int
    total_invoices: int
    paid_invoices: int
    partial_invoices: int
    unpaid_invoices: int
    overdue_invoices: int
    active_customers: int
    active_products: int
    monthly_series: list[tuple[str, int, int]]  # (YYYY-MM, billed_paise, collected_paise)
    top_products: list[tuple[str, int, int]]    # (product_name, units_sold, revenue_paise)
    recent_invoices: list[Invoice]
    recent_payments: list[Payment]


def _sanitize_csv_cell(value: object) -> str:
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        # Allow pure negative numbers like -100.00; neutralize formula payloads.
        try:
            float(text)
            return text
        except ValueError:
            return "'" + text
    return text


class ReportService:
    def __init__(
        self,
        db: DatabaseManager,
        invoice_repo: InvoiceRepository | None = None,
        payment_repo: PaymentRepository | None = None,
        settings_repo: SettingsRepository | None = None,
        pdf_service: PdfService | None = None,
    ) -> None:
        self.db = db
        self.invoice_repo = invoice_repo or InvoiceRepository()
        self.payment_repo = payment_repo or PaymentRepository()
        self.settings_repo = settings_repo or SettingsRepository()
        self.pdf_service = pdf_service or PdfService()

    def get_dashboard_summary(self) -> DashboardSummary:
        with self.db.read_only() as conn:
            invoices = self.invoice_repo.list_all(conn)
            payments = self.payment_repo.list_all(conn)
            active_customers = int(conn.execute("SELECT COUNT(*) FROM customers WHERE is_active = 1").fetchone()[0])
            active_products = int(conn.execute("SELECT COUNT(*) FROM products WHERE is_active = 1").fetchone()[0])

            top_rows = conn.execute(
                """
                SELECT product_name_snapshot, COALESCE(SUM(quantity), 0) AS qty, COALESCE(SUM(line_total_paise), 0) AS rev
                FROM invoice_items
                GROUP BY product_name_snapshot
                ORDER BY rev DESC, qty DESC
                LIMIT 5
                """
            ).fetchall()
            top_products = [(r["product_name_snapshot"], int(r["qty"]), int(r["rev"])) for r in top_rows]

        total_rev = sum(inv.total_paise for inv in invoices)
        collected = sum(inv.paid_paise for inv in invoices)
        outstanding = sum(inv.balance_paise for inv in invoices)

        paid_cnt = sum(1 for inv in invoices if inv.effective_status == InvoiceStatus.PAID.value)
        partial_cnt = sum(1 for inv in invoices if inv.effective_status == InvoiceStatus.PARTIALLY_PAID.value)
        unpaid_cnt = sum(1 for inv in invoices if inv.effective_status == InvoiceStatus.UNPAID.value)
        overdue_cnt = sum(1 for inv in invoices if inv.effective_status == InvoiceStatus.OVERDUE.value)

        billed_by_month: dict[str, int] = {}
        collected_by_month: dict[str, int] = {}
        for inv in invoices:
            ym = inv.issue_date[:7]
            billed_by_month[ym] = billed_by_month.get(ym, 0) + inv.total_paise
        for pay in payments:
            ym = pay.payment_date[:7]
            collected_by_month[ym] = collected_by_month.get(ym, 0) + pay.amount_paise

        months = sorted(set(billed_by_month.keys()) | set(collected_by_month.keys()))[-12:]
        monthly_series = [
            (ym, billed_by_month.get(ym, 0), collected_by_month.get(ym, 0))
            for ym in months
        ]

        return DashboardSummary(
            total_revenue_paise=total_rev,
            collected_paise=collected,
            outstanding_paise=outstanding,
            total_invoices=len(invoices),
            paid_invoices=paid_cnt,
            partial_invoices=partial_cnt,
            unpaid_invoices=unpaid_cnt,
            overdue_invoices=overdue_cnt,
            active_customers=active_customers,
            active_products=active_products,
            monthly_series=monthly_series,
            top_products=top_products,
            recent_invoices=invoices[:8],
            recent_payments=payments[:8],
        )

    def invoice_report(
        self,
        date_from: str = "",
        date_to: str = "",
        customer_id: int | None = None,
        status_filter: str = "All",
    ) -> tuple[list[Invoice], dict[str, int]]:
        with self.db.read_only() as conn:
            invoices = self.invoice_repo.list_all(
                conn,
                status_filter=status_filter,
                customer_id=customer_id,
                date_from=date_from,
                date_to=date_to,
            )
        totals = {
            "count": len(invoices),
            "subtotal_paise": sum(i.subtotal_paise for i in invoices),
            "tax_paise": sum(i.tax_total_paise for i in invoices),
            "total_paise": sum(i.total_paise for i in invoices),
            "paid_paise": sum(i.paid_paise for i in invoices),
            "balance_paise": sum(i.balance_paise for i in invoices),
        }
        return invoices, totals

    def outstanding_report(
        self,
        date_from: str = "",
        date_to: str = "",
        customer_id: int | None = None,
    ) -> tuple[list[Invoice], dict[str, int]]:
        invoices, _ = self.invoice_report(
            date_from=date_from,
            date_to=date_to,
            customer_id=customer_id,
            status_filter="All",
        )
        pending = [inv for inv in invoices if inv.balance_paise > 0]
        today = date.today().isoformat()
        overdue_total = sum(inv.balance_paise for inv in pending if inv.due_date < today)
        totals = {
            "count": len(pending),
            "total_paise": sum(inv.total_paise for inv in pending),
            "paid_paise": sum(inv.paid_paise for inv in pending),
            "balance_paise": sum(inv.balance_paise for inv in pending),
            "overdue_paise": overdue_total,
        }
        return pending, totals

    def customer_billing_report(
        self,
        date_from: str = "",
        date_to: str = "",
    ) -> tuple[list[dict[str, object]], dict[str, int]]:
        invoices, _ = self.invoice_report(date_from=date_from, date_to=date_to)
        by_customer: dict[int, dict[str, object]] = {}
        for inv in invoices:
            entry = by_customer.setdefault(
                inv.customer_id,
                {
                    "customer_id": inv.customer_id,
                    "customer_name": inv.customer_name,
                    "customer_contact": inv.customer_contact,
                    "invoice_count": 0,
                    "billed_paise": 0,
                    "paid_paise": 0,
                    "balance_paise": 0,
                },
            )
            entry["invoice_count"] = int(entry["invoice_count"]) + 1
            entry["billed_paise"] = int(entry["billed_paise"]) + inv.total_paise
            entry["paid_paise"] = int(entry["paid_paise"]) + inv.paid_paise
            entry["balance_paise"] = int(entry["balance_paise"]) + inv.balance_paise

        rows = sorted(by_customer.values(), key=lambda r: int(r["billed_paise"]), reverse=True)
        totals = {
            "customers": len(rows),
            "invoice_count": sum(int(r["invoice_count"]) for r in rows),
            "billed_paise": sum(int(r["billed_paise"]) for r in rows),
            "paid_paise": sum(int(r["paid_paise"]) for r in rows),
            "balance_paise": sum(int(r["balance_paise"]) for r in rows),
        }
        return rows, totals

    def product_sales_report(
        self,
        date_from: str = "",
        date_to: str = "",
        customer_id: int | None = None,
    ) -> tuple[list[dict[str, object]], dict[str, int]]:
        where = []
        params: list[object] = []
        if date_from.strip():
            where.append("substr(i.issue_date, 1, 10) >= ?")
            params.append(date_from.strip())
        if date_to.strip():
            where.append("substr(i.issue_date, 1, 10) <= ?")
            params.append(date_to.strip())
        if customer_id is not None:
            where.append("i.customer_id = ?")
            params.append(customer_id)

        where_sql = f"WHERE {' AND '.join(where)}" if where else ""
        with self.db.read_only() as conn:
            rows = conn.execute(
                f"""
                SELECT
                    ii.product_name_snapshot AS product_name,
                    ii.product_category_snapshot AS category,
                    COUNT(DISTINCT ii.invoice_id) AS invoice_count,
                    COALESCE(SUM(ii.quantity), 0) AS units_sold,
                    COALESCE(SUM(ii.line_subtotal_paise), 0) AS subtotal_paise,
                    COALESCE(SUM(ii.line_tax_paise), 0) AS tax_paise,
                    COALESCE(SUM(ii.line_total_paise), 0) AS total_paise
                FROM invoice_items ii
                JOIN invoices i ON i.id = ii.invoice_id
                {where_sql}
                GROUP BY ii.product_name_snapshot, ii.product_category_snapshot
                ORDER BY total_paise DESC, units_sold DESC
                """,
                params,
            ).fetchall()

        result = [
            {
                "product_name": r["product_name"],
                "category": r["category"] or "General",
                "invoice_count": int(r["invoice_count"]),
                "units_sold": int(r["units_sold"]),
                "subtotal_paise": int(r["subtotal_paise"]),
                "tax_paise": int(r["tax_paise"]),
                "total_paise": int(r["total_paise"]),
            }
            for r in rows
        ]
        totals = {
            "products": len(result),
            "units_sold": sum(int(r["units_sold"]) for r in result),
            "subtotal_paise": sum(int(r["subtotal_paise"]) for r in result),
            "tax_paise": sum(int(r["tax_paise"]) for r in result),
            "total_paise": sum(int(r["total_paise"]) for r in result),
        }
        return result, totals

    def payment_method_report(
        self,
        date_from: str = "",
        date_to: str = "",
        method_filter: str = "All",
    ) -> tuple[list[dict[str, object]], dict[str, int]]:
        with self.db.read_only() as conn:
            payments = self.payment_repo.list_all(
                conn,
                method_filter=method_filter,
                date_from=date_from,
                date_to=date_to,
            )
        grouped: dict[str, dict[str, object]] = {}
        for p in payments:
            entry = grouped.setdefault(
                p.method,
                {"method": p.method, "tx_count": 0, "amount_paise": 0},
            )
            entry["tx_count"] = int(entry["tx_count"]) + 1
            entry["amount_paise"] = int(entry["amount_paise"]) + p.amount_paise

        rows = sorted(grouped.values(), key=lambda r: int(r["amount_paise"]), reverse=True)
        totals = {
            "tx_count": len(payments),
            "amount_paise": sum(p.amount_paise for p in payments),
        }
        return rows, totals

    def monthly_summary_report(self, year: str = "") -> tuple[list[dict[str, object]], dict[str, int]]:
        with self.db.read_only() as conn:
            invoices = self.invoice_repo.list_all(conn)
            payments = self.payment_repo.list_all(conn)

        months: dict[str, dict[str, int]] = {}
        for inv in invoices:
            ym = inv.issue_date[:7]
            if year and not ym.startswith(year):
                continue
            m = months.setdefault(ym, {"invoice_count": 0, "billed_paise": 0, "tax_paise": 0, "collected_paise": 0})
            m["invoice_count"] += 1
            m["billed_paise"] += inv.total_paise
            m["tax_paise"] += inv.tax_total_paise

        for pay in payments:
            ym = pay.payment_date[:7]
            if year and not ym.startswith(year):
                continue
            m = months.setdefault(ym, {"invoice_count": 0, "billed_paise": 0, "tax_paise": 0, "collected_paise": 0})
            m["collected_paise"] += pay.amount_paise

        rows = [
            {"period": ym, **months[ym]}
            for ym in sorted(months.keys(), reverse=True)
        ]
        totals = {
            "invoice_count": sum(int(r["invoice_count"]) for r in rows),
            "billed_paise": sum(int(r["billed_paise"]) for r in rows),
            "tax_paise": sum(int(r["tax_paise"]) for r in rows),
            "collected_paise": sum(int(r["collected_paise"]) for r in rows),
        }
        return rows, totals

    def export_csv(
        self,
        headers: Sequence[str],
        rows: Sequence[Sequence[object]],
        output_path: Path,
    ) -> Path:
        safe_target = safe_path_within(output_path.parent, output_path.name)
        safe_target.parent.mkdir(parents=True, exist_ok=True)
        with open(safe_target, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow([_sanitize_csv_cell(h) for h in headers])
            for row in rows:
                writer.writerow([_sanitize_csv_cell(c) for c in row])
        return safe_target

    def export_report_pdf(
        self,
        title: str,
        subtitle: str,
        headers: Sequence[str],
        rows: Sequence[Sequence[str]],
        summary_lines: Sequence[str],
        output_path: Path,
    ) -> Path:
        with self.db.read_only() as conn:
            settings = self.settings_repo.load(conn)
        return self.pdf_service.generate_report_pdf(
            title=title,
            subtitle=subtitle,
            headers=headers,
            rows=rows,
            summary_lines=summary_lines,
            output_path=output_path,
            settings=settings,
        )


def format_paise_plain(paise: int) -> str:
    return format_inr(paise)
