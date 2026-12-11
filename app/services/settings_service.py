"""Application settings service with validation."""
from __future__ import annotations

import logging
import re

from app.database.connection import DatabaseManager
from app.database.repositories import SettingsRepository
from app.models import AppSettings
from app.utils.currency import to_decimal
from app.utils.validation import (
    ValidationError,
    optional_text,
    validate_contact,
    validate_email,
    validate_gstin,
    validate_tax_bps,
    validate_tax_mode,
)

logger = logging.getLogger("billing_system.settings")
_PREFIX_RE = re.compile(r"^[A-Za-z0-9\-_/]{1,12}$")


class SettingsService:
    def __init__(self, db: DatabaseManager, repo: SettingsRepository | None = None) -> None:
        self.db = db
        self.repo = repo or SettingsRepository()

    def get_settings(self) -> AppSettings:
        with self.db.read_only() as conn:
            return self.repo.load(conn)

    def save_settings(
        self,
        business_name: str,
        business_address: str,
        business_phone: str,
        business_email: str,
        business_gstin: str,
        payment_instructions: str,
        invoice_prefix: str,
        default_tax_rate_percent: object,
        default_tax_mode: str,
        default_due_days: object,
    ) -> AppSettings:
        clean_bname = optional_text(business_name, "Business name", max_length=150)
        clean_baddr = optional_text(business_address, "Business address", max_length=350)
        clean_bphone = validate_contact(business_phone) if (business_phone or "").strip() else ""
        clean_bemail = validate_email(business_email, required=False)
        clean_bgstin = validate_gstin(business_gstin)
        clean_pay_inst = optional_text(payment_instructions, "Payment instructions", max_length=400)

        clean_prefix = (invoice_prefix or "").strip()
        if not _PREFIX_RE.match(clean_prefix):
            raise ValidationError("Invoice prefix must be 1–12 characters (letters, digits, -, _, /).")

        tax_bps = validate_tax_bps(default_tax_rate_percent)
        tax_mode = validate_tax_mode(default_tax_mode)

        try:
            due_dec = to_decimal(default_due_days, "Default due days")
            if due_dec != due_dec.to_integral_value() or int(due_dec) < 0 or int(due_dec) > 365:
                raise ValidationError("Default due days must be a whole number between 0 and 365.")
            due_days = int(due_dec)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        settings = AppSettings(
            business_name=clean_bname,
            business_address=clean_baddr,
            business_phone=clean_bphone,
            business_email=clean_bemail,
            business_gstin=clean_bgstin,
            payment_instructions=clean_pay_inst,
            invoice_prefix=clean_prefix,
            default_tax_rate_percent=to_decimal(tax_bps) / 100,
            default_tax_mode=tax_mode,
            default_due_days=due_days,
        )
        with self.db.transaction() as conn:
            self.repo.save(conn, settings)
        logger.info("Updated application settings")
        return settings
