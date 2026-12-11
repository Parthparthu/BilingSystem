"""Parameterised SQLite repositories for domain entities and reports."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime
from decimal import Decimal

from app.models import (
    AppSettings,
    Customer,
    Invoice,
    InvoiceItem,
    InvoiceStatus,
    Payment,
    Product,
)


def derive_effective_status(stored_status: str, total_paise: int, paid_paise: int, due_date: str, today_iso: str | None = None) -> str:
    """Compute canonical invoice status including dynamic Overdue evaluation."""
    if paid_paise >= total_paise and (total_paise > 0 or stored_status == InvoiceStatus.PAID.value):
        return InvoiceStatus.PAID.value
    today = today_iso or date.today().isoformat()
    if due_date and due_date < today and paid_paise < total_paise:
        return InvoiceStatus.OVERDUE.value
    if paid_paise > 0:
        return InvoiceStatus.PARTIALLY_PAID.value
    return InvoiceStatus.UNPAID.value


def derive_stored_status(total_paise: int, paid_paise: int) -> str:
    if paid_paise >= total_paise:
        return InvoiceStatus.PAID.value
    if paid_paise > 0:
        return InvoiceStatus.PARTIALLY_PAID.value
    return InvoiceStatus.UNPAID.value


class CustomerRepository:
    def list_all(
        self,
        conn: sqlite3.Connection,
        search: str = "",
        active_filter: str = "active",
    ) -> list[Customer]:
        where = []
        params: list[object] = []
        if active_filter == "active":
            where.append("c.is_active = 1")
        elif active_filter == "archived":
            where.append("c.is_active = 0")

        if search.strip():
            like = f"%{search.strip()}%"
            where.append("(c.name LIKE ? OR c.contact LIKE ? OR c.email LIKE ? OR c.gstin LIKE ?)")
            params.extend([like, like, like, like])

        where_sql = f"WHERE {' AND '.join(where)}" if where else ""
        rows = conn.execute(
            f"""
            SELECT
                c.*,
                COUNT(i.id) AS invoice_count,
                COALESCE(SUM(i.total_paise), 0) AS total_billed_paise,
                COALESCE(SUM(MAX(0, i.total_paise - i.paid_paise)), 0) AS outstanding_paise
            FROM customers c
            LEFT JOIN invoices i ON i.customer_id = c.id
            {where_sql}
            GROUP BY c.id
            ORDER BY c.is_active DESC, c.name ASC, c.id ASC
            """,
            params,
        ).fetchall()
        return [self._row_to_customer(r) for r in rows]

    def get_by_id(self, conn: sqlite3.Connection, customer_id: int) -> Customer | None:
        row = conn.execute(
            """
            SELECT
                c.*,
                COUNT(i.id) AS invoice_count,
                COALESCE(SUM(i.total_paise), 0) AS total_billed_paise,
                COALESCE(SUM(MAX(0, i.total_paise - i.paid_paise)), 0) AS outstanding_paise
            FROM customers c
            LEFT JOIN invoices i ON i.customer_id = c.id
            WHERE c.id = ?
            GROUP BY c.id
            """,
            (customer_id,),
        ).fetchone()
        return self._row_to_customer(row) if row else None

    def create(
        self,
        conn: sqlite3.Connection,
        name: str,
        contact: str,
        email: str,
        address: str,
        gstin: str,
        now: str,
    ) -> int:
        cur = conn.execute(
            """
            INSERT INTO customers (name, contact, email, address, gstin, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (name, contact, email, address, gstin, now, now),
        )
        return int(cur.lastrowid)

    def update(
        self,
        conn: sqlite3.Connection,
        customer_id: int,
        name: str,
        contact: str,
        email: str,
        address: str,
        gstin: str,
        is_active: bool,
        now: str,
    ) -> None:
        conn.execute(
            """
            UPDATE customers
            SET name = ?, contact = ?, email = ?, address = ?, gstin = ?, is_active = ?, updated_at = ?
            WHERE id = ?
            """,
            (name, contact, email, address, gstin, 1 if is_active else 0, now, customer_id),
        )

    def set_active(self, conn: sqlite3.Connection, customer_id: int, is_active: bool, now: str) -> None:
        conn.execute(
            "UPDATE customers SET is_active = ?, updated_at = ? WHERE id = ?",
            (1 if is_active else 0, now, customer_id),
        )

    def count_invoices(self, conn: sqlite3.Connection, customer_id: int) -> int:
        row = conn.execute("SELECT COUNT(*) FROM invoices WHERE customer_id = ?", (customer_id,)).fetchone()
        return int(row[0])

    def delete(self, conn: sqlite3.Connection, customer_id: int) -> None:
        conn.execute("DELETE FROM customers WHERE id = ?", (customer_id,))

    @staticmethod
    def _row_to_customer(row: sqlite3.Row) -> Customer:
        return Customer(
            id=int(row["id"]),
            name=row["name"],
            contact=row["contact"],
            email=row["email"],
            address=row["address"],
            gstin=row["gstin"],
            is_active=bool(row["is_active"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            invoice_count=int(row["invoice_count"]),
            total_billed_paise=int(row["total_billed_paise"]),
            outstanding_paise=int(row["outstanding_paise"]),
        )


class ProductRepository:
    def list_all(
        self,
        conn: sqlite3.Connection,
        search: str = "",
        category: str = "",
        active_filter: str = "active",
    ) -> list[Product]:
        where = []
        params: list[object] = []
        if active_filter == "active":
            where.append("is_active = 1")
        elif active_filter == "inactive":
            where.append("is_active = 0")

        if category.strip() and category != "All Categories":
            where.append("category = ?")
            params.append(category.strip())

        if search.strip():
            like = f"%{search.strip()}%"
            where.append("(name LIKE ? OR sku LIKE ? OR category LIKE ? OR hsn_sac LIKE ?)")
            params.extend([like, like, like, like])

        where_sql = f"WHERE {' AND '.join(where)}" if where else ""
        rows = conn.execute(
            f"SELECT * FROM products {where_sql} ORDER BY is_active DESC, name ASC, id ASC",
            params,
        ).fetchall()
        return [self._row_to_product(r) for r in rows]

    def list_categories(self, conn: sqlite3.Connection) -> list[str]:
        rows = conn.execute(
            "SELECT DISTINCT category FROM products WHERE category != '' ORDER BY category ASC"
        ).fetchall()
        return [r[0] for r in rows]

    def get_by_id(self, conn: sqlite3.Connection, product_id: int) -> Product | None:
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        return self._row_to_product(row) if row else None

    def create(
        self,
        conn: sqlite3.Connection,
        sku: str,
        name: str,
        category: str,
        hsn_sac: str,
        price_paise: int,
        tax_rate_bps: int,
        now: str,
    ) -> int:
        cur = conn.execute(
            """
            INSERT INTO products (sku, name, category, hsn_sac, price_paise, tax_rate_bps, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (sku, name, category, hsn_sac, price_paise, tax_rate_bps, now, now),
        )
        return int(cur.lastrowid)

    def update(
        self,
        conn: sqlite3.Connection,
        product_id: int,
        sku: str,
        name: str,
        category: str,
        hsn_sac: str,
        price_paise: int,
        tax_rate_bps: int,
        is_active: bool,
        now: str,
    ) -> None:
        conn.execute(
            """
            UPDATE products
            SET sku = ?, name = ?, category = ?, hsn_sac = ?, price_paise = ?, tax_rate_bps = ?, is_active = ?, updated_at = ?
            WHERE id = ?
            """,
            (sku, name, category, hsn_sac, price_paise, tax_rate_bps, 1 if is_active else 0, now, product_id),
        )

    def set_active(self, conn: sqlite3.Connection, product_id: int, is_active: bool, now: str) -> None:
        conn.execute(
            "UPDATE products SET is_active = ?, updated_at = ? WHERE id = ?",
            (1 if is_active else 0, now, product_id),
        )

    def count_invoice_references(self, conn: sqlite3.Connection, product_id: int) -> int:
        row = conn.execute("SELECT COUNT(*) FROM invoice_items WHERE product_id = ?", (product_id,)).fetchone()
        return int(row[0])

    def delete(self, conn: sqlite3.Connection, product_id: int) -> None:
        conn.execute("DELETE FROM products WHERE id = ?", (product_id,))

    @staticmethod
    def _row_to_product(row: sqlite3.Row) -> Product:
        return Product(
            id=int(row["id"]),
            sku=row["sku"],
            name=row["name"],
            category=row["category"],
            hsn_sac=row["hsn_sac"],
            price_paise=int(row["price_paise"]),
            tax_rate_bps=int(row["tax_rate_bps"]),
            is_active=bool(row["is_active"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )


class InvoiceRepository:
    def next_invoice_number(self, conn: sqlite3.Connection, prefix: str) -> str:
        row = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM invoices").fetchone()
        next_seq = int(row[0])
        candidate = f"{prefix}{next_seq:04d}"
        while conn.execute("SELECT 1 FROM invoices WHERE invoice_number = ?", (candidate,)).fetchone():
            next_seq += 1
            candidate = f"{prefix}{next_seq:04d}"
        return candidate

    def create(self, conn: sqlite3.Connection, invoice: Invoice) -> int:
        cur = conn.execute(
            """
            INSERT INTO invoices (
                invoice_number, customer_id,
                customer_name_snapshot, customer_contact_snapshot, customer_email_snapshot,
                customer_address_snapshot, customer_gstin_snapshot,
                issue_date, due_date, tax_mode,
                subtotal_paise, discount_paise, taxable_paise,
                cgst_paise, sgst_paise, igst_paise, tax_total_paise,
                total_paise, paid_paise, status, notes, pdf_path, is_legacy,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                invoice.invoice_number,
                invoice.customer_id,
                invoice.customer_name,
                invoice.customer_contact,
                invoice.customer_email,
                invoice.customer_address,
                invoice.customer_gstin,
                invoice.issue_date,
                invoice.due_date,
                invoice.tax_mode,
                invoice.subtotal_paise,
                invoice.discount_paise,
                invoice.taxable_paise,
                invoice.cgst_paise,
                invoice.sgst_paise,
                invoice.igst_paise,
                invoice.tax_total_paise,
                invoice.total_paise,
                invoice.paid_paise,
                invoice.status,
                invoice.notes,
                invoice.pdf_path,
                1 if invoice.is_legacy else 0,
                invoice.created_at,
                invoice.updated_at,
            ),
        )
        invoice_id = int(cur.lastrowid)
        for item in invoice.items:
            conn.execute(
                """
                INSERT INTO invoice_items (
                    invoice_id, product_id, product_name_snapshot,
                    product_category_snapshot, hsn_sac_snapshot,
                    quantity, unit_price_paise, tax_rate_bps,
                    line_subtotal_paise, line_tax_paise, line_total_paise
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    invoice_id,
                    item.product_id,
                    item.product_name,
                    item.product_category,
                    item.hsn_sac,
                    item.quantity,
                    item.unit_price_paise,
                    item.tax_rate_bps,
                    item.line_subtotal_paise,
                    item.line_tax_paise,
                    item.line_total_paise,
                ),
            )
        return invoice_id

    def update_pdf_path(self, conn: sqlite3.Connection, invoice_id: int, pdf_path: str, now: str) -> None:
        conn.execute(
            "UPDATE invoices SET pdf_path = ?, updated_at = ? WHERE id = ?",
            (pdf_path, now, invoice_id),
        )

    def get_by_id(self, conn: sqlite3.Connection, invoice_id: int) -> Invoice | None:
        row = conn.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
        if not row:
            return None
        items_rows = conn.execute(
            "SELECT * FROM invoice_items WHERE invoice_id = ? ORDER BY id ASC",
            (invoice_id,),
        ).fetchall()
        items = [self._row_to_item(ir) for ir in items_rows]
        return self._row_to_invoice(row, items=items)

    def list_all(
        self,
        conn: sqlite3.Connection,
        search: str = "",
        status_filter: str = "All",
        customer_id: int | None = None,
        date_from: str = "",
        date_to: str = "",
        limit: int | None = None,
    ) -> list[Invoice]:
        where = []
        params: list[object] = []

        if search.strip():
            like = f"%{search.strip()}%"
            where.append("(invoice_number LIKE ? OR customer_name_snapshot LIKE ? OR customer_contact_snapshot LIKE ?)")
            params.extend([like, like, like])

        if customer_id is not None:
            where.append("customer_id = ?")
            params.append(customer_id)

        if date_from.strip():
            where.append("substr(issue_date, 1, 10) >= ?")
            params.append(date_from.strip())

        if date_to.strip():
            where.append("substr(issue_date, 1, 10) <= ?")
            params.append(date_to.strip())

        where_sql = f"WHERE {' AND '.join(where)}" if where else ""
        limit_sql = f"LIMIT {int(limit)}" if limit is not None else ""
        rows = conn.execute(
            f"SELECT * FROM invoices {where_sql} ORDER BY issue_date DESC, id DESC {limit_sql}",
            params,
        ).fetchall()
        invoices = [self._row_to_invoice(r) for r in rows]
        if status_filter and status_filter != "All":
            invoices = [inv for inv in invoices if inv.effective_status == status_filter]
        return invoices

    def recalculate_payment_state(self, conn: sqlite3.Connection, invoice_id: int, now: str) -> Invoice:
        inv_row = conn.execute("SELECT total_paise FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
        if not inv_row:
            raise ValueError(f"Invoice #{invoice_id} does not exist.")
        total_paise = int(inv_row["total_paise"])
        sum_row = conn.execute(
            "SELECT COALESCE(SUM(amount_paise), 0) FROM payments WHERE invoice_id = ?",
            (invoice_id,),
        ).fetchone()
        paid_paise = int(sum_row[0])
        status = derive_stored_status(total_paise, paid_paise)
        conn.execute(
            "UPDATE invoices SET paid_paise = ?, status = ?, updated_at = ? WHERE id = ?",
            (paid_paise, status, now, invoice_id),
        )
        updated = self.get_by_id(conn, invoice_id)
        assert updated is not None
        return updated

    @staticmethod
    def _row_to_item(row: sqlite3.Row) -> InvoiceItem:
        return InvoiceItem(
            id=int(row["id"]),
            invoice_id=int(row["invoice_id"]),
            product_id=int(row["product_id"]) if row["product_id"] is not None else None,
            product_name=row["product_name_snapshot"],
            product_category=row["product_category_snapshot"],
            hsn_sac=row["hsn_sac_snapshot"],
            quantity=int(row["quantity"]),
            unit_price_paise=int(row["unit_price_paise"]),
            tax_rate_bps=int(row["tax_rate_bps"]),
            line_subtotal_paise=int(row["line_subtotal_paise"]),
            line_tax_paise=int(row["line_tax_paise"]),
            line_total_paise=int(row["line_total_paise"]),
        )

    @staticmethod
    def _row_to_invoice(row: sqlite3.Row, items: list[InvoiceItem] | None = None) -> Invoice:
        total_paise = int(row["total_paise"])
        paid_paise = int(row["paid_paise"])
        effective = derive_effective_status(row["status"], total_paise, paid_paise, row["due_date"])
        return Invoice(
            id=int(row["id"]),
            invoice_number=row["invoice_number"],
            customer_id=int(row["customer_id"]),
            customer_name=row["customer_name_snapshot"],
            customer_contact=row["customer_contact_snapshot"],
            customer_email=row["customer_email_snapshot"],
            customer_address=row["customer_address_snapshot"],
            customer_gstin=row["customer_gstin_snapshot"],
            issue_date=row["issue_date"],
            due_date=row["due_date"],
            tax_mode=row["tax_mode"],
            subtotal_paise=int(row["subtotal_paise"]),
            discount_paise=int(row["discount_paise"]),
            taxable_paise=int(row["taxable_paise"]),
            cgst_paise=int(row["cgst_paise"]),
            sgst_paise=int(row["sgst_paise"]),
            igst_paise=int(row["igst_paise"]),
            tax_total_paise=int(row["tax_total_paise"]),
            total_paise=total_paise,
            paid_paise=paid_paise,
            status=row["status"],
            effective_status=effective,
            notes=row["notes"],
            pdf_path=row["pdf_path"],
            is_legacy=bool(row["is_legacy"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            items=items if items is not None else [],
        )


class PaymentRepository:
    def create(
        self,
        conn: sqlite3.Connection,
        invoice_id: int,
        amount_paise: int,
        payment_date: str,
        method: str,
        reference: str,
        notes: str,
        now: str,
    ) -> int:
        cur = conn.execute(
            """
            INSERT INTO payments (invoice_id, amount_paise, payment_date, method, reference, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (invoice_id, amount_paise, payment_date, method, reference, notes, now),
        )
        return int(cur.lastrowid)

    def find_recent_duplicate(
        self,
        conn: sqlite3.Connection,
        invoice_id: int,
        amount_paise: int,
        method: str,
        reference: str,
        payment_date: str,
    ) -> bool:
        if reference:
            row = conn.execute(
                "SELECT 1 FROM payments WHERE invoice_id = ? AND reference = ?",
                (invoice_id, reference),
            ).fetchone()
            if row:
                return True
        row = conn.execute(
            """
            SELECT 1 FROM payments
            WHERE invoice_id = ? AND amount_paise = ? AND method = ? AND payment_date = ?
            """,
            (invoice_id, amount_paise, method, payment_date),
        ).fetchone()
        return row is not None

    def list_all(
        self,
        conn: sqlite3.Connection,
        search: str = "",
        method_filter: str = "All",
        invoice_id: int | None = None,
        date_from: str = "",
        date_to: str = "",
        limit: int | None = None,
    ) -> list[Payment]:
        where = []
        params: list[object] = []

        if search.strip():
            like = f"%{search.strip()}%"
            where.append("(i.invoice_number LIKE ? OR i.customer_name_snapshot LIKE ? OR p.reference LIKE ?)")
            params.extend([like, like, like])

        if method_filter and method_filter != "All":
            where.append("p.method = ?")
            params.append(method_filter)

        if invoice_id is not None:
            where.append("p.invoice_id = ?")
            params.append(invoice_id)

        if date_from.strip():
            where.append("substr(p.payment_date, 1, 10) >= ?")
            params.append(date_from.strip())

        if date_to.strip():
            where.append("substr(p.payment_date, 1, 10) <= ?")
            params.append(date_to.strip())

        where_sql = f"WHERE {' AND '.join(where)}" if where else ""
        limit_sql = f"LIMIT {int(limit)}" if limit is not None else ""
        rows = conn.execute(
            f"""
            SELECT p.*, i.invoice_number, i.customer_name_snapshot AS customer_name
            FROM payments p
            JOIN invoices i ON i.id = p.invoice_id
            {where_sql}
            ORDER BY p.payment_date DESC, p.id DESC
            {limit_sql}
            """,
            params,
        ).fetchall()
        return [
            Payment(
                id=int(r["id"]),
                invoice_id=int(r["invoice_id"]),
                invoice_number=r["invoice_number"],
                customer_name=r["customer_name"],
                amount_paise=int(r["amount_paise"]),
                payment_date=r["payment_date"],
                method=r["method"],
                reference=r["reference"],
                notes=r["notes"],
                created_at=r["created_at"],
            )
            for r in rows
        ]


class SettingsRepository:
    def load(self, conn: sqlite3.Connection) -> AppSettings:
        rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
        data = {r["key"]: r["value"] for r in rows}
        return AppSettings(
            business_name=data.get("business_name", ""),
            business_address=data.get("business_address", ""),
            business_phone=data.get("business_phone", ""),
            business_email=data.get("business_email", ""),
            business_gstin=data.get("business_gstin", ""),
            payment_instructions=data.get("payment_instructions", ""),
            invoice_prefix=data.get("invoice_prefix", "INV-"),
            default_tax_rate_percent=Decimal(data.get("default_tax_rate_percent", "18.00")),
            default_tax_mode=data.get("default_tax_mode", "CGST_SGST"),
            default_due_days=int(data.get("default_due_days", "15")),
        )

    def save(self, conn: sqlite3.Connection, settings: AppSettings) -> None:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        pairs = {
            "business_name": settings.business_name,
            "business_address": settings.business_address,
            "business_phone": settings.business_phone,
            "business_email": settings.business_email,
            "business_gstin": settings.business_gstin,
            "payment_instructions": settings.payment_instructions,
            "invoice_prefix": settings.invoice_prefix,
            "default_tax_rate_percent": f"{settings.default_tax_rate_percent:.2f}",
            "default_tax_mode": settings.default_tax_mode,
            "default_due_days": str(settings.default_due_days),
        }
        for key, value in pairs.items():
            conn.execute(
                """
                INSERT INTO app_settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, value, now),
            )
