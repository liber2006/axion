"""
Discount system: percentage, fixed-amount, BOGO, minimum purchase, expiry.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional

from store import Store


class DiscountType(Enum):
    PERCENTAGE = "percentage"
    FIXED_AMOUNT = "fixed_amount"
    BUY_ONE_GET_ONE = "buy_one_get_one"


@dataclass
class Discount:
    id: str
    code: str
    discount_type: DiscountType
    value: float  # percentage (0-100) or fixed amount
    min_purchase: float = 0.0
    max_uses: Optional[int] = None
    times_used: int = 0
    applicable_product_ids: list[str] = field(default_factory=list)
    applicable_category_ids: list[str] = field(default_factory=list)
    starts_at: datetime = field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None
    is_active: bool = True
    created_at: datetime = field(default_factory=datetime.utcnow)

    @property
    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return datetime.utcnow() > self.expires_at

    @property
    def is_valid(self) -> bool:
        if not self.is_active:
            return False
        if self.is_expired:
            return False
        if self.max_uses is not None and self.times_used >= self.max_uses:
            return False
        now = datetime.utcnow()
        if now < self.starts_at:
            return False
        return True


@dataclass
class DiscountResult:
    """The result of applying a discount to a set of cart items."""
    discount_id: str
    code: str
    discount_type: DiscountType
    total_discount: float
    per_item_discounts: dict[str, float] = field(default_factory=dict)


class DiscountService:
    """Manages discount creation, validation, and application."""

    def __init__(self, store: Store) -> None:
        self.store = store

    def create_discount(
        self,
        code: str,
        discount_type: DiscountType,
        value: float,
        *,
        min_purchase: float = 0.0,
        max_uses: Optional[int] = None,
        applicable_product_ids: Optional[list[str]] = None,
        applicable_category_ids: Optional[list[str]] = None,
        starts_at: Optional[datetime] = None,
        expires_at: Optional[datetime] = None,
    ) -> Discount:
        """Create a new discount code."""
        if value <= 0:
            raise ValueError("Discount value must be positive")
        if discount_type == DiscountType.PERCENTAGE and value > 100:
            raise ValueError("Percentage discount cannot exceed 100%")
        with self.store.lock():
            for d in self.store.discounts.values():
                if d.code.upper() == code.upper():
                    raise ValueError(f"Discount code already exists: {code}")
            discount = Discount(
                id=str(uuid.uuid4()),
                code=code.upper(),
                discount_type=discount_type,
                value=value,
                min_purchase=min_purchase,
                max_uses=max_uses,
                applicable_product_ids=applicable_product_ids or [],
                applicable_category_ids=applicable_category_ids or [],
                starts_at=starts_at or datetime.utcnow(),
                expires_at=expires_at,
            )
            self.store.discounts[discount.id] = discount
            return discount

    def get_discount(self, discount_id: str) -> Discount:
        with self.store.lock():
            if discount_id not in self.store.discounts:
                raise KeyError(f"Discount not found: {discount_id}")
            return self.store.discounts[discount_id]

    def find_by_code(self, code: str) -> Discount:
        """Look up a discount by its code."""
        with self.store.lock():
            for d in self.store.discounts.values():
                if d.code.upper() == code.upper():
                    return d
            raise KeyError(f"Discount code not found: {code}")

    def deactivate(self, discount_id: str) -> Discount:
        with self.store.lock():
            d = self.get_discount(discount_id)
            d.is_active = False
            return d

    def validate_discount(
        self,
        code: str,
        subtotal: float,
        product_ids: list[str],
    ) -> Discount:
        """Validate that a discount code can be applied. Raises ValueError if not."""
        with self.store.lock():
            discount = self.find_by_code(code)
            if not discount.is_valid:
                raise ValueError(f"Discount code '{code}' is not currently valid")
            if subtotal < discount.min_purchase:
                raise ValueError(
                    f"Minimum purchase of ${discount.min_purchase:.2f} required"
                )
            if discount.applicable_product_ids:
                if not any(pid in discount.applicable_product_ids for pid in product_ids):
                    raise ValueError("Discount not applicable to any products in cart")
            if discount.applicable_category_ids:
                applicable = False
                for pid in product_ids:
                    product = self.store.products.get(pid)
                    if product and product.category_id in discount.applicable_category_ids:
                        applicable = True
                        break
                if not applicable:
                    raise ValueError("Discount not applicable to any product categories in cart")
            return discount

    def apply_discount(
        self,
        code: str,
        cart_items: list[tuple[str, int, float]],  # (product_id, quantity, unit_price)
    ) -> DiscountResult:
        """
        Apply a discount to cart items. Returns the discount breakdown.
        Each cart item is (product_id, quantity, unit_price).
        """
        with self.store.lock():
            subtotal = sum(qty * price for _, qty, price in cart_items)
            product_ids = [pid for pid, _, _ in cart_items]
            discount = self.validate_discount(code, subtotal, product_ids)

            per_item: dict[str, float] = {}
            total_discount = 0.0

            if discount.discount_type == DiscountType.PERCENTAGE:
                for pid, qty, price in cart_items:
                    if self._is_applicable(discount, pid):
                        item_discount = round(price * qty * (discount.value / 100), 2)
                        per_item[pid] = item_discount
                        total_discount += item_discount

            elif discount.discount_type == DiscountType.FIXED_AMOUNT:
                # Distribute fixed discount proportionally across applicable items
                applicable_subtotal = sum(
                    qty * price for pid, qty, price in cart_items
                    if self._is_applicable(discount, pid)
                )
                if applicable_subtotal > 0:
                    fixed = min(discount.value, applicable_subtotal)
                    for pid, qty, price in cart_items:
                        if self._is_applicable(discount, pid):
                            proportion = (qty * price) / applicable_subtotal
                            item_discount = round(fixed * proportion, 2)
                            per_item[pid] = item_discount
                            total_discount += item_discount

            elif discount.discount_type == DiscountType.BUY_ONE_GET_ONE:
                for pid, qty, price in cart_items:
                    if self._is_applicable(discount, pid) and qty >= 2:
                        free_items = qty // 2
                        item_discount = round(price * free_items, 2)
                        per_item[pid] = item_discount
                        total_discount += item_discount

            total_discount = round(total_discount, 2)
            discount.times_used += 1

            return DiscountResult(
                discount_id=discount.id,
                code=discount.code,
                discount_type=discount.discount_type,
                total_discount=total_discount,
                per_item_discounts=per_item,
            )

    def _is_applicable(self, discount: Discount, product_id: str) -> bool:
        """Check if a discount applies to a specific product."""
        if not discount.applicable_product_ids and not discount.applicable_category_ids:
            return True
        if product_id in discount.applicable_product_ids:
            return True
        product = self.store.products.get(product_id)
        if product and product.category_id in discount.applicable_category_ids:
            return True
        return False
