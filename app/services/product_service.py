"""Product catalog business logic and validation."""
from __future__ import annotations

import logging
from datetime import datetime

from app.database.connection import DatabaseManager
from app.database.repositories import ProductRepository
from app.models import Product
from app.utils.validation import (
    ValidationError,
    optional_text,
    require_non_empty,
    validate_price_paise,
    validate_tax_bps,
)

logger = logging.getLogger("billing_system.products")


class ProductService:
    def __init__(self, db: DatabaseManager, repo: ProductRepository | None = None) -> None:
        self.db = db
        self.repo = repo or ProductRepository()

    def list_products(
        self,
        search: str = "",
        category: str = "",
        active_filter: str = "active",
    ) -> list[Product]:
        with self.db.read_only() as conn:
            return self.repo.list_all(conn, search=search, category=category, active_filter=active_filter)

    def list_categories(self) -> list[str]:
        with self.db.read_only() as conn:
            return self.repo.list_categories(conn)

    def get_product(self, product_id: int) -> Product:
        with self.db.read_only() as conn:
            product = self.repo.get_by_id(conn, product_id)
            if not product:
                raise ValidationError(f"Product #{product_id} was not found.")
            return product

    def create_product(
        self,
        name: str,
        price: object,
        category: str = "General",
        sku: str = "",
        hsn_sac: str = "",
        tax_rate_percent: object = "18.00",
    ) -> Product:
        clean_name = require_non_empty(name, "Product name", max_length=150)
        price_paise = validate_price_paise(price, allow_zero=False)
        clean_category = optional_text(category, "Category", max_length=80) or "General"
        clean_sku = optional_text(sku, "SKU", max_length=60)
        clean_hsn = optional_text(hsn_sac, "HSN/SAC", max_length=20)
        tax_bps = validate_tax_bps(tax_rate_percent)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with self.db.transaction() as conn:
            pid = self.repo.create(
                conn,
                sku=clean_sku,
                name=clean_name,
                category=clean_category,
                hsn_sac=clean_hsn,
                price_paise=price_paise,
                tax_rate_bps=tax_bps,
                now=now,
            )
            product = self.repo.get_by_id(conn, pid)
            assert product is not None
        logger.info("Created product id=%s", pid)
        return product

    def update_product(
        self,
        product_id: int,
        name: str,
        price: object,
        category: str = "General",
        sku: str = "",
        hsn_sac: str = "",
        tax_rate_percent: object = "18.00",
        is_active: bool = True,
    ) -> Product:
        clean_name = require_non_empty(name, "Product name", max_length=150)
        price_paise = validate_price_paise(price, allow_zero=False)
        clean_category = optional_text(category, "Category", max_length=80) or "General"
        clean_sku = optional_text(sku, "SKU", max_length=60)
        clean_hsn = optional_text(hsn_sac, "HSN/SAC", max_length=20)
        tax_bps = validate_tax_bps(tax_rate_percent)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with self.db.transaction() as conn:
            existing = self.repo.get_by_id(conn, product_id)
            if not existing:
                raise ValidationError(f"Product #{product_id} does not exist.")
            self.repo.update(
                conn,
                product_id=product_id,
                sku=clean_sku,
                name=clean_name,
                category=clean_category,
                hsn_sac=clean_hsn,
                price_paise=price_paise,
                tax_rate_bps=tax_bps,
                is_active=is_active,
                now=now,
            )
            updated = self.repo.get_by_id(conn, product_id)
            assert updated is not None
        logger.info("Updated product id=%s", product_id)
        return updated

    def set_product_active(self, product_id: int, is_active: bool) -> Product:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.db.transaction() as conn:
            existing = self.repo.get_by_id(conn, product_id)
            if not existing:
                raise ValidationError(f"Product #{product_id} does not exist.")
            self.repo.set_active(conn, product_id, is_active=is_active, now=now)
            updated = self.repo.get_by_id(conn, product_id)
            assert updated is not None
        logger.info("Set product id=%s active=%s", product_id, is_active)
        return updated

    def delete_product(self, product_id: int) -> None:
        with self.db.transaction() as conn:
            existing = self.repo.get_by_id(conn, product_id)
            if not existing:
                raise ValidationError(f"Product #{product_id} does not exist.")
            refs = self.repo.count_invoice_references(conn, product_id)
            if refs > 0:
                raise ValidationError(
                    f"Cannot delete '{existing.name}' because it appears in {refs} historical invoice item(s). "
                    "Mark it inactive instead to preserve historical records."
                )
            self.repo.delete(conn, product_id)
        logger.info("Deleted product id=%s", product_id)
