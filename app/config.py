"""Application configuration and OS-safe path resolution."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

APP_NAME = "BillingSystem"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
LEGACY_DB_FILENAME = "sample_data.db"


def default_app_data_dir() -> Path:
    """Return a writable, CWD-independent application data directory."""
    env_dir = os.environ.get("BILLING_DATA_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()

    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if base:
            return Path(base) / APP_NAME
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        return Path(xdg) / "billing_system"
    return Path.home() / ".local" / "share" / "billing_system"


@dataclass(frozen=True)
class AppPaths:
    """Resolved filesystem paths for the running application."""

    data_dir: Path
    db_path: Path
    invoices_dir: Path
    backups_dir: Path
    logs_dir: Path
    legacy_sample_db: Path

    @classmethod
    def resolve(cls, db_path: str | Path | None = None, data_dir: str | Path | None = None) -> "AppPaths":
        resolved_data_dir = Path(data_dir).expanduser().resolve() if data_dir else default_app_data_dir()
        env_db = os.environ.get("BILLING_DB_PATH")
        if db_path is not None:
            resolved_db = Path(db_path).expanduser().resolve()
        elif env_db:
            resolved_db = Path(env_db).expanduser().resolve()
        else:
            resolved_db = resolved_data_dir / "billing.db"

        root_dir = resolved_db.parent if db_path is not None else resolved_data_dir
        return cls(
            data_dir=resolved_data_dir,
            db_path=resolved_db,
            invoices_dir=root_dir / "invoices",
            backups_dir=root_dir / "backups",
            logs_dir=root_dir / "logs",
            legacy_sample_db=PROJECT_ROOT / LEGACY_DB_FILENAME,
        )

    def ensure_directories(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.invoices_dir.mkdir(parents=True, exist_ok=True)
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
