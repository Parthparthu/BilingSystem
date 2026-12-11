"""Settings view: business profile, tax/invoice defaults, database backup/restore, and sample data."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Callable

from app.config import AppPaths
from app.database.connection import DatabaseManager
from app.models import TAX_MODE_LABELS, TAX_MODES
from app.services.backup_service import BackupService, seed_demo_data
from app.services.settings_service import SettingsService
from app.ui.components.dialogs import ConfirmDialog
from app.ui.components.widgets import Card
from app.ui.theme import COLORS, FONTS


class SettingsView(tk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        paths: AppPaths,
        db: DatabaseManager,
        settings_service: SettingsService,
        backup_service: BackupService,
        notify: Callable[[str, str], None],
        on_data_changed: Callable[[], None],
    ) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.paths = paths
        self.db = db
        self.settings_service = settings_service
        self.backup_service = backup_service
        self.notify = notify
        self.on_data_changed = on_data_changed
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

        cols = tk.Frame(self.inner, bg=COLORS["bg"])
        cols.pack(fill="both", expand=True, padx=20, pady=16)
        cols.grid_columnconfigure(0, weight=1)
        cols.grid_columnconfigure(1, weight=1)

        # Business Profile Card
        biz_card = Card(cols, padding=16)
        biz_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=(0, 14))
        tk.Label(biz_card.body, text="Business Profile (Shown on Invoices)", bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h3"], anchor="w").pack(fill="x", pady=(0, 10))

        self.biz_name_var = tk.StringVar()
        self.biz_addr_var = tk.StringVar()
        self.biz_phone_var = tk.StringVar()
        self.biz_email_var = tk.StringVar()
        self.biz_gstin_var = tk.StringVar()
        self.pay_inst_var = tk.StringVar()

        for label, var in [
            ("Business / Legal Name", self.biz_name_var),
            ("Business Address", self.biz_addr_var),
            ("Phone (10-digit)", self.biz_phone_var),
            ("Email", self.biz_email_var),
            ("GSTIN (Optional)", self.biz_gstin_var),
            ("Payment Instructions (Bank / UPI Note)", self.pay_inst_var),
        ]:
            ttk.Label(biz_card.body, text=label, style="FieldLabel.TLabel").pack(anchor="w", pady=(6, 2))
            ttk.Entry(biz_card.body, textvariable=var).pack(fill="x")

        # Tax & Invoice Defaults Card
        tax_card = Card(cols, padding=16)
        tax_card.grid(row=0, column=1, sticky="nsew", padx=(10, 0), pady=(0, 14))
        tk.Label(tax_card.body, text="Tax & Invoice Defaults", bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h3"], anchor="w").pack(fill="x", pady=(0, 10))

        self.prefix_var = tk.StringVar()
        self.tax_rate_var = tk.StringVar()
        self.tax_mode_var = tk.StringVar()
        self.due_days_var = tk.StringVar()

        ttk.Label(tax_card.body, text="Invoice Number Prefix", style="FieldLabel.TLabel").pack(anchor="w", pady=(6, 2))
        ttk.Entry(tax_card.body, textvariable=self.prefix_var).pack(fill="x")

        ttk.Label(tax_card.body, text="Default GST Rate (%)", style="FieldLabel.TLabel").pack(anchor="w", pady=(8, 2))
        ttk.Entry(tax_card.body, textvariable=self.tax_rate_var).pack(fill="x")

        ttk.Label(tax_card.body, text="Default Tax Treatment", style="FieldLabel.TLabel").pack(anchor="w", pady=(8, 2))
        ttk.Combobox(tax_card.body, textvariable=self.tax_mode_var, values=[TAX_MODE_LABELS[m] for m in TAX_MODES], state="readonly").pack(fill="x")

        ttk.Label(tax_card.body, text="Default Payment Due Days", style="FieldLabel.TLabel").pack(anchor="w", pady=(8, 2))
        ttk.Entry(tax_card.body, textvariable=self.due_days_var).pack(fill="x")

        ttk.Button(tax_card.body, text="Save All Settings", style="Primary.TButton", command=self._save_settings).pack(anchor="e", pady=(18, 0))

        # Database Backup, Restore & Demo Data Card
        db_card = Card(cols, padding=16)
        db_card.grid(row=1, column=0, columnspan=2, sticky="ew")
        tk.Label(db_card.body, text="Database Maintenance, Backup & Demo Data", bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h3"], anchor="w").pack(fill="x", pady=(0, 6))

        tk.Label(db_card.body, text=f"Active Database: {self.paths.db_path}", bg=COLORS["surface"], fg=COLORS["text_secondary"], font=FONTS["caption"], anchor="w").pack(fill="x")
        tk.Label(db_card.body, text=f"Invoices Folder: {self.paths.invoices_dir}", bg=COLORS["surface"], fg=COLORS["text_secondary"], font=FONTS["caption"], anchor="w").pack(fill="x")
        tk.Label(db_card.body, text=f"Backups Folder: {self.paths.backups_dir}", bg=COLORS["surface"], fg=COLORS["text_secondary"], font=FONTS["caption"], anchor="w").pack(fill="x", pady=(0, 12))

        btns = tk.Frame(db_card.body, bg=COLORS["surface"])
        btns.pack(fill="x")
        ttk.Button(btns, text="Backup Database Now", style="Primary.TButton", command=self._backup_now).pack(side="left", padx=(0, 8))
        ttk.Button(btns, text="Restore from Backup", style="Secondary.TButton", command=self._restore_backup).pack(side="left", padx=(0, 8))
        ttk.Button(btns, text="Load Sample Demo Data", style="Secondary.TButton", command=self._load_demo_data).pack(side="left")

    def refresh(self) -> None:
        s = self.settings_service.get_settings()
        self.biz_name_var.set(s.business_name)
        self.biz_addr_var.set(s.business_address)
        self.biz_phone_var.set(s.business_phone)
        self.biz_email_var.set(s.business_email)
        self.biz_gstin_var.set(s.business_gstin)
        self.pay_inst_var.set(s.payment_instructions)
        self.prefix_var.set(s.invoice_prefix)
        self.tax_rate_var.set(f"{s.default_tax_rate_percent:.2f}")
        self.tax_mode_var.set(TAX_MODE_LABELS.get(s.default_tax_mode, TAX_MODE_LABELS["CGST_SGST"]))
        self.due_days_var.set(str(s.default_due_days))

    def _save_settings(self) -> None:
        rev_map = {label: code for code, label in TAX_MODE_LABELS.items()}
        tax_mode = rev_map.get(self.tax_mode_var.get(), "CGST_SGST")
        try:
            self.settings_service.save_settings(
                business_name=self.biz_name_var.get(),
                business_address=self.biz_addr_var.get(),
                business_phone=self.biz_phone_var.get(),
                business_email=self.biz_email_var.get(),
                business_gstin=self.biz_gstin_var.get(),
                payment_instructions=self.pay_inst_var.get(),
                invoice_prefix=self.prefix_var.get(),
                default_tax_rate_percent=self.tax_rate_var.get(),
                default_tax_mode=tax_mode,
                default_due_days=self.due_days_var.get(),
            )
            self.on_data_changed()
            self.notify("Settings saved successfully.", "success")
        except Exception as exc:
            self.notify(f"Could not save settings: {exc}", "error")

    def _backup_now(self) -> None:
        chosen = filedialog.asksaveasfilename(
            title="Save Database Backup",
            initialdir=str(self.paths.backups_dir),
            initialfile="billing_backup.db",
            defaultextension=".db",
            filetypes=[("SQLite Database", "*.db")],
        )
        if not chosen:
            return
        try:
            saved = self.backup_service.create_backup(Path(chosen))
            self.notify(f"Database backed up to {saved.name}.", "success")
        except Exception as exc:
            self.notify(f"Backup failed: {exc}", "error")

    def _restore_backup(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Select Database Backup to Restore",
            initialdir=str(self.paths.backups_dir),
            filetypes=[("SQLite Database", "*.db")],
        )
        if not chosen:
            return
        dlg = ConfirmDialog(
            self,
            "Restore Database",
            "Restoring a backup replaces the current active database after creating a pre-restore safety backup. Continue?",
            confirm_text="Restore Backup",
            destructive=True,
        )
        if not dlg.result:
            return
        try:
            safety = self.backup_service.restore_backup(Path(chosen))
            self.on_data_changed()
            self.notify(f"Database restored. Safety backup saved to {safety.name}.", "success")
        except Exception as exc:
            self.notify(f"Restore failed: {exc}", "error")

    def _load_demo_data(self) -> None:
        try:
            c_added, p_added = seed_demo_data(self.db)
            self.on_data_changed()
            self.notify(
                f"Demo data check complete: added {c_added} customer(s) and {p_added} product(s).",
                "info" if (c_added == 0 and p_added == 0) else "success",
            )
        except Exception as exc:
            self.notify(f"Could not load sample data: {exc}", "error")
