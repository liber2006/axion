/**
 * E-commerce Cart API — TypeScript Implementation
 * Demonstrates all features with a comprehensive integration test scenario.
 */

import { randomUUID } from "crypto";
import { Store } from "./store";
import { UserService } from "./users";
import { ProductService } from "./products";
import { CartService } from "./cart";
import { InventoryService } from "./inventory";
import { DiscountService } from "./discounts";
import { ReviewService } from "./reviews";
import { OrderService } from "./orders";
import { CheckoutService } from "./checkout";
import { SortField, SortOrder, DiscountType, OrderStatus, Address } from "./types";

function main(): void {
  const store = new Store();

  const userSvc = new UserService(store);
  const productSvc = new ProductService(store);
  const cartSvc = new CartService(store);
  const inventorySvc = new InventoryService(store);
  const discountSvc = new DiscountService(store);
  const reviewSvc = new ReviewService(store);
  const orderSvc = new OrderService(store);
  const checkoutSvc = new CheckoutService(store, cartSvc, inventorySvc, discountSvc, orderSvc);

  console.log("=".repeat(60));
  console.log("  E-commerce Cart API — TypeScript Demo");
  console.log("=".repeat(60));

  // ── Users ─────────────────────────────────────────────────────
  console.log("\n--- User Registration ---");
  const alice = userSvc.register("alice@example.com", "alice", "secret123", "Alice", "Smith");
  const bob = userSvc.register("bob@example.com", "bob", "hunter2", "Bob", "Jones");
  console.log(`  Registered: ${alice.username} (${alice.email})`);
  console.log(`  Registered: ${bob.username} (${bob.email})`);

  const token = userSvc.login("alice@example.com", "secret123");
  const current = userSvc.getCurrentUser(token);
  console.log(`  Logged in as: ${current?.username}`);

  const addr: Address = {
    id: randomUUID(), label: "home", street: "123 Main St",
    city: "Springfield", state: "IL", zipCode: "62704", country: "US", isDefault: true,
  };
  userSvc.addAddress(alice.id, addr);
  console.log(`  Added address: ${addr.street}, ${addr.city}`);

  // ── Categories & Products ─────────────────────────────────────
  console.log("\n--- Product Catalog ---");
  const electronics = productSvc.createCategory("Electronics", "Electronic devices");
  const books = productSvc.createCategory("Books", "Physical and digital books");
  const phones = productSvc.createCategory("Phones", "Smartphones", electronics.id);
  console.log(`  Categories: ${electronics.name}, ${books.name}, ${phones.name}`);

  const laptop = productSvc.createProduct({
    name: "MacBook Pro", description: "Apple laptop 16-inch", price: 2499.99,
    categoryId: electronics.id, sku: "MBP-001", tags: ["apple", "laptop", "pro"],
  });
  const phone = productSvc.createProduct({
    name: "iPhone 15", description: "Latest iPhone model", price: 999.99,
    categoryId: phones.id, sku: "IPH-015", tags: ["apple", "phone"],
  });
  const novel = productSvc.createProduct({
    name: "The Great Gatsby", description: "Classic novel by F. Scott Fitzgerald",
    price: 12.99, categoryId: books.id, sku: "BK-001", tags: ["fiction", "classic"],
  });
  const headphones = productSvc.createProduct({
    name: "AirPods Pro", description: "Wireless noise-cancelling earbuds",
    price: 249.99, categoryId: electronics.id, sku: "APD-002", tags: ["apple", "audio"],
  });
  console.log(`  Created ${store.products.size} products`);

  const results = productSvc.searchProducts("apple", { sortBy: SortField.Price, sortOrder: SortOrder.Asc });
  console.log(`  Search 'apple': [${results.map((p) => p.name).join(", ")}]`);

  productSvc.updateProduct(laptop.id, { price: 2299.99 });
  const history = productSvc.getPriceHistory(laptop.id);
  console.log(`  ${laptop.name} price history: [${history.map((h) => `$${h.price}`).join(", ")}]`);

  productSvc.bulkUpdatePrices(new Map([[phone.id, 949.99], [headphones.id, 229.99]]));
  console.log(`  Bulk price update: iPhone=$${store.products.get(phone.id)!.price}, AirPods=$${store.products.get(headphones.id)!.price}`);

  // ── Inventory ─────────────────────────────────────────────────
  console.log("\n--- Inventory ---");
  inventorySvc.setStock(laptop.id, 50);
  inventorySvc.setStock(phone.id, 100);
  inventorySvc.setStock(novel.id, 200);
  inventorySvc.setStock(headphones.id, 5, 10);
  console.log(`  Stock set for ${store.inventory.size} products`);

  const alerts = inventorySvc.getLowStockAlerts();
  console.log(`  Low stock alerts: [${alerts.map((a) => store.products.get(a.productId)!.name).join(", ")}]`);

  // ── Shopping Cart ─────────────────────────────────────────────
  console.log("\n--- Shopping Cart ---");
  cartSvc.addItem(alice.id, laptop.id, 1);
  cartSvc.addItem(alice.id, phone.id, 2);
  cartSvc.addItem(alice.id, novel.id, 1);
  let totals = cartSvc.getTotals(alice.id);
  console.log(`  Cart: ${totals.uniqueItems} unique items, ${totals.itemCount} total, subtotal=$${totals.subtotal}`);

  cartSvc.updateQuantity(alice.id, phone.id, 1);
  totals = cartSvc.getTotals(alice.id);
  console.log(`  After update: subtotal=$${totals.subtotal}`);

  // ── Wishlist ──────────────────────────────────────────────────
  console.log("\n--- Wishlist ---");
  cartSvc.addToWishlist(alice.id, headphones.id);
  const wl = cartSvc.getOrCreateWishlist(alice.id);
  console.log(`  Wishlist items: ${wl.items.length}`);
  cartSvc.moveWishlistToCart(alice.id, headphones.id);
  totals = cartSvc.getTotals(alice.id);
  console.log(`  Moved AirPods to cart, new subtotal=$${totals.subtotal}`);

  // ── Discounts ─────────────────────────────────────────────────
  console.log("\n--- Discounts ---");
  discountSvc.createDiscount({ code: "SAVE10", discountType: DiscountType.Percentage, value: 10, minPurchase: 50 });
  discountSvc.createDiscount({ code: "FLAT50", discountType: DiscountType.FixedAmount, value: 50, minPurchase: 100 });
  discountSvc.createDiscount({
    code: "BOOKBOGO", discountType: DiscountType.BuyOneGetOne, value: 1,
    applicableCategoryIds: [books.id],
  });
  const expiring = discountSvc.createDiscount({
    code: "EXPIRED", discountType: DiscountType.Percentage, value: 20,
    expiresAt: new Date(Date.now() - 86400000),
  });
  console.log(`  Created ${store.discounts.size} discount codes`);
  const expiredNow = new Date();
  const isValid = expiring.isActive && (!expiring.expiresAt || expiredNow <= expiring.expiresAt);
  console.log(`  EXPIRED valid? ${isValid}`);

  // ── Checkout ──────────────────────────────────────────────────
  console.log("\n--- Checkout ---");
  const preview = checkoutSvc.preview(alice.id, { discountCode: "SAVE10" });
  console.log(`  Preview: subtotal=$${preview.subtotal}, discount=-$${preview.discountAmount}, tax=$${preview.taxAmount}, shipping=$${preview.shippingAmount}, total=$${preview.total}`);

  const orderId = checkoutSvc.completeCheckout(alice.id, { discountCode: "SAVE10", shippingOptionId: "standard" });
  const order = orderSvc.getOrder(orderId);
  console.log(`  Order created: ${order.id.slice(0, 8)}... total=$${order.total} status=${order.status}`);

  orderSvc.updateStatus(orderId, OrderStatus.Confirmed);
  orderSvc.updateStatus(orderId, OrderStatus.Processing, "Preparing shipment");
  orderSvc.updateStatus(orderId, OrderStatus.Shipped, "Tracking: 1Z999...");
  const statusHistory = orderSvc.getOrderStatusHistory(orderId);
  console.log(`  Status history: [${statusHistory.map((h) => h.status).join(", ")}]`);

  const userOrders = orderSvc.getUserOrders(alice.id);
  console.log(`  Alice's orders: ${userOrders.length}`);

  const laptopStock = inventorySvc.getStock(laptop.id);
  console.log(`  Laptop stock after order: ${laptopStock.quantity} (was 50)`);

  // ── Reviews ───────────────────────────────────────────────────
  console.log("\n--- Reviews ---");
  const review1 = reviewSvc.createReview(laptop.id, alice.id, 5, "Amazing laptop", "Best purchase ever!");
  console.log(`  Review by ${alice.username}: ${review1.rating}/5 - verified=${review1.isVerifiedPurchase}`);

  const review2 = reviewSvc.createReview(laptop.id, bob.id, 4, "Great but pricey", "Excellent build quality.");
  let summary = reviewSvc.getRatingSummary(laptop.id);
  console.log(`  ${laptop.name} ratings: avg=${summary.average}, count=${summary.count}`);

  reviewSvc.updateReview(review2.id, bob.id, { rating: 5, body: "Changed my mind, worth every penny!" });
  summary = reviewSvc.getRatingSummary(laptop.id);
  console.log(`  Updated ratings: avg=${summary.average}`);

  // ── Bob's Order ───────────────────────────────────────────────
  console.log("\n--- Bob's Order ---");
  const bobAddr: Address = {
    id: randomUUID(), label: "work", street: "456 Oak Ave",
    city: "Chicago", state: "IL", zipCode: "60601", country: "US", isDefault: true,
  };
  userSvc.addAddress(bob.id, bobAddr);
  cartSvc.addItem(bob.id, novel.id, 3);
  cartSvc.addItem(bob.id, headphones.id, 1);
  const bobTotals = cartSvc.getTotals(bob.id);
  console.log(`  Bob's cart: $${bobTotals.subtotal}`);

  const bobOrderId = checkoutSvc.completeCheckout(bob.id, { shippingOptionId: "express" });
  const bobOrder = orderSvc.getOrder(bobOrderId);
  console.log(`  Bob's order: total=$${bobOrder.total}`);

  console.log("\n" + "=".repeat(60));
  console.log("  Demo complete! All features exercised successfully.");
  console.log("=".repeat(60));
}

main();
