"""Exact Decimal-based monetary arithmetic and INR formatting utilities."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

PAISE_QUANT = Decimal("1")
RUPEE_QUANT = Decimal("0.01")
HUNDRED = Decimal("100")
TEN_THOUSAND = Decimal("10000")


def to_decimal(value: object, field_name: str = "amount") -> Decimal:
    """Parse a finite Decimal from user or numeric input without float inaccuracy."""
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a valid number.")
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, int):
        dec = Decimal(value)
    elif isinstance(value, float):
        dec = Decimal(str(value))
    elif isinstance(value, str):
        cleaned = value.strip().replace(",", "").replace("₹", "").strip()
        if not cleaned:
            raise ValueError(f"{field_name} is required.")
        try:
            dec = Decimal(cleaned)
        except InvalidOperation as exc:
            raise ValueError(f"{field_name} must be a valid number.") from exc
    else:
        raise ValueError(f"{field_name} must be a valid number.")

    if not dec.is_finite():
        raise ValueError(f"{field_name} must be a finite number.")
    return dec


def rupees_to_paise(value: object, field_name: str = "amount") -> int:
    """Convert a rupee value to integer paise using ROUND_HALF_UP."""
    dec = to_decimal(value, field_name=field_name)
    rounded = dec.quantize(RUPEE_QUANT, rounding=ROUND_HALF_UP)
    return int((rounded * HUNDRED).to_integral_exact())


def paise_to_rupees(paise: int) -> Decimal:
    """Convert integer paise to a quantized Rupee Decimal."""
    return (Decimal(int(paise)) / HUNDRED).quantize(RUPEE_QUANT, rounding=ROUND_HALF_UP)


def percent_to_bps(value: object, field_name: str = "tax rate") -> int:
    """Convert percentage (e.g. 18 or 18.5) to integer basis points (1800 or 1850)."""
    dec = to_decimal(value, field_name=field_name)
    if dec < Decimal("0") or dec > Decimal("100"):
        raise ValueError(f"{field_name} must be between 0% and 100%.")
    return int((dec * HUNDRED).quantize(PAISE_QUANT, rounding=ROUND_HALF_UP))


def bps_to_percent(bps: int) -> Decimal:
    """Convert basis points (e.g. 1800) to percentage Decimal (18.00)."""
    return (Decimal(int(bps)) / HUNDRED).quantize(RUPEE_QUANT, rounding=ROUND_HALF_UP)


def calculate_percentage_paise(base_paise: int, bps: int) -> int:
    """Compute round_half_up(base_paise * bps / 10000) as integer paise."""
    result = (Decimal(int(base_paise)) * Decimal(int(bps))) / TEN_THOUSAND
    return int(result.quantize(PAISE_QUANT, rounding=ROUND_HALF_UP))


def format_indian_grouping(integer_part: str) -> str:
    """Group digits using Indian numbering system (xx,xx,xxx)."""
    if len(integer_part) <= 3:
        return integer_part
    last_three = integer_part[-3:]
    rest = integer_part[:-3]
    groups = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    return ",".join(reversed(groups)) + "," + last_three


def format_inr(paise: int, symbol: str = "₹") -> str:
    """Format integer paise as Indian Rupee currency string (e.g. ₹1,08,914.00)."""
    negative = paise < 0
    abs_paise = abs(int(paise))
    rupees_dec = paise_to_rupees(abs_paise)
    whole, frac = f"{rupees_dec:.2f}".split(".")
    grouped = format_indian_grouping(whole)
    prefix = f"-{symbol}" if negative else symbol
    return f"{prefix}{grouped}.{frac}"
