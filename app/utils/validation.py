"""Input validation helpers shared across the business layer."""
from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

from app.models import PAYMENT_METHODS, TAX_MODES
from app.utils.currency import percent_to_bps, rupees_to_paise, to_decimal

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._\-]")


class ValidationError(ValueError):
    """Domain validation error raised by services before DB mutation."""


def require_non_empty(value: str | None, field_name: str, max_length: int = 200) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValidationError(f"{field_name} is required.")
    if len(cleaned) > max_length:
        raise ValidationError(f"{field_name} must be at most {max_length} characters.")
    return cleaned


def optional_text(value: str | None, field_name: str, max_length: int = 500) -> str:
    cleaned = (value or "").strip()
    if len(cleaned) > max_length:
        raise ValidationError(f"{field_name} must be at most {max_length} characters.")
    return cleaned


def validate_contact(contact: str | None) -> str:
    cleaned = re.sub(r"[\s\-()]+", "", (contact or "").strip())
    if cleaned.startswith("+91") and len(cleaned) == 13:
        cleaned = cleaned[3:]
    elif cleaned.startswith("0") and len(cleaned) == 11:
        cleaned = cleaned[1:]
    if not cleaned.isdigit() or len(cleaned) != 10:
        raise ValidationError("Contact number must be a valid 10-digit Indian mobile/phone number.")
    return cleaned


def validate_email(email: str | None, required: bool = False) -> str:
    cleaned = (email or "").strip()
    if not cleaned:
        if required:
            raise ValidationError("Email address is required.")
        return ""
    if len(cleaned) > 254 or not _EMAIL_RE.match(cleaned):
        raise ValidationError("Please enter a valid email address.")
    return cleaned.lower()


def validate_gstin(gstin: str | None) -> str:
    cleaned = (gstin or "").strip().upper()
    if not cleaned:
        return ""
    if not _GSTIN_RE.match(cleaned):
        raise ValidationError("GSTIN must be a valid 15-character alphanumeric GST number.")
    return cleaned


def validate_price_paise(price: object, allow_zero: bool = False) -> int:
    try:
        paise = rupees_to_paise(price, field_name="Price")
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    if paise < 0 or (not allow_zero and paise == 0):
        msg = "Price must be greater than ₹0.00." if not allow_zero else "Price cannot be negative."
        raise ValidationError(msg)
    return paise


def validate_tax_bps(rate_percent: object) -> int:
    try:
        return percent_to_bps(rate_percent, field_name="Tax rate")
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc


def validate_quantity(quantity: object) -> int:
    if isinstance(quantity, bool):
        raise ValidationError("Quantity must be a positive whole number.")
    try:
        dec = to_decimal(quantity, field_name="Quantity")
    except ValueError as exc:
        raise ValidationError("Quantity must be a positive whole number.") from exc
    if dec != dec.to_integral_value() or dec <= 0:
        raise ValidationError("Quantity must be a positive whole number.")
    qty = int(dec)
    if qty > 1_000_000:
        raise ValidationError("Quantity exceeds maximum allowed limit (1,000,000).")
    return qty


def validate_payment_amount_paise(amount: object) -> int:
    try:
        paise = rupees_to_paise(amount, field_name="Payment amount")
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    if paise <= 0:
        raise ValidationError("Payment amount must be greater than ₹0.00.")
    return paise


def validate_payment_method(method: str | None) -> str:
    raw = (method or "").strip()
    if not raw:
        raise ValidationError("Payment method is required.")
    normalized_map = {m.lower(): m for m in PAYMENT_METHODS}
    canonical = normalized_map.get(raw.lower())
    if not canonical:
        raise ValidationError(f"Unsupported payment method '{raw}'. Choose from: {', '.join(PAYMENT_METHODS)}.")
    return canonical


def validate_tax_mode(tax_mode: str | None) -> str:
    raw = (tax_mode or "").strip().upper()
    if raw not in TAX_MODES:
        raise ValidationError(f"Unsupported tax mode '{tax_mode}'.")
    return raw


def validate_iso_date(value: str | None, field_name: str = "Date") -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValidationError(f"{field_name} is required.")
    try:
        parsed = date.fromisoformat(cleaned[:10])
    except ValueError as exc:
        raise ValidationError(f"{field_name} must be in YYYY-MM-DD format.") from exc
    return parsed.isoformat()


def validate_iso_datetime(value: str | None, field_name: str = "Date/Time") -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValidationError(f"{field_name} is required.")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    raise ValidationError(f"{field_name} must be a valid date/time (YYYY-MM-DD or YYYY-MM-DD HH:MM:SS).")


def safe_path_within(base_dir: Path, filename: str) -> Path:
    """Resolve a sanitized filename inside base_dir, rejecting path traversal."""
    sanitized = _SAFE_FILENAME_RE.sub("_", Path(filename).name).strip("._")
    if not sanitized:
        raise ValidationError("Invalid output filename.")
    resolved_base = base_dir.resolve()
    target = (resolved_base / sanitized).resolve()
    if target != resolved_base and resolved_base not in target.parents:
        raise ValidationError("Output path escapes the permitted directory.")
    return target
