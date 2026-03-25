"""
In-memory data store for the e-commerce application.
Provides thread-safe storage for all domain entities.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Store:
    """Central in-memory data store for all e-commerce entities."""

    products: dict[str, Any] = field(default_factory=dict)
    categories: dict[str, Any] = field(default_factory=dict)
    carts: dict[str, Any] = field(default_factory=dict)
    inventory: dict[str, Any] = field(default_factory=dict)
    discounts: dict[str, Any] = field(default_factory=dict)
    orders: dict[str, Any] = field(default_factory=dict)
    users: dict[str, Any] = field(default_factory=dict)
    reviews: dict[str, Any] = field(default_factory=dict)
    wishlists: dict[str, Any] = field(default_factory=dict)
    price_history: dict[str, list[Any]] = field(default_factory=dict)
    inventory_reservations: dict[str, Any] = field(default_factory=dict)
    sessions: dict[str, str] = field(default_factory=dict)
    _lock: threading.RLock = field(default_factory=threading.RLock)

    def lock(self) -> threading.RLock:
        """Return the store-wide reentrant lock."""
        return self._lock
