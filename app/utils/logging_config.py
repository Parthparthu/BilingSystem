"""Application logging configuration with PII-safe formatting."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def configure_logging(logs_dir: Path, level: int = logging.INFO) -> logging.Logger:
    """Configure rotating file logger under logs_dir without logging secrets or full PII."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("billing_system")
    if logger.handlers:
        return logger

    logger.setLevel(level)
    log_file = logs_dir / "billing_system.log"
    handler = RotatingFileHandler(log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    return logger


def mask_contact(contact: str) -> str:
    """Mask phone numbers in logs so full PII is not written to disk."""
    if len(contact) <= 4:
        return "****"
    return "*" * (len(contact) - 4) + contact[-4:]
