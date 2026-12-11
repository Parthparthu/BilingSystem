"""Explicit, idempotent sample data loader (never invoked automatically on startup)."""
from __future__ import annotations

from pathlib import Path

from app.config import AppPaths
from app.database.connection import DatabaseManager
from app.database.migrations import ensure_migrated
from app.services.backup_service import seed_demo_data


def preload(db_path: str | Path | None = None) -> tuple[int, int]:
    """Seed sample demo customers and products once when explicitly requested."""
    paths = AppPaths.resolve(db_path=db_path)
    paths.ensure_directories()
    db = DatabaseManager(paths.db_path)
    ensure_migrated(db, backups_dir=paths.backups_dir)
    return seed_demo_data(db)


if __name__ == "__main__":
    customers_added, products_added = preload()
    print(f"Seeded {customers_added} customer(s) and {products_added} product(s).")
