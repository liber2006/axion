"""
Order management: creation, status tracking, history.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional

from store import Store


class OrderStatus(Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    PROCESSING = "processing"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


@dataclass
class StatusHistoryEntry:
    status: OrderStatus
    timestamp: datetime = field(default_factory=datetime.utcnow)
    note: str = ""


@dataclass
class Order:
    id: str
    user_id: str
    items: list[dict]
    subtotal: float
    discount_amount: float
    tax_amount: float
    shipping_amount: float
    total: float
    status: OrderStatus = OrderStatus.PENDING
    shipping_address: str = ""
    discount_code: Optional[str] = None
    status_history: list[StatusHistoryEntry] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)


class OrderService:
    """Manages order lifecycle: creation, status updates, and history."""

    def __init__(self, store: Store) -> None:
        self.store = store

    # Valid status transitions
    TRANSITIONS: dict[OrderStatus, list[OrderStatus]] = {
        OrderStatus.PENDING: [OrderStatus.CONFIRMED, OrderStatus.CANCELLED],
        OrderStatus.CONFIRMED: [OrderStatus.PROCESSING, OrderStatus.CANCELLED],
        OrderStatus.PROCESSING: [OrderStatus.SHIPPED, OrderStatus.CANCELLED],
        OrderStatus.SHIPPED: [OrderStatus.DELIVERED],
        OrderStatus.DELIVERED: [OrderStatus.REFUNDED],
        OrderStatus.CANCELLED: [],
        OrderStatus.REFUNDED: [],
    }

    def create_order(
        self,
        user_id: str,
        items: list[dict],
        subtotal: float,
        discount_amount: float,
        tax_amount: float,
        shipping_amount: float,
        total: float,
        shipping_address: str = "",
        discount_code: Optional[str] = None,
    ) -> str:
        """Create a new order. Returns the order ID."""
        with self.store.lock():
            order = Order(
                id=str(uuid.uuid4()),
                user_id=user_id,
                items=items,
                subtotal=subtotal,
                discount_amount=discount_amount,
                tax_amount=tax_amount,
                shipping_amount=shipping_amount,
                total=total,
                shipping_address=shipping_address,
                discount_code=discount_code,
            )
            order.status_history.append(StatusHistoryEntry(status=OrderStatus.PENDING))
            self.store.orders[order.id] = order
            return order.id

    def get_order(self, order_id: str) -> Order:
        with self.store.lock():
            if order_id not in self.store.orders:
                raise KeyError(f"Order not found: {order_id}")
            return self.store.orders[order_id]

    def update_status(self, order_id: str, new_status: OrderStatus, note: str = "") -> Order:
        """Transition an order to a new status. Raises ValueError on invalid transition."""
        with self.store.lock():
            order = self.get_order(order_id)
            allowed = self.TRANSITIONS.get(order.status, [])
            if new_status not in allowed:
                raise ValueError(
                    f"Cannot transition from {order.status.value} to {new_status.value}"
                )
            order.status = new_status
            order.status_history.append(StatusHistoryEntry(status=new_status, note=note))
            order.updated_at = datetime.utcnow()
            return order

    def cancel_order(self, order_id: str, reason: str = "") -> Order:
        """Cancel an order if it hasn't been shipped yet."""
        return self.update_status(order_id, OrderStatus.CANCELLED, note=reason)

    def get_user_orders(
        self,
        user_id: str,
        *,
        status: Optional[OrderStatus] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> list[Order]:
        """Get order history for a user, optionally filtered by status."""
        with self.store.lock():
            orders = [o for o in self.store.orders.values() if o.user_id == user_id]
            if status is not None:
                orders = [o for o in orders if o.status == status]
            orders.sort(key=lambda o: o.created_at, reverse=True)
            return orders[offset : offset + limit]

    def get_order_status_history(self, order_id: str) -> list[StatusHistoryEntry]:
        """Get the full status history for an order."""
        with self.store.lock():
            order = self.get_order(order_id)
            return list(order.status_history)
