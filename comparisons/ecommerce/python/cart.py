"""
Shopping cart: add, remove, update items, compute totals, wishlists.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from store import Store


@dataclass
class CartItem:
    product_id: str
    quantity: int
    added_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class Cart:
    id: str
    user_id: str
    items: list[CartItem] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class CartTotals:
    subtotal: float
    item_count: int
    unique_items: int


@dataclass
class WishlistItem:
    product_id: str
    added_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class Wishlist:
    id: str
    user_id: str
    items: list[WishlistItem] = field(default_factory=list)


class CartService:
    """Manages shopping carts and wishlists."""

    def __init__(self, store: Store) -> None:
        self.store = store

    # ── Cart ────────────────────────────────────────────────────────────

    def get_or_create_cart(self, user_id: str) -> Cart:
        """Get the user's cart or create one if it doesn't exist."""
        with self.store.lock():
            for cart in self.store.carts.values():
                if cart.user_id == user_id:
                    return cart
            cart = Cart(id=str(uuid.uuid4()), user_id=user_id)
            self.store.carts[cart.id] = cart
            return cart

    def add_item(self, user_id: str, product_id: str, quantity: int = 1) -> Cart:
        """Add a product to the cart or increase its quantity."""
        if quantity <= 0:
            raise ValueError("Quantity must be positive")
        with self.store.lock():
            if product_id not in self.store.products:
                raise KeyError(f"Product not found: {product_id}")
            if not self.store.products[product_id].is_active:
                raise ValueError("Product is not available")
            cart = self.get_or_create_cart(user_id)
            for item in cart.items:
                if item.product_id == product_id:
                    item.quantity += quantity
                    cart.updated_at = datetime.utcnow()
                    return cart
            cart.items.append(CartItem(product_id=product_id, quantity=quantity))
            cart.updated_at = datetime.utcnow()
            return cart

    def remove_item(self, user_id: str, product_id: str) -> Cart:
        """Remove a product entirely from the cart."""
        with self.store.lock():
            cart = self.get_or_create_cart(user_id)
            original_len = len(cart.items)
            cart.items = [i for i in cart.items if i.product_id != product_id]
            if len(cart.items) == original_len:
                raise KeyError(f"Product not in cart: {product_id}")
            cart.updated_at = datetime.utcnow()
            return cart

    def update_quantity(self, user_id: str, product_id: str, quantity: int) -> Cart:
        """Set the quantity for a product in the cart."""
        if quantity <= 0:
            return self.remove_item(user_id, product_id)
        with self.store.lock():
            cart = self.get_or_create_cart(user_id)
            for item in cart.items:
                if item.product_id == product_id:
                    item.quantity = quantity
                    cart.updated_at = datetime.utcnow()
                    return cart
            raise KeyError(f"Product not in cart: {product_id}")

    def clear_cart(self, user_id: str) -> Cart:
        """Remove all items from the cart."""
        with self.store.lock():
            cart = self.get_or_create_cart(user_id)
            cart.items.clear()
            cart.updated_at = datetime.utcnow()
            return cart

    def get_totals(self, user_id: str) -> CartTotals:
        """Calculate cart totals using current product prices."""
        with self.store.lock():
            cart = self.get_or_create_cart(user_id)
            subtotal = 0.0
            item_count = 0
            for item in cart.items:
                product = self.store.products.get(item.product_id)
                if product:
                    subtotal += product.price * item.quantity
                    item_count += item.quantity
            return CartTotals(
                subtotal=round(subtotal, 2),
                item_count=item_count,
                unique_items=len(cart.items),
            )

    # ── Wishlist ────────────────────────────────────────────────────────

    def get_or_create_wishlist(self, user_id: str) -> Wishlist:
        with self.store.lock():
            for wl in self.store.wishlists.values():
                if wl.user_id == user_id:
                    return wl
            wl = Wishlist(id=str(uuid.uuid4()), user_id=user_id)
            self.store.wishlists[wl.id] = wl
            return wl

    def add_to_wishlist(self, user_id: str, product_id: str) -> Wishlist:
        """Add a product to the wishlist."""
        with self.store.lock():
            if product_id not in self.store.products:
                raise KeyError(f"Product not found: {product_id}")
            wl = self.get_or_create_wishlist(user_id)
            if any(i.product_id == product_id for i in wl.items):
                raise ValueError("Product already in wishlist")
            wl.items.append(WishlistItem(product_id=product_id))
            return wl

    def remove_from_wishlist(self, user_id: str, product_id: str) -> Wishlist:
        """Remove a product from the wishlist."""
        with self.store.lock():
            wl = self.get_or_create_wishlist(user_id)
            original_len = len(wl.items)
            wl.items = [i for i in wl.items if i.product_id != product_id]
            if len(wl.items) == original_len:
                raise KeyError(f"Product not in wishlist: {product_id}")
            return wl

    def move_wishlist_to_cart(self, user_id: str, product_id: str) -> Cart:
        """Move an item from the wishlist to the cart."""
        with self.store.lock():
            self.remove_from_wishlist(user_id, product_id)
            return self.add_item(user_id, product_id, quantity=1)
