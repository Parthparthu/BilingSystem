"""Automated Tkinter UI integration tests on isolated databases."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path

from app.config import AppPaths
from app.database.connection import DatabaseManager
from app.database.migrations import ensure_migrated
from app.models import InvoiceItemInput
from app.services.customer_service import CustomerService
from app.services.invoice_service import InvoiceService
from app.services.product_service import ProductService
from app.ui.app_window import BillingAppWindow
from app.ui.components.dialogs import CustomerDialog, PaymentDialog, ProductDialog


def _pump(root: tk.Tk) -> None:
    root.update_idletasks()
    root.update()


def test_ui_navigation_empty_states_resize_and_large_dataset(tk_root: tk.Tk, isolated_paths: AppPaths, db: DatabaseManager) -> None:
    top = tk.Toplevel(tk_root)
    top.withdraw()
    try:
        win = BillingAppWindow(top, paths=isolated_paths, db=db)  # type: ignore[arg-type]
        _pump(tk_root)

        # Navigate across all 7 views on empty database (verifies empty states & no crashes)
        for key in ("dashboard", "customers", "products", "invoices", "payments", "reports", "settings"):
            win.navigate(key)
            _pump(tk_root)
            assert win._active_key == key

        # Resize window to minimum and wide sizes
        top.geometry("1060x680")
        _pump(tk_root)
        top.geometry("1440x900")
        _pump(tk_root)

        # Populate large dataset (60 customers, 60 products, 40 invoices)
        c_svc = CustomerService(db)
        p_svc = ProductService(db)
        i_svc = InvoiceService(db, isolated_paths.invoices_dir)

        c_ids = [c_svc.create_customer(f"Customer {i:03d}", f"980000{i:04d}").id for i in range(60)]
        p_ids = [p_svc.create_product(f"Product {i:03d}", f"{100 + i}.00").id for i in range(60)]
        for i in range(40):
            cid = c_ids[i]
            pid = p_ids[i]
            assert cid and pid
            i_svc.create_invoice(cid, [InvoiceItemInput(pid, 1 + (i % 4))], generate_pdf=False)

        for key in ("dashboard", "customers", "products", "invoices", "payments", "reports", "settings"):
            win.navigate(key)
            _pump(tk_root)

        assert len(win._views["customers"].table.tree.get_children()) == 60  # type: ignore[attr-defined]
        assert len(win._views["products"].table.tree.get_children()) == 60   # type: ignore[attr-defined]
        assert len(win._views["invoices"].registry_table.tree.get_children()) == 40  # type: ignore[attr-defined]

        # Switch report types cleanly with populated data
        rep_view = win._views["reports"]
        for rtype in rep_view.REPORT_TYPES:  # type: ignore[attr-defined]
            rep_view.report_var.set(rtype)  # type: ignore[attr-defined]
            rep_view.refresh()  # type: ignore[attr-defined]
            _pump(tk_root)

        # Exercise Invoice Builder flow
        win.open_new_invoice()
        _pump(tk_root)
        inv_view = win._views["invoices"]
        inv_view._add_draft_item()  # type: ignore[attr-defined]
        assert len(inv_view._draft_items) == 1  # type: ignore[attr-defined]
        inv_view._submit_invoice(generate_pdf=True)  # type: ignore[attr-defined]
        _pump(tk_root)
        assert len(inv_view.registry_table.tree.get_children()) == 41  # type: ignore[attr-defined]
    finally:
        top.destroy()


def test_ui_dialog_validation_feedback(tk_root: tk.Tk, isolated_paths: AppPaths, db: DatabaseManager) -> None:
    top = tk.Toplevel(tk_root)
    top.withdraw()
    try:
        win = BillingAppWindow(top, paths=isolated_paths, db=db)  # type: ignore[arg-type]
        _pump(tk_root)

        # CustomerDialog rejects invalid contact and keeps dialog open with error text
        dlg = CustomerDialog(top, on_save=lambda d: win.customer_service.create_customer(**d))
        dlg.name_var.set("Test User")
        dlg.contact_var.set("123")
        dlg._submit()
        _pump(tk_root)
        assert dlg.saved is False
        assert win.customer_service.list_customers() == []
        assert "10-digit" in dlg.error_lbl.cget("text")
        dlg.destroy()

        # ProductDialog rejects negative price
        p_dlg = ProductDialog(top, on_save=lambda d: win.product_service.create_product(**{k: v for k, v in d.items() if k != "is_active"}))
        p_dlg.name_var.set("Desk")
        p_dlg.price_var.set("-50")
        p_dlg._submit()
        _pump(tk_root)
        assert "greater than" in p_dlg.error_lbl.cget("text")
        p_dlg.destroy()

        # PaymentDialog handles valid submission cleanly
        cust = win.customer_service.create_customer("UI Pay User", "9812345678")
        prod = win.product_service.create_product("Item A", "500.00", tax_rate_percent="0")
        assert cust.id and prod.id
        inv = win.invoice_service.create_invoice(cust.id, [InvoiceItemInput(prod.id, 1)], tax_mode="NONE", generate_pdf=False)
        pay_dlg = PaymentDialog(
            top,
            invoices=[inv],
            on_save=lambda d: win.payment_service.record_payment(**d),
            preselected_invoice_id=inv.id,
        )
        pay_dlg._fill_full()
        pay_dlg._submit()
        _pump(tk_root)
        assert pay_dlg.saved is True
    finally:
        top.destroy()
