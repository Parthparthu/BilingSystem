"""Shared pytest fixtures using isolated temporary databases."""
from __future__ import annotations

from pathlib import Path
import tkinter as tk

import pytest

from app.config import AppPaths
from app.database.connection import DatabaseManager
from app.database.migrations import ensure_migrated
from app.services.backup_service import BackupService
from app.services.customer_service import CustomerService
from app.services.invoice_service import InvoiceService
from app.services.payment_service import PaymentService
from app.services.pdf_service import PdfService
from app.services.product_service import ProductService
from app.services.report_service import ReportService
from app.services.settings_service import SettingsService


@pytest.fixture(scope="session")
def tk_root():
    root = tk.Tk()
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture()
def isolated_paths(tmp_path: Path) -> AppPaths:
    data_dir = tmp_path / "app_data"
    paths = AppPaths.resolve(db_path=data_dir / "billing.db", data_dir=data_dir)
    paths.ensure_directories()
    return paths


@pytest.fixture()
def db(isolated_paths: AppPaths) -> DatabaseManager:
    manager = DatabaseManager(isolated_paths.db_path)
    ensure_migrated(manager, backups_dir=isolated_paths.backups_dir)
    return manager


@pytest.fixture()
def services(db: DatabaseManager, isolated_paths: AppPaths) -> dict:
    pdf_svc = PdfService()
    return {
        "paths": isolated_paths,
        "db": db,
        "customers": CustomerService(db),
        "products": ProductService(db),
        "settings": SettingsService(db),
        "invoices": InvoiceService(db, invoices_dir=isolated_paths.invoices_dir, pdf_service=pdf_svc),
        "payments": PaymentService(db),
        "reports": ReportService(db, pdf_service=pdf_svc),
        "backup": BackupService(db, backups_dir=isolated_paths.backups_dir),
        "pdf": pdf_svc,
    }
