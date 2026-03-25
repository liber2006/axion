"""
Product catalog: CRUD, categories, search, sort, price history, and bulk operations.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional

from store import Store


class SortField(Enum):
    NAME = "name"
    PRICE = "price"
    CREATED_AT = "created_at"
    RATING = "average_rating"


class SortOrder(Enum):
    ASC = "asc"
    DESC = "desc"


@dataclass
class Category:
    id: str
    name: str
    description: str = ""
    parent_id: Optional[str] = None


@dataclass
class PriceHistoryEntry:
    price: float
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class Product:
    id: str
    name: str
    description: str
    price: float
    category_id: str
    sku: str
    image_url: str = ""
    tags: list[str] = field(default_factory=list)
    average_rating: float = 0.0
    review_count: int = 0
    is_active: bool = True
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)


class ProductService:
    """Manages product catalog, categories, search, and price history."""

    def __init__(self, store: Store) -> None:
        self.store = store

    # ── Categories ──────────────────────────────────────────────────────

    def create_category(
        self, name: str, description: str = "", parent_id: Optional[str] = None
    ) -> Category:
        with self.store.lock():
            if parent_id and parent_id not in self.store.categories:
                raise KeyError(f"Parent category not found: {parent_id}")
            cat = Category(id=str(uuid.uuid4()), name=name, description=description, parent_id=parent_id)
            self.store.categories[cat.id] = cat
            return cat

    def get_category(self, category_id: str) -> Category:
        with self.store.lock():
            if category_id not in self.store.categories:
                raise KeyError(f"Category not found: {category_id}")
            return self.store.categories[category_id]

    def list_categories(self, parent_id: Optional[str] = None) -> list[Category]:
        with self.store.lock():
            cats = list(self.store.categories.values())
            if parent_id is not None:
                cats = [c for c in cats if c.parent_id == parent_id]
            return cats

    def delete_category(self, category_id: str) -> None:
        with self.store.lock():
            if category_id not in self.store.categories:
                raise KeyError(f"Category not found: {category_id}")
            # Prevent deletion if products reference it
            for p in self.store.products.values():
                if p.category_id == category_id:
                    raise ValueError("Cannot delete category with associated products")
            del self.store.categories[category_id]

    # ── Products ────────────────────────────────────────────────────────

    def create_product(
        self,
        name: str,
        description: str,
        price: float,
        category_id: str,
        sku: str,
        image_url: str = "",
        tags: Optional[list[str]] = None,
    ) -> Product:
        if price < 0:
            raise ValueError("Price must be non-negative")
        with self.store.lock():
            if category_id not in self.store.categories:
                raise KeyError(f"Category not found: {category_id}")
            for p in self.store.products.values():
                if p.sku == sku:
                    raise ValueError(f"SKU already exists: {sku}")
            product = Product(
                id=str(uuid.uuid4()),
                name=name,
                description=description,
                price=price,
                category_id=category_id,
                sku=sku,
                image_url=image_url,
                tags=tags or [],
            )
            self.store.products[product.id] = product
            self.store.price_history[product.id] = [
                PriceHistoryEntry(price=price)
            ]
            return product

    def get_product(self, product_id: str) -> Product:
        with self.store.lock():
            if product_id not in self.store.products:
                raise KeyError(f"Product not found: {product_id}")
            return self.store.products[product_id]

    def update_product(
        self,
        product_id: str,
        *,
        name: Optional[str] = None,
        description: Optional[str] = None,
        price: Optional[float] = None,
        category_id: Optional[str] = None,
        image_url: Optional[str] = None,
        tags: Optional[list[str]] = None,
        is_active: Optional[bool] = None,
    ) -> Product:
        with self.store.lock():
            product = self.get_product(product_id)
            if name is not None:
                product.name = name
            if description is not None:
                product.description = description
            if price is not None:
                if price < 0:
                    raise ValueError("Price must be non-negative")
                if price != product.price:
                    self.store.price_history.setdefault(product_id, []).append(
                        PriceHistoryEntry(price=price)
                    )
                product.price = price
            if category_id is not None:
                if category_id not in self.store.categories:
                    raise KeyError(f"Category not found: {category_id}")
                product.category_id = category_id
            if image_url is not None:
                product.image_url = image_url
            if tags is not None:
                product.tags = tags
            if is_active is not None:
                product.is_active = is_active
            product.updated_at = datetime.utcnow()
            return product

    def delete_product(self, product_id: str) -> None:
        with self.store.lock():
            if product_id not in self.store.products:
                raise KeyError(f"Product not found: {product_id}")
            del self.store.products[product_id]

    def list_products(
        self,
        *,
        category_id: Optional[str] = None,
        active_only: bool = True,
        sort_by: SortField = SortField.NAME,
        sort_order: SortOrder = SortOrder.ASC,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Product]:
        with self.store.lock():
            products = list(self.store.products.values())
            if active_only:
                products = [p for p in products if p.is_active]
            if category_id is not None:
                products = [p for p in products if p.category_id == category_id]
            reverse = sort_order == SortOrder.DESC
            products.sort(key=lambda p: getattr(p, sort_by.value), reverse=reverse)
            return products[offset : offset + limit]

    def search_products(
        self,
        query: str,
        *,
        category_id: Optional[str] = None,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        tags: Optional[list[str]] = None,
        sort_by: SortField = SortField.NAME,
        sort_order: SortOrder = SortOrder.ASC,
    ) -> list[Product]:
        with self.store.lock():
            query_lower = query.lower()
            results: list[Product] = []
            for p in self.store.products.values():
                if not p.is_active:
                    continue
                if query_lower not in p.name.lower() and query_lower not in p.description.lower():
                    if not any(query_lower in t.lower() for t in p.tags):
                        continue
                if category_id and p.category_id != category_id:
                    continue
                if min_price is not None and p.price < min_price:
                    continue
                if max_price is not None and p.price > max_price:
                    continue
                if tags and not set(tags).issubset(set(p.tags)):
                    continue
                results.append(p)
            reverse = sort_order == SortOrder.DESC
            results.sort(key=lambda p: getattr(p, sort_by.value), reverse=reverse)
            return results

    def get_price_history(self, product_id: str) -> list[PriceHistoryEntry]:
        with self.store.lock():
            if product_id not in self.store.products:
                raise KeyError(f"Product not found: {product_id}")
            return list(self.store.price_history.get(product_id, []))

    # ── Bulk Operations ─────────────────────────────────────────────────

    def bulk_update_prices(self, updates: dict[str, float]) -> dict[str, Product]:
        """Update prices for multiple products atomically. Returns updated products."""
        with self.store.lock():
            results: dict[str, Product] = {}
            # Validate all first
            for pid, price in updates.items():
                if pid not in self.store.products:
                    raise KeyError(f"Product not found: {pid}")
                if price < 0:
                    raise ValueError(f"Price must be non-negative for product {pid}")
            # Apply all
            for pid, price in updates.items():
                product = self.store.products[pid]
                if price != product.price:
                    self.store.price_history.setdefault(pid, []).append(
                        PriceHistoryEntry(price=price)
                    )
                product.price = price
                product.updated_at = datetime.utcnow()
                results[pid] = product
            return results

    def bulk_activate(self, product_ids: list[str], active: bool) -> int:
        """Activate or deactivate multiple products. Returns count affected."""
        with self.store.lock():
            count = 0
            for pid in product_ids:
                if pid in self.store.products:
                    self.store.products[pid].is_active = active
                    self.store.products[pid].updated_at = datetime.utcnow()
                    count += 1
            return count

    def bulk_delete(self, product_ids: list[str]) -> int:
        """Delete multiple products. Returns count deleted."""
        with self.store.lock():
            count = 0
            for pid in product_ids:
                if pid in self.store.products:
                    del self.store.products[pid]
                    count += 1
            return count
