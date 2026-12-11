"""Main desktop application window with sidebar navigation, header, and toast bar."""
from __future__ import annotations

import logging
import tkinter as tk
from tkinter import ttk

from app import __version__
from app.config import AppPaths
from app.database.connection import DatabaseManager
from app.services.backup_service import BackupService
from app.services.customer_service import CustomerService
from app.services.invoice_service import InvoiceService
from app.services.payment_service import PaymentService
from app.services.pdf_service import PdfService
from app.services.product_service import ProductService
from app.services.report_service import ReportService
from app.services.settings_service import SettingsService
from app.ui.components.widgets import ToastBanner
from app.ui.theme import COLORS, FONTS, configure_ttk_styles
from app.ui.views.customers_view import CustomersView
from app.ui.views.dashboard_view import DashboardView
from app.ui.views.invoices_view import InvoicesView
from app.ui.views.payments_view import PaymentsView
from app.ui.views.products_view import ProductsView
from app.ui.views.reports_view import ReportsView
from app.ui.views.settings_view import SettingsView

logger = logging.getLogger("billing_system.ui")


NAV_ITEMS = [
    ("dashboard", "Dashboard", "Business overview, trends, and recent activity", "Alt+1"),
    ("customers", "Customers", "Manage customer profiles, balances, and billing history", "Alt+2"),
    ("products", "Products", "Manage product catalog, pricing, and GST rates", "Alt+3"),
    ("invoices", "Invoices", "Create itemized invoices, preview totals, and export PDFs", "Alt+4"),
    ("payments", "Payments", "Record full or partial payments and track receivables", "Alt+5"),
    ("reports", "Reports", "Analyze revenue, receivables, sales, and export CSV/PDF", "Alt+6"),
    ("settings", "Settings", "Business details, tax configuration, backups, and data tools", "Alt+7"),
]


class BillingAppWindow:
    """Top-level Tkinter desktop shell wiring views to domain services."""

    def __init__(self, root: tk.Tk, paths: AppPaths, db: DatabaseManager) -> None:
        self.root = root
        self.paths = paths
        self.db = db

        self.root.title("Billing System")
        self.root.geometry("1320x820")
        self.root.minsize(1060, 680)
        self.root.configure(bg=COLORS["bg"])
        configure_ttk_styles(self.root)

        self.pdf_service = PdfService()
        self.customer_service = CustomerService(db)
        self.product_service = ProductService(db)
        self.settings_service = SettingsService(db)
        self.invoice_service = InvoiceService(db, invoices_dir=paths.invoices_dir, pdf_service=self.pdf_service)
        self.payment_service = PaymentService(db)
        self.report_service = ReportService(db, pdf_service=self.pdf_service)
        self.backup_service = BackupService(db, backups_dir=paths.backups_dir)

        self._nav_buttons: dict[str, tk.Button] = {}
        self._views: dict[str, tk.Frame] = {}
        self._active_key = "dashboard"

        self._build_shell()
        self._bind_shortcuts()
        self.navigate("dashboard")

    def _build_shell(self) -> None:
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(1, weight=1)

        # Left Sidebar
        self.sidebar = tk.Frame(self.root, bg=COLORS["sidebar_bg"], width=230)
        self.sidebar.grid(row=0, column=0, sticky="ns")
        self.sidebar.grid_propagate(False)

        brand = tk.Frame(self.sidebar, bg=COLORS["sidebar_bg"])
        brand.pack(fill="x", padx=18, pady=(20, 18))
        tk.Label(brand, text="Billing System", bg=COLORS["sidebar_bg"], fg="#FFFFFF", font=FONTS["h2"], anchor="w").pack(fill="x")
        self.biz_subtitle_lbl = tk.Label(brand, text=f"v{__version__} • INR (\u20b9)", bg=COLORS["sidebar_bg"], fg=COLORS["sidebar_text"], font=FONTS["caption"], anchor="w")
        self.biz_subtitle_lbl.pack(fill="x", pady=(2, 0))

        cta_wrap = tk.Frame(self.sidebar, bg=COLORS["sidebar_bg"])
        cta_wrap.pack(fill="x", padx=14, pady=(0, 16))
        ttk.Button(cta_wrap, text="+ New Invoice (Ctrl+N)", style="Primary.TButton", command=self.open_new_invoice).pack(fill="x")

        nav_list = tk.Frame(self.sidebar, bg=COLORS["sidebar_bg"])
        nav_list.pack(fill="both", expand=True, padx=10)
        for key, label, _desc, shortcut in NAV_ITEMS:
            btn = tk.Button(
                nav_list,
                text=f"  {label}",
                anchor="w",
                command=lambda k=key: self.navigate(k),
                bg=COLORS["sidebar_bg"],
                fg=COLORS["sidebar_text"],
                activebackground=COLORS["sidebar_hover"],
                activeforeground="#FFFFFF",
                relief="flat",
                bd=0,
                font=FONTS["nav"],
                padx=12,
                pady=10,
                cursor="hand2",
            )
            btn.pack(fill="x", pady=2)
            self._nav_buttons[key] = btn

        footer = tk.Frame(self.sidebar, bg=COLORS["sidebar_bg"])
        footer.pack(fill="x", side="bottom", padx=16, pady=14)
        tk.Label(footer, text="Local SQLite Storage", bg=COLORS["sidebar_bg"], fg=COLORS["text_muted"], font=FONTS["caption"], anchor="w").pack(fill="x")
        tk.Label(footer, text=self.paths.db_path.name, bg=COLORS["sidebar_bg"], fg=COLORS["sidebar_text"], font=FONTS["caption_bold"], anchor="w").pack(fill="x")

        # Main Content Area
        self.main_area = tk.Frame(self.root, bg=COLORS["bg"])
        self.main_area.grid(row=0, column=1, sticky="nsew")

        # Header Bar
        self.header = tk.Frame(self.main_area, bg=COLORS["surface"], highlightbackground=COLORS["border"], highlightthickness=1)
        self.header.pack(fill="x", side="top")
        hdr_inner = tk.Frame(self.header, bg=COLORS["surface"])
        hdr_inner.pack(fill="x", padx=20, pady=12)

        title_col = tk.Frame(hdr_inner, bg=COLORS["surface"])
        title_col.pack(side="left", fill="x", expand=True)
        self.page_title_lbl = tk.Label(title_col, text="Dashboard", bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h1"], anchor="w")
        self.page_title_lbl.pack(fill="x")
        self.page_desc_lbl = tk.Label(title_col, text="", bg=COLORS["surface"], fg=COLORS["text_muted"], font=FONTS["caption"], anchor="w")
        self.page_desc_lbl.pack(fill="x")

        hdr_actions = tk.Frame(hdr_inner, bg=COLORS["surface"])
        hdr_actions.pack(side="right")
        ttk.Button(hdr_actions, text="Refresh (F5)", style="Secondary.TButton", command=self.refresh_active).pack(side="left", padx=(0, 8))
        ttk.Button(hdr_actions, text="Record Payment", style="Success.TButton", command=lambda: self.open_record_payment(None)).pack(side="left")

        # Toast banner slot (stays collapsed when empty)
        self.toast_slot = tk.Frame(self.main_area, bg=COLORS["bg"])
        self.toast_slot.pack(fill="x", side="top")
        self.toast = ToastBanner(self.toast_slot)

        # View container
        self.view_stack = tk.Frame(self.main_area, bg=COLORS["bg"])
        self.view_stack.pack(fill="both", expand=True)
        self.view_stack.grid_rowconfigure(0, weight=1)
        self.view_stack.grid_columnconfigure(0, weight=1)

        self._views["dashboard"] = DashboardView(
            self.view_stack,
            report_service=self.report_service,
            on_navigate=self.navigate,
            on_open_invoice=self.open_invoice_detail,
        )
        self._views["customers"] = CustomersView(
            self.view_stack,
            customer_service=self.customer_service,
            invoice_service=self.invoice_service,
            notify=self.notify,
            on_open_invoice=self.open_invoice_detail,
        )
        self._views["products"] = ProductsView(
            self.view_stack,
            product_service=self.product_service,
            settings_service=self.settings_service,
            notify=self.notify,
        )
        self._views["invoices"] = InvoicesView(
            self.view_stack,
            invoice_service=self.invoice_service,
            customer_service=self.customer_service,
            product_service=self.product_service,
            payment_service=self.payment_service,
            settings_service=self.settings_service,
            notify=self.notify,
            on_record_payment=self.open_record_payment,
            on_data_changed=self.refresh_all,
        )
        self._views["payments"] = PaymentsView(
            self.view_stack,
            payment_service=self.payment_service,
            invoice_service=self.invoice_service,
            notify=self.notify,
            on_data_changed=self.refresh_all,
        )
        self._views["reports"] = ReportsView(
            self.view_stack,
            report_service=self.report_service,
            customer_service=self.customer_service,
            notify=self.notify,
        )
        self._views["settings"] = SettingsView(
            self.view_stack,
            paths=self.paths,
            db=self.db,
            settings_service=self.settings_service,
            backup_service=self.backup_service,
            notify=self.notify,
            on_data_changed=self.refresh_all,
        )

        for view in self._views.values():
            view.grid(row=0, column=0, sticky="nsew")

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Control-n>", lambda _e: self.open_new_invoice())
        self.root.bind("<F5>", lambda _e: self.refresh_active())
        for idx, (key, *_rest) in enumerate(NAV_ITEMS, start=1):
            self.root.bind(f"<Alt-Key-{idx}>", lambda _e, k=key: self.navigate(k))

    def notify(self, message: str, level: str = "info") -> None:
        self.toast.show(message, level=level)

    def navigate(self, key: str) -> None:
        if key not in self._views:
            return
        self._active_key = key
        for nav_key, label, desc, _sc in NAV_ITEMS:
            btn = self._nav_buttons[nav_key]
            if nav_key == key:
                btn.configure(bg=COLORS["sidebar_active"], fg=COLORS["sidebar_text_active"])
                self.page_title_lbl.configure(text=label)
                self.page_desc_lbl.configure(text=desc)
            else:
                btn.configure(bg=COLORS["sidebar_bg"], fg=COLORS["sidebar_text"])

        self._views[key].tkraise()
        self.refresh_active()

    def refresh_active(self) -> None:
        settings = self.settings_service.get_settings()
        if settings.business_name.strip():
            self.biz_subtitle_lbl.configure(text=settings.business_name.strip())
        else:
            self.biz_subtitle_lbl.configure(text=f"v{__version__} • INR (\u20b9)")

        view = self._views.get(self._active_key)
        if view is not None and hasattr(view, "refresh"):
            try:
                view.refresh()  # type: ignore[attr-defined]
            except Exception as exc:
                logger.exception("Error refreshing view %s", self._active_key)
                self.notify(f"Failed to load view data: {exc}", "error")

    def refresh_all(self) -> None:
        self.refresh_active()

    def open_new_invoice(self) -> None:
        self.navigate("invoices")
        inv_view = self._views["invoices"]
        if isinstance(inv_view, InvoicesView):
            inv_view.open_new_invoice_builder()

    def open_invoice_detail(self, invoice_id: int) -> None:
        inv_view = self._views["invoices"]
        if isinstance(inv_view, InvoicesView):
            inv_view.open_invoice_detail(invoice_id)

    def open_record_payment(self, invoice_id: int | None) -> None:
        pay_view = self._views["payments"]
        if isinstance(pay_view, PaymentsView):
            pay_view.open_record_dialog(invoice_id)
