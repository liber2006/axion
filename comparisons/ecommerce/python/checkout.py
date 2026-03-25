"""
Checkout: validate cart, apply discounts, calculate tax and shipping, create order.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from store import Store
from cart import CartService
from inventory import InventoryService
from discounts import DiscountService, DiscountResult
from orders import OrderService, OrderStatus


@dataclass
class ShippingOption:
    id: str
    name: str
    price: float
    estimated_days: int


@dataclass
class CheckoutSummary:
    subtotal: float
    discount_amount: float
    tax_amount: float
    shipping_amount: float
    total: float
    discount_detail: Optional[DiscountResult] = None
    shipping_option: Optional[ShippingOption] = None
    items: list[dict] = field(default_factory=list)


SHIPPING_OPTIONS = [
    ShippingOption(id="standard", name="Standard Shipping", price=5.99, estimated_days=7),
    ShippingOption(id="express", name="Express Shipping", price=14.99, estimated_days=3),
    ShippingOption(id="overnight", name="Overnight Shipping", price=29.99, estimated_days=1),
    ShippingOption(id="free", name="Free Shipping (orders over $50)", price=0.0, estimated_days=10),
]

DEFAULT_TAX_RATE = 0.08  # 8%


class CheckoutService:
    """Orchestrates the checkout process: validation, pricing, and order creation."""

    def __init__(
        self,
        store: Store,
        cart_service: CartService,
        inventory_service: InventoryService,
        discount_service: DiscountService,
        order_service: OrderService,
    ) -> None:
        self.store = store
        self.cart_service = cart_service
        self.inventory_service = inventory_service
        self.discount_service = discount_service
        self.order_service = order_service

    def get_shipping_options(self, subtotal: float) -> list[ShippingOption]:
        """Return available shipping options. Free shipping available for orders over $50."""
        options = []
        for opt in SHIPPING_OPTIONS:
            if opt.id == "free" and subtotal < 50.0:
                continue
            options.append(opt)
        return options

    def preview(
        self,
        user_id: str,
        *,
        discount_code: Optional[str] = None,
        shipping_option_id: str = "standard",
        tax_rate: float = DEFAULT_TAX_RATE,
    ) -> CheckoutSummary:
        """
        Preview the checkout totals without creating an order.
        Validates the cart and computes all costs.
        """
        with self.store.lock():
            cart = self.cart_service.get_or_create_cart(user_id)
            if not cart.items:
                raise ValueError("Cart is empty")

            items = self._build_item_list(cart)
            subtotal = sum(i["total"] for i in items)

            # Apply discount
            discount_detail = None
            discount_amount = 0.0
            if discount_code:
                cart_tuples = [
                    (i["product_id"], i["quantity"], i["unit_price"]) for i in items
                ]
                discount_detail = self.discount_service.apply_discount(
                    discount_code, cart_tuples
                )
                discount_amount = discount_detail.total_discount

            taxable = subtotal - discount_amount
            tax_amount = round(max(0, taxable) * tax_rate, 2)

            # Shipping
            shipping_option = self._find_shipping(shipping_option_id, subtotal)
            shipping_amount = shipping_option.price

            total = round(subtotal - discount_amount + tax_amount + shipping_amount, 2)

            return CheckoutSummary(
                subtotal=round(subtotal, 2),
                discount_amount=round(discount_amount, 2),
                tax_amount=tax_amount,
                shipping_amount=shipping_amount,
                total=max(0, total),
                discount_detail=discount_detail,
                shipping_option=shipping_option,
                items=items,
            )

    def complete_checkout(
        self,
        user_id: str,
        *,
        shipping_address_id: Optional[str] = None,
        discount_code: Optional[str] = None,
        shipping_option_id: str = "standard",
        tax_rate: float = DEFAULT_TAX_RATE,
    ) -> str:
        """
        Complete the checkout: validate stock, reserve inventory, create order, clear cart.
        Returns the order ID.
        """
        with self.store.lock():
            cart = self.cart_service.get_or_create_cart(user_id)
            if not cart.items:
                raise ValueError("Cart is empty")

            # Validate user and address
            user = self.store.users.get(user_id)
            if user is None:
                raise KeyError(f"User not found: {user_id}")

            shipping_address = None
            if shipping_address_id:
                for addr in user.addresses:
                    if addr.id == shipping_address_id:
                        shipping_address = addr
                        break
                if shipping_address is None:
                    raise KeyError(f"Address not found: {shipping_address_id}")
            elif user.addresses:
                shipping_address = next((a for a in user.addresses if a.is_default), user.addresses[0])

            # Build items and validate inventory
            items = self._build_item_list(cart)
            reservation_ids: list[str] = []
            try:
                for item in items:
                    res = self.inventory_service.reserve_stock(
                        item["product_id"], item["quantity"], user_id
                    )
                    reservation_ids.append(res.id)
            except (ValueError, KeyError):
                # Roll back any reservations made so far
                for rid in reservation_ids:
                    try:
                        self.inventory_service.release_reservation(rid)
                    except KeyError:
                        pass
                raise

            # Calculate totals
            subtotal = sum(i["total"] for i in items)
            discount_amount = 0.0
            if discount_code:
                cart_tuples = [
                    (i["product_id"], i["quantity"], i["unit_price"]) for i in items
                ]
                result = self.discount_service.apply_discount(discount_code, cart_tuples)
                discount_amount = result.total_discount

            taxable = subtotal - discount_amount
            tax_amount = round(max(0, taxable) * tax_rate, 2)
            shipping_option = self._find_shipping(shipping_option_id, subtotal)
            shipping_amount = shipping_option.price
            total = round(max(0, subtotal - discount_amount + tax_amount + shipping_amount), 2)

            # Create order
            order_items = [
                {
                    "product_id": i["product_id"],
                    "product_name": i["product_name"],
                    "quantity": i["quantity"],
                    "unit_price": i["unit_price"],
                    "total": i["total"],
                }
                for i in items
            ]
            order_id = self.order_service.create_order(
                user_id=user_id,
                items=order_items,
                subtotal=round(subtotal, 2),
                discount_amount=round(discount_amount, 2),
                tax_amount=tax_amount,
                shipping_amount=shipping_amount,
                total=total,
                shipping_address=f"{shipping_address.street}, {shipping_address.city}" if shipping_address else "",
                discount_code=discount_code,
            )

            # Confirm reservations (deduct from physical stock)
            for rid in reservation_ids:
                self.inventory_service.confirm_reservation(rid)

            # Clear cart
            self.cart_service.clear_cart(user_id)

            return order_id

    def _build_item_list(self, cart) -> list[dict]:
        """Build a detailed item list from cart items (must hold lock)."""
        items = []
        for ci in cart.items:
            product = self.store.products.get(ci.product_id)
            if product is None:
                raise KeyError(f"Product not found: {ci.product_id}")
            if not product.is_active:
                raise ValueError(f"Product is not available: {product.name}")
            items.append({
                "product_id": product.id,
                "product_name": product.name,
                "quantity": ci.quantity,
                "unit_price": product.price,
                "total": round(product.price * ci.quantity, 2),
            })
        return items

    def _find_shipping(self, option_id: str, subtotal: float) -> ShippingOption:
        for opt in SHIPPING_OPTIONS:
            if opt.id == option_id:
                if opt.id == "free" and subtotal < 50.0:
                    raise ValueError("Free shipping requires a minimum order of $50")
                return opt
        raise KeyError(f"Shipping option not found: {option_id}")
