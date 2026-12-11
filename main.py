"""Application entry point for the Billing System desktop app."""
from __future__ import annotations

import argparse
import ctypes
import logging
import os
import sys
import tkinter as tk
from tkinter import messagebox

from app.config import AppPaths
from app.services.backup_service import bootstrap_database, seed_demo_data
from app.ui.app_window import BillingAppWindow
from app.utils.logging_config import configure_logging


def _enable_windows_dpi_awareness() -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # type: ignore[attr-defined]
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()  # type: ignore[attr-defined]
        except Exception:
            pass


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Billing System Desktop Application")
    parser.add_argument("--db", dest="db_path", default=None, help="Path to SQLite database file.")
    parser.add_argument(
        "--seed-demo",
        action="store_true",
        help="Explicitly insert sample demo customers and products (idempotent).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    paths = AppPaths.resolve(db_path=args.db_path)
    paths.ensure_directories()
    logger = configure_logging(paths.logs_dir)

    try:
        db = bootstrap_database(paths)
        if args.seed_demo:
            c_added, p_added = seed_demo_data(db)
            logger.info("Explicit demo seed: added %s customers, %s products", c_added, p_added)
    except Exception as exc:
        logger.exception("Failed during application startup")
        temp_root = tk.Tk()
        temp_root.withdraw()
        messagebox.showerror("Startup Error", f"Could not initialize Billing System database:\n{exc}")
        temp_root.destroy()
        return 1

    _enable_windows_dpi_awareness()
    root = tk.Tk()
    BillingAppWindow(root, paths=paths, db=db)

    def _on_close() -> None:
        logging.getLogger("billing_system").info("Application closing cleanly")
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", _on_close)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
