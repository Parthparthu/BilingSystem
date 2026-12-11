"""Product catalog management view."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from app.models import Product
from app.services.product_service import ProductService
from app.services.settings_service import SettingsService
from app.ui.components.dialogs import ConfirmDialog, ProductDialog
from app.ui.components.widgets import Card, DataTable, SearchBar, format_status_label
from app.ui.theme import COLORS
from app.utils.currency import bps_to_percent, format_inr


class ProductsView(tk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        product_service: ProductService,
        settings_service: SettingsService,
        notify: Callable[[str, str], None],
    ) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.product_service = product_service
        self.settings_service = settings_service
        self.notify = notify
        self._products: dict[int, Product] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        toolbar = Card(self, padding=12)
        toolbar.pack(fill="x", padx=20, pady=(16, 12))

        row = tk.Frame(toolbar.body, bg=COLORS["surface"])
        row.pack(fill="x")

        self.search_bar = SearchBar(row, placeholder="Search product name, SKU, category, HSN...", on_change=lambda _q: self.refresh())
        self.search_bar.pack(side="left", fill="x", expand=True, padx=(0, 12))

        self.cat_var = tk.StringVar(value="All Categories")
        self.cat_cb = ttk.Combobox(row, textvariable=self.cat_var, values=["All Categories"], state="readonly", width=18)
        self.cat_cb.pack(side="left", padx=(0, 8))
        self.cat_cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

        self.active_var = tk.StringVar(value="active")
        active_cb = ttk.Combobox(row, textvariable=self.active_var, values=["active", "inactive", "all"], state="readonly", width=10)
        active_cb.pack(side="left", padx=(0, 12))
        active_cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

        ttk.Button(row, text="+ Add Product", style="Primary.TButton", command=self.add_product).pack(side="right")

        action_bar = tk.Frame(self, bg=COLORS["bg"])
        action_bar.pack(fill="x", padx=20, pady=(0, 8))
        self.btn_edit = ttk.Button(action_bar, text="Edit Product", style="Secondary.TButton", command=self.edit_selected)
        self.btn_edit.pack(side="left", padx=(0, 8))
        self.btn_toggle = ttk.Button(action_bar, text="Deactivate", style="Secondary.TButton", command=self.toggle_active_selected)
        self.btn_toggle.pack(side="left", padx=(0, 8))
        self.btn_delete = ttk.Button(action_bar, text="Delete", style="Danger.TButton", command=self.delete_selected)
        self.btn_delete.pack(side="left")

        self.table = DataTable(
            self,
            columns=[
                ("id", "ID", 55, "center"),
                ("sku", "SKU", 100, "w"),
                ("name", "Product Name", 230, "w"),
                ("category", "Category", 130, "w"),
                ("hsn", "HSN/SAC", 90, "w"),
                ("price", "Unit Price", 120, "e"),
                ("tax", "Tax %", 80, "e"),
                ("status", "Status", 100, "center"),
            ],
            empty_title="No matching products",
            empty_message="Add a product using '+ Add Product' or adjust your filters.",
            on_select=lambda _p: self._update_action_buttons(),
            on_double_click=lambda _pid: self.edit_selected(),
        )
        self.table.pack(fill="both", expand=True, padx=20, pady=(0, 20))
        self._update_action_buttons()

    def _update_action_buttons(self) -> None:
        pid = self.table.selected_payload()
        has_sel = pid is not None
        for btn in (self.btn_edit, self.btn_toggle, self.btn_delete):
            if has_sel:
                btn.state(["!disabled"])
            else:
                btn.state(["disabled"])
        if has_sel and pid in self._products:
            prod = self._products[pid]
            self.btn_toggle.configure(text="Activate" if not prod.is_active else "Deactivate")

    def refresh(self) -> None:
        categories = ["All Categories"] + self.product_service.list_categories()
        self.cat_cb.configure(values=categories)
        if self.cat_var.get() not in categories:
            self.cat_var.set("All Categories")

        products = self.product_service.list_products(
            search=self.search_bar.get(),
            category=self.cat_var.get(),
            active_filter=self.active_var.get(),
        )
        self._products = {p.id: p for p in products if p.id is not None}
        rows = []
        for p in products:
            status_str = "Active" if p.is_active else "Inactive"
            tag = None if p.is_active else "status_archived"
            rows.append(
                (
                    (
                        p.id,
                        p.sku or "-",
                        p.name,
                        p.category,
                        p.hsn_sac or "-",
                        format_inr(p.price_paise),
                        f"{bps_to_percent(p.tax_rate_bps):.2f}%",
                        format_status_label(status_str),
                    ),
                    p.id,
                    tag,
                )
            )
        self.table.set_rows(rows)
        self._update_action_buttons()

    def add_product(self) -> None:
        settings = self.settings_service.get_settings()

        def save(data: dict) -> None:
            data.pop("is_active", None)
            created = self.product_service.create_product(**data)
            self.notify(f"Product '{created.name}' added.", "success")
            self.refresh()

        ProductDialog(self, on_save=save, default_tax_percent=f"{settings.default_tax_rate_percent:.2f}")

    def edit_selected(self) -> None:
        pid = self.table.selected_payload()
        if pid is None:
            return
        prod = self.product_service.get_product(pid)

        def save(data: dict) -> None:
            updated = self.product_service.update_product(pid, **data)
            self.notify(f"Product '{updated.name}' updated. Historical invoices remain unchanged.", "success")
            self.refresh()

        ProductDialog(self, on_save=save, product=prod)

    def toggle_active_selected(self) -> None:
        pid = self.table.selected_payload()
        if pid is None:
            return
        prod = self.product_service.get_product(pid)
        new_state = not prod.is_active
        try:
            self.product_service.set_product_active(pid, new_state)
            self.notify(f"Product '{prod.name}' {'activated' if new_state else 'deactivated'}.", "success")
            self.refresh()
        except Exception as exc:
            self.notify(str(exc), "error")

    def delete_selected(self) -> None:
        pid = self.table.selected_payload()
        if pid is None:
            return
        prod = self.product_service.get_product(pid)
        dlg = ConfirmDialog(
            self,
            "Delete Product",
            f"Permanently delete '{prod.name}'? Products referenced by invoices cannot be deleted.",
            confirm_text="Delete",
            destructive=True,
        )
        if dlg.result:
            try:
                self.product_service.delete_product(pid)
                self.notify(f"Product '{prod.name}' deleted.", "success")
                self.refresh()
            except Exception as exc:
                self.notify(str(exc), "error")
