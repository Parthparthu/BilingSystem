"""Customer management business logic and validation."""
from __future__ import annotations

import logging
from datetime import datetime

from app.database.connection import DatabaseManager
from app.database.repositories import CustomerRepository
from app.models import Customer
from app.utils.logging_config import mask_contact
from app.utils.validation import (
    ValidationError,
    optional_text,
    require_non_empty,
    validate_contact,
    validate_email,
    validate_gstin,
)

logger = logging.getLogger("billing_system.customers")


class CustomerService:
    def __init__(self, db: DatabaseManager, repo: CustomerRepository | None = None) -> None:
        self.db = db
        self.repo = repo or CustomerRepository()

    def list_customers(self, search: str = "", active_filter: str = "active") -> list[Customer]:
        with self.db.read_only() as conn:
            return self.repo.list_all(conn, search=search, active_filter=active_filter)

    def get_customer(self, customer_id: int) -> Customer:
        with self.db.read_only() as conn:
            customer = self.repo.get_by_id(conn, customer_id)
            if not customer:
                raise ValidationError(f"Customer #{customer_id} was not found.")
            return customer

    def create_customer(
        self,
        name: str,
        contact: str,
        email: str = "",
        address: str = "",
        gstin: str = "",
    ) -> Customer:
        clean_name = require_non_empty(name, "Customer name", max_length=120)
        clean_contact = validate_contact(contact)
        clean_email = validate_email(email, required=False)
        clean_address = optional_text(address, "Address", max_length=300)
        clean_gstin = validate_gstin(gstin)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with self.db.transaction() as conn:
            cid = self.repo.create(
                conn,
                name=clean_name,
                contact=clean_contact,
                email=clean_email,
                address=clean_address,
                gstin=clean_gstin,
                now=now,
            )
            customer = self.repo.get_by_id(conn, cid)
            assert customer is not None
        logger.info("Created customer id=%s contact=%s", cid, mask_contact(clean_contact))
        return customer

    def update_customer(
        self,
        customer_id: int,
        name: str,
        contact: str,
        email: str = "",
        address: str = "",
        gstin: str = "",
        is_active: bool = True,
    ) -> Customer:
        clean_name = require_non_empty(name, "Customer name", max_length=120)
        clean_contact = validate_contact(contact)
        clean_email = validate_email(email, required=False)
        clean_address = optional_text(address, "Address", max_length=300)
        clean_gstin = validate_gstin(gstin)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with self.db.transaction() as conn:
            existing = self.repo.get_by_id(conn, customer_id)
            if not existing:
                raise ValidationError(f"Customer #{customer_id} does not exist.")
            self.repo.update(
                conn,
                customer_id=customer_id,
                name=clean_name,
                contact=clean_contact,
                email=clean_email,
                address=clean_address,
                gstin=clean_gstin,
                is_active=is_active,
                now=now,
            )
            updated = self.repo.get_by_id(conn, customer_id)
            assert updated is not None
        logger.info("Updated customer id=%s", customer_id)
        return updated

    def set_customer_active(self, customer_id: int, is_active: bool) -> Customer:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.db.transaction() as conn:
            existing = self.repo.get_by_id(conn, customer_id)
            if not existing:
                raise ValidationError(f"Customer #{customer_id} does not exist.")
            self.repo.set_active(conn, customer_id, is_active=is_active, now=now)
            updated = self.repo.get_by_id(conn, customer_id)
            assert updated is not None
        logger.info("Set customer id=%s active=%s", customer_id, is_active)
        return updated

    def delete_customer(self, customer_id: int) -> None:
        with self.db.transaction() as conn:
            existing = self.repo.get_by_id(conn, customer_id)
            if not existing:
                raise ValidationError(f"Customer #{customer_id} does not exist.")
            invoice_count = self.repo.count_invoices(conn, customer_id)
            if invoice_count > 0:
                raise ValidationError(
                    f"Cannot delete customer '{existing.name}' because they have {invoice_count} "
                    "historical invoice(s). Archive the customer instead."
                )
            self.repo.delete(conn, customer_id)
        logger.info("Deleted customer id=%s", customer_id)
