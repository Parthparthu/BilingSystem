"""Compatibility facade for database initialization and migration."""
from __future__ import annotations

from pathlib import Path

from app.config import AppPaths
from app.database.connection import DatabaseManager
from app.database.migrations import ensure_migrated


def init_db(db_path: str | Path | None = None) -> DatabaseManager:
    """Initialize or migrate the database at db_path (or the app-data default)."""
    paths = AppPaths.resolve(db_path=db_path)
    paths.ensure_directories()
    db = DatabaseManager(paths.db_path)
    ensure_migrated(db, backups_dir=paths.backups_dir)
    return db
