"""Database package exposing connection management, migrations, and repositories."""
from app.database.connection import DatabaseManager
from app.database.migrations import CURRENT_SCHEMA_VERSION, ensure_migrated

__all__ = ["CURRENT_SCHEMA_VERSION", "DatabaseManager", "ensure_migrated"]
