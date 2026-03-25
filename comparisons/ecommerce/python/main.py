"""
E-commerce Cart API — Python Implementation
Demonstrates all features with a comprehensive integration test scenario.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from store import Store
from users import UserService, Address
from products import ProductService, SortField, SortOrder
from cart import CartService
from inventory import InventoryService
from discounts import DiscountService, DiscountType
from reviews import ReviewService
from orders import OrderService, OrderStatus
from checkout import CheckoutService


def main() -> None:
    """Run a full integration demo of the e-commerce system."""
    store = Store()

    # Initialize services
    user_svc = UserService(store)
    product_svc = ProductService(store)
    cart_svc = CartService(store)
    inventory_svc = InventoryService(store)
    discount_svc = DiscountService(store)
    review_svc = ReviewService(store)
    order_svc = OrderService(store)
    checkout_svc = CheckoutService(
        store, cart_svc, inventory_svc, discount_svc, order_svc
    )

    print("=" * 60)
    print("  E-commerce Cart API — Python Demo")
    print("=" * 60)

    # ── Users ───────────────────────────────────────────────────────
    print("\n--- User Registration ---")
    alice = user_svc.register("alice@example.com", "alice", "secret123", "Alice", "Smith")
    bob = user_svc.register("bob@example.com", "bob", "hunter2", "Bob", "Jones")
    print(f"  Registered: {alice.username} ({alice.email})")
    print(f"  Registered: {bob.username} ({bob.email})")

    # Login
    token = user_svc.login("alice@example.com", "secret123")
    current = user_svc.get_current_user(token)
    print(f"  Logged in as: {current.username}")

    # Address
    addr = Address(
        id=str(uuid.uuid4()), label="home",
        street="123 Main St", city="Springfield", state="IL",
        zip_code="62704", country="US", is_default=True,
    )
    user_svc.add_address(alice.id, addr)
    print(f"  Added address: {addr.street}, {addr.city}")

    # ── Categories & Products ───────────────────────────────────────
    print("\n--- Product Catalog ---")
    electronics = product_svc.create_category("Electronics", "Electronic devices")
    books = product_svc.create_category("Books", "Physical and digital books")
    phones = product_svc.create_category("Phones", "Smartphones", parent_id=electronics.id)
    print(f"  Categories: {electronics.name}, {books.name}, {phones.name}")

    laptop = product_svc.create_product(
        "MacBook Pro", "Apple laptop 16-inch", 2499.99, electronics.id, "MBP-001",
        tags=["apple", "laptop", "pro"],
    )
    phone = product_svc.create_product(
        "iPhone 15", "Latest iPhone model", 999.99, phones.id, "IPH-015",
        tags=["apple", "phone"],
    )
    novel = product_svc.create_product(
        "The Great Gatsby", "Classic novel by F. Scott Fitzgerald", 12.99, books.id, "BK-001",
        tags=["fiction", "classic"],
    )
    headphones = product_svc.create_product(
        "AirPods Pro", "Wireless noise-cancelling earbuds", 249.99, electronics.id, "APD-002",
        tags=["apple", "audio"],
    )
    print(f"  Created {len(store.products)} products")

    # Search
    results = product_svc.search_products("apple", sort_by=SortField.PRICE, sort_order=SortOrder.ASC)
    print(f"  Search 'apple': {[p.name for p in results]}")

    # Price update & history
    product_svc.update_product(laptop.id, price=2299.99)
    history = product_svc.get_price_history(laptop.id)
    print(f"  {laptop.name} price history: {[f'${h.price}' for h in history]}")

    # Bulk operations
    product_svc.bulk_update_prices({phone.id: 949.99, headphones.id: 229.99})
    print(f"  Bulk price update: iPhone=${store.products[phone.id].price}, AirPods=${store.products[headphones.id].price}")

    # ── Inventory ───────────────────────────────────────────────────
    print("\n--- Inventory ---")
    inventory_svc.set_stock(laptop.id, 50)
    inventory_svc.set_stock(phone.id, 100)
    inventory_svc.set_stock(novel.id, 200)
    inventory_svc.set_stock(headphones.id, 5, low_stock_threshold=10)
    print(f"  Stock set for {len(store.inventory)} products")

    alerts = inventory_svc.get_low_stock_alerts()
    print(f"  Low stock alerts: {[store.products[a.product_id].name for a in alerts]}")

    # ── Shopping Cart ───────────────────────────────────────────────
    print("\n--- Shopping Cart ---")
    cart_svc.add_item(alice.id, laptop.id, 1)
    cart_svc.add_item(alice.id, phone.id, 2)
    cart_svc.add_item(alice.id, novel.id, 1)
    totals = cart_svc.get_totals(alice.id)
    print(f"  Cart: {totals.unique_items} unique items, {totals.item_count} total, subtotal=${totals.subtotal}")

    cart_svc.update_quantity(alice.id, phone.id, 1)
    totals = cart_svc.get_totals(alice.id)
    print(f"  After update: subtotal=${totals.subtotal}")

    # ── Wishlist ────────────────────────────────────────────────────
    print("\n--- Wishlist ---")
    cart_svc.add_to_wishlist(alice.id, headphones.id)
    wl = cart_svc.get_or_create_wishlist(alice.id)
    print(f"  Wishlist items: {len(wl.items)}")
    cart_svc.move_wishlist_to_cart(alice.id, headphones.id)
    totals = cart_svc.get_totals(alice.id)
    print(f"  Moved AirPods to cart, new subtotal=${totals.subtotal}")

    # ── Discounts ───────────────────────────────────────────────────
    print("\n--- Discounts ---")
    pct_discount = discount_svc.create_discount(
        "SAVE10", DiscountType.PERCENTAGE, 10.0, min_purchase=50.0
    )
    fixed_discount = discount_svc.create_discount(
        "FLAT50", DiscountType.FIXED_AMOUNT, 50.0, min_purchase=100.0
    )
    bogo = discount_svc.create_discount(
        "BOOKBOGO", DiscountType.BUY_ONE_GET_ONE, 1.0,
        applicable_category_ids=[books.id],
    )
    expiring = discount_svc.create_discount(
        "EXPIRED", DiscountType.PERCENTAGE, 20.0,
        expires_at=datetime.utcnow() - timedelta(days=1),
    )
    print(f"  Created {len(store.discounts)} discount codes")
    print(f"  EXPIRED valid? {expiring.is_valid}")

    # ── Checkout Preview ────────────────────────────────────────────
    print("\n--- Checkout ---")
    preview = checkout_svc.preview(alice.id, discount_code="SAVE10")
    print(f"  Preview: subtotal=${preview.subtotal}, "
          f"discount=-${preview.discount_amount}, "
          f"tax=${preview.tax_amount}, "
          f"shipping=${preview.shipping_amount}, "
          f"total=${preview.total}")

    # Complete checkout
    order_id = checkout_svc.complete_checkout(
        alice.id,
        discount_code="SAVE10",
        shipping_option_id="standard",
    )
    order = order_svc.get_order(order_id)
    print(f"  Order created: {order.id[:8]}... total=${order.total} status={order.status.value}")

    # Order status updates
    order_svc.update_status(order_id, OrderStatus.CONFIRMED)
    order_svc.update_status(order_id, OrderStatus.PROCESSING, note="Preparing shipment")
    order_svc.update_status(order_id, OrderStatus.SHIPPED, note="Tracking: 1Z999...")
    history = order_svc.get_order_status_history(order_id)
    print(f"  Status history: {[h.status.value for h in history]}")

    # Order history
    user_orders = order_svc.get_user_orders(alice.id)
    print(f"  Alice's orders: {len(user_orders)}")

    # Check inventory after checkout
    laptop_stock = inventory_svc.get_stock(laptop.id)
    print(f"  Laptop stock after order: {laptop_stock.quantity} (was 50)")

    # ── Reviews ─────────────────────────────────────────────────────
    print("\n--- Reviews ---")
    review1 = review_svc.create_review(
        laptop.id, alice.id, 5, "Amazing laptop", "Best purchase ever!"
    )
    print(f"  Review by {alice.username}: {review1.rating}/5 - verified={review1.is_verified_purchase}")

    review2 = review_svc.create_review(
        laptop.id, bob.id, 4, "Great but pricey", "Excellent build quality."
    )
    summary = review_svc.get_rating_summary(laptop.id)
    print(f"  {laptop.name} ratings: avg={summary['average']}, count={summary['count']}")

    # Update review
    review_svc.update_review(review2.id, bob.id, rating=5, body="Changed my mind, worth every penny!")
    summary = review_svc.get_rating_summary(laptop.id)
    print(f"  Updated ratings: avg={summary['average']}")

    # ── Second order for Bob ────────────────────────────────────────
    print("\n--- Bob's Order ---")
    bob_addr = Address(
        id=str(uuid.uuid4()), label="work",
        street="456 Oak Ave", city="Chicago", state="IL",
        zip_code="60601", country="US", is_default=True,
    )
    user_svc.add_address(bob.id, bob_addr)
    cart_svc.add_item(bob.id, novel.id, 3)
    cart_svc.add_item(bob.id, headphones.id, 1)
    bob_totals = cart_svc.get_totals(bob.id)
    print(f"  Bob's cart: ${bob_totals.subtotal}")

    bob_order_id = checkout_svc.complete_checkout(bob.id, shipping_option_id="express")
    bob_order = order_svc.get_order(bob_order_id)
    print(f"  Bob's order: total=${bob_order.total}")

    print("\n" + "=" * 60)
    print("  Demo complete! All features exercised successfully.")
    print("=" * 60)


if __name__ == "__main__":
    main()
