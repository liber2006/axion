"""
Inventory management: stock levels, reservations, low-stock alerts.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from store import Store


@dataclass
class InventoryItem:
    product_id: str
    quantity: int
    reserved: int = 0
    low_stock_threshold: int = 10
    updated_at: datetime = field(default_factory=datetime.utcnow)

    @property
    def available(self) -> int:
        return max(0, self.quantity - self.reserved)

    @property
    def is_low_stock(self) -> bool:
        return self.available <= self.low_stock_threshold


@dataclass
class Reservation:
    id: str
    product_id: str
    quantity: int
    user_id: str
    expires_at: datetime
    created_at: datetime = field(default_factory=datetime.utcnow)
    is_active: bool = True


class InventoryService:
    """Manages stock levels, reservations, and low-stock alerts."""

    DEFAULT_RESERVATION_TTL = timedelta(minutes=15)

    def __init__(self, store: Store) -> None:
        self.store = store

    def set_stock(self, product_id: str, quantity: int, low_stock_threshold: int = 10) -> InventoryItem:
        """Set the stock level for a product."""
        if quantity < 0:
            raise ValueError("Quantity must be non-negative")
        with self.store.lock():
            if product_id not in self.store.products:
                raise KeyError(f"Product not found: {product_id}")
            item = self.store.inventory.get(product_id)
            if item is None:
                item = InventoryItem(
                    product_id=product_id,
                    quantity=quantity,
                    low_stock_threshold=low_stock_threshold,
                )
                self.store.inventory[product_id] = item
            else:
                item.quantity = quantity
                item.low_stock_threshold = low_stock_threshold
                item.updated_at = datetime.utcnow()
            return item

    def get_stock(self, product_id: str) -> InventoryItem:
        """Get inventory info for a product."""
        with self.store.lock():
            if product_id not in self.store.inventory:
                raise KeyError(f"No inventory record for product: {product_id}")
            return self.store.inventory[product_id]

    def adjust_stock(self, product_id: str, delta: int) -> InventoryItem:
        """Adjust stock by a delta (positive to add, negative to remove)."""
        with self.store.lock():
            item = self.get_stock(product_id)
            new_qty = item.quantity + delta
            if new_qty < 0:
                raise ValueError(
                    f"Insufficient stock: have {item.quantity}, tried to remove {abs(delta)}"
                )
            item.quantity = new_qty
            item.updated_at = datetime.utcnow()
            return item

    def reserve_stock(
        self,
        product_id: str,
        quantity: int,
        user_id: str,
        ttl: Optional[timedelta] = None,
    ) -> Reservation:
        """Reserve stock for a user. Raises ValueError if insufficient available stock."""
        if quantity <= 0:
            raise ValueError("Reservation quantity must be positive")
        ttl = ttl or self.DEFAULT_RESERVATION_TTL
        with self.store.lock():
            self._expire_reservations(product_id)
            item = self.get_stock(product_id)
            if item.available < quantity:
                raise ValueError(
                    f"Insufficient available stock: {item.available} available, {quantity} requested"
                )
            reservation = Reservation(
                id=str(uuid.uuid4()),
                product_id=product_id,
                quantity=quantity,
                user_id=user_id,
                expires_at=datetime.utcnow() + ttl,
            )
            item.reserved += quantity
            item.updated_at = datetime.utcnow()
            self.store.inventory_reservations[reservation.id] = reservation
            return reservation

    def release_reservation(self, reservation_id: str) -> None:
        """Release a reservation, returning stock to available pool."""
        with self.store.lock():
            res = self.store.inventory_reservations.get(reservation_id)
            if res is None or not res.is_active:
                raise KeyError(f"Active reservation not found: {reservation_id}")
            res.is_active = False
            item = self.store.inventory.get(res.product_id)
            if item:
                item.reserved = max(0, item.reserved - res.quantity)
                item.updated_at = datetime.utcnow()

    def confirm_reservation(self, reservation_id: str) -> None:
        """Confirm a reservation (deduct from physical stock and release reservation)."""
        with self.store.lock():
            res = self.store.inventory_reservations.get(reservation_id)
            if res is None or not res.is_active:
                raise KeyError(f"Active reservation not found: {reservation_id}")
            res.is_active = False
            item = self.store.inventory.get(res.product_id)
            if item:
                item.quantity -= res.quantity
                item.reserved = max(0, item.reserved - res.quantity)
                item.updated_at = datetime.utcnow()

    def get_low_stock_alerts(self) -> list[InventoryItem]:
        """Return all inventory items at or below their low-stock threshold."""
        with self.store.lock():
            return [item for item in self.store.inventory.values() if item.is_low_stock]

    def bulk_set_stock(self, updates: dict[str, int]) -> dict[str, InventoryItem]:
        """Set stock for multiple products atomically."""
        with self.store.lock():
            results: dict[str, InventoryItem] = {}
            for pid, qty in updates.items():
                results[pid] = self.set_stock(pid, qty)
            return results

    def _expire_reservations(self, product_id: str) -> None:
        """Expire stale reservations for a given product (must hold lock)."""
        now = datetime.utcnow()
        for res in list(self.store.inventory_reservations.values()):
            if res.product_id == product_id and res.is_active and res.expires_at <= now:
                res.is_active = False
                item = self.store.inventory.get(product_id)
                if item:
                    item.reserved = max(0, item.reserved - res.quantity)
