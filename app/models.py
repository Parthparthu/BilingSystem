"""Domain models and constants for the Billing System."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum


class InvoiceStatus(str, Enum):
    UNPAID = "Unpaid"
    PARTIALLY_PAID = "Partially Paid"
    PAID = "Paid"
    OVERDUE = "Overdue"


class TaxMode(str, Enum):
    CGST_SGST = "CGST_SGST"
    IGST = "IGST"
    NONE = "NONE"


PAYMENT_METHODS = ("Cash", "UPI", "Card", "Bank Transfer", "Cheque")
TAX_MODES = (TaxMode.CGST_SGST.value, TaxMode.IGST.value, TaxMode.NONE.value)
TAX_MODE_LABELS = {
    TaxMode.CGST_SGST.value: "Intra-State (CGST + SGST)",
    TaxMode.IGST.value: "Inter-State (IGST)",
    TaxMode.NONE.value: "No Tax / Exempt",
}


@dataclass
class Customer:
    id: int | None
    name: str
    contact: str
    email: str = ""
    address: str = ""
    gstin: str = ""
    is_active: bool = True
    created_at: str = ""
    updated_at: str = ""
    invoice_count: int = 0
    total_billed_paise: int = 0
    outstanding_paise: int = 0


@dataclass
class Product:
    id: int | None
    name: str
    price_paise: int
    category: str = "General"
    sku: str = ""
    hsn_sac: str = ""
    tax_rate_bps: int = 1800
    is_active: bool = True
    created_at: str = ""
    updated_at: str = ""


@dataclass
class InvoiceItemInput:
    product_id: int
    quantity: int
    unit_price_paise: int | None = None
    tax_rate_bps: int | None = None


@dataclass
class InvoiceItem:
    id: int | None
    invoice_id: int | None
    product_id: int | None
    product_name: str
    product_category: str
    hsn_sac: str
    quantity: int
    unit_price_paise: int
    tax_rate_bps: int
    line_subtotal_paise: int
    line_tax_paise: int
    line_total_paise: int


@dataclass
class Invoice:
    id: int | None
    invoice_number: str
    customer_id: int
    customer_name: str
    customer_contact: str
    customer_email: str
    customer_address: str
    customer_gstin: str
    issue_date: str
    due_date: str
    tax_mode: str
    subtotal_paise: int
    discount_paise: int
    taxable_paise: int
    cgst_paise: int
    sgst_paise: int
    igst_paise: int
    tax_total_paise: int
    total_paise: int
    paid_paise: int
    status: str
    effective_status: str
    notes: str = ""
    pdf_path: str = ""
    is_legacy: bool = False
    created_at: str = ""
    updated_at: str = ""
    items: list[InvoiceItem] = field(default_factory=list)

    @property
    def balance_paise(self) -> int:
        return max(0, self.total_paise - self.paid_paise)


@dataclass
class Payment:
    id: int | None
    invoice_id: int
    invoice_number: str
    customer_name: str
    amount_paise: int
    payment_date: str
    method: str
    reference: str = ""
    notes: str = ""
    created_at: str = ""


@dataclass
class AppSettings:
    business_name: str = ""
    business_address: str = ""
    business_phone: str = ""
    business_email: str = ""
    business_gstin: str = ""
    payment_instructions: str = ""
    invoice_prefix: str = "INV-"
    default_tax_rate_percent: Decimal = Decimal("18.00")
    default_tax_mode: str = TaxMode.CGST_SGST.value
    default_due_days: int = 15
