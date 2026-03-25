//! E-commerce Cart API — Rust Implementation
//! Demonstrates all features with a comprehensive integration test scenario.

mod cart;
mod checkout;
mod discounts;
mod inventory;
mod orders;
mod products;
mod reviews;
mod store;
mod types;
mod users;

use chrono::{Duration, Utc};
use uuid::Uuid;

use crate::cart::CartService;
use crate::checkout::CheckoutService;
use crate::discounts::DiscountService;
use crate::inventory::InventoryService;
use crate::orders::OrderService;
use crate::products::ProductService;
use crate::reviews::ReviewService;
use crate::store::Store;
use crate::types::*;
use crate::users::UserService;

fn main() {
    let mut store = Store::default();

    println!("{}", "=".repeat(60));
    println!("  E-commerce Cart API — Rust Demo");
    println!("{}", "=".repeat(60));

    // ── Users ───────────────────────────────────────────────────────
    println!("\n--- User Registration ---");
    let alice_id = UserService::register(&mut store, "alice@example.com", "alice", "secret123", "Alice", "Smith").unwrap();
    let bob_id = UserService::register(&mut store, "bob@example.com", "bob", "hunter2", "Bob", "Jones").unwrap();
    println!("  Registered: {} ({})", store.users[&alice_id].username, store.users[&alice_id].email);
    println!("  Registered: {} ({})", store.users[&bob_id].username, store.users[&bob_id].email);

    let token = UserService::login(&mut store, "alice@example.com", "secret123").unwrap();
    let current_id = UserService::get_current_user_id(&store, &token).unwrap();
    println!("  Logged in as: {}", store.users[&current_id].username);

    let addr = Address {
        id: Uuid::new_v4().to_string(),
        label: "home".into(),
        street: "123 Main St".into(),
        city: "Springfield".into(),
        state: "IL".into(),
        zip_code: "62704".into(),
        country: "US".into(),
        is_default: true,
    };
    UserService::add_address(&mut store, &alice_id, addr).unwrap();
    println!("  Added address: 123 Main St, Springfield");

    // ── Categories & Products ───────────────────────────────────────
    println!("\n--- Product Catalog ---");
    let electronics_id = ProductService::create_category(&mut store, "Electronics", "Electronic devices", None).unwrap();
    let books_id = ProductService::create_category(&mut store, "Books", "Physical and digital books", None).unwrap();
    let phones_id = ProductService::create_category(&mut store, "Phones", "Smartphones", Some(&electronics_id)).unwrap();
    println!("  Categories: Electronics, Books, Phones");

    let laptop_id = ProductService::create_product(
        &mut store, "MacBook Pro", "Apple laptop 16-inch", 2499.99, &electronics_id, "MBP-001",
        vec!["apple".into(), "laptop".into(), "pro".into()],
    ).unwrap();
    let phone_id = ProductService::create_product(
        &mut store, "iPhone 15", "Latest iPhone model", 999.99, &phones_id, "IPH-015",
        vec!["apple".into(), "phone".into()],
    ).unwrap();
    let novel_id = ProductService::create_product(
        &mut store, "The Great Gatsby", "Classic novel by F. Scott Fitzgerald", 12.99, &books_id, "BK-001",
        vec!["fiction".into(), "classic".into()],
    ).unwrap();
    let headphones_id = ProductService::create_product(
        &mut store, "AirPods Pro", "Wireless noise-cancelling earbuds", 249.99, &electronics_id, "APD-002",
        vec!["apple".into(), "audio".into()],
    ).unwrap();
    println!("  Created {} products", store.products.len());

    let results = ProductService::search_products(&store, "apple", None, None, None, None, SortField::Price, SortOrder::Asc);
    let names: Vec<&str> = results.iter().map(|p| p.name.as_str()).collect();
    println!("  Search 'apple': {:?}", names);

    ProductService::update_product(&mut store, &laptop_id, None, None, Some(2299.99), None, None, None).unwrap();
    let history = ProductService::get_price_history(&store, &laptop_id).unwrap();
    let prices: Vec<String> = history.iter().map(|h| format!("${}", h.price)).collect();
    println!("  MacBook Pro price history: {:?}", prices);

    ProductService::bulk_update_prices(&mut store, &[
        (phone_id.clone(), 949.99),
        (headphones_id.clone(), 229.99),
    ]).unwrap();
    println!("  Bulk price update: iPhone=${}, AirPods={}",
        store.products[&phone_id].price, store.products[&headphones_id].price);

    // ── Inventory ───────────────────────────────────────────────────
    println!("\n--- Inventory ---");
    InventoryService::set_stock(&mut store, &laptop_id, 50, 10).unwrap();
    InventoryService::set_stock(&mut store, &phone_id, 100, 10).unwrap();
    InventoryService::set_stock(&mut store, &novel_id, 200, 10).unwrap();
    InventoryService::set_stock(&mut store, &headphones_id, 5, 10).unwrap();
    println!("  Stock set for {} products", store.inventory.len());

    let alerts = InventoryService::get_low_stock_alerts(&store);
    let alert_names: Vec<&str> = alerts.iter().map(|a| store.products[&a.product_id].name.as_str()).collect();
    println!("  Low stock alerts: {:?}", alert_names);

    // ── Shopping Cart ───────────────────────────────────────────────
    println!("\n--- Shopping Cart ---");
    CartService::add_item(&mut store, &alice_id, &laptop_id, 1).unwrap();
    CartService::add_item(&mut store, &alice_id, &phone_id, 2).unwrap();
    CartService::add_item(&mut store, &alice_id, &novel_id, 1).unwrap();
    let totals = CartService::get_totals(&store, &alice_id);
    println!("  Cart: {} unique items, {} total, subtotal=${}", totals.unique_items, totals.item_count, totals.subtotal);

    CartService::update_quantity(&mut store, &alice_id, &phone_id, 1).unwrap();
    let totals = CartService::get_totals(&store, &alice_id);
    println!("  After update: subtotal=${}", totals.subtotal);

    // ── Wishlist ────────────────────────────────────────────────────
    println!("\n--- Wishlist ---");
    CartService::add_to_wishlist(&mut store, &alice_id, &headphones_id).unwrap();
    let wl_count = CartService::wishlist_item_count(&store, &alice_id);
    println!("  Wishlist items: {}", wl_count);
    CartService::move_wishlist_to_cart(&mut store, &alice_id, &headphones_id).unwrap();
    let totals = CartService::get_totals(&store, &alice_id);
    println!("  Moved AirPods to cart, new subtotal=${}", totals.subtotal);

    // ── Discounts ───────────────────────────────────────────────────
    println!("\n--- Discounts ---");
    DiscountService::create_discount(
        &mut store, "SAVE10", DiscountType::Percentage, 10.0, 50.0, None, vec![], vec![], None,
    ).unwrap();
    DiscountService::create_discount(
        &mut store, "FLAT50", DiscountType::FixedAmount, 50.0, 100.0, None, vec![], vec![], None,
    ).unwrap();
    DiscountService::create_discount(
        &mut store, "BOOKBOGO", DiscountType::BuyOneGetOne, 1.0, 0.0, None, vec![],
        vec![books_id.clone()], None,
    ).unwrap();
    DiscountService::create_discount(
        &mut store, "EXPIRED", DiscountType::Percentage, 20.0, 0.0, None, vec![], vec![],
        Some(Utc::now() - Duration::days(1)),
    ).unwrap();
    println!("  Created {} discount codes", store.discounts.len());
    let expired = DiscountService::find_by_code(&store, "EXPIRED").unwrap();
    println!("  EXPIRED valid? {}", expired.is_valid());

    // ── Checkout ────────────────────────────────────────────────────
    println!("\n--- Checkout ---");
    let preview = CheckoutService::preview(&mut store, &alice_id, Some("SAVE10"), "standard", None).unwrap();
    println!("  Preview: subtotal=${}, discount=-${}, tax=${}, shipping=${}, total={}",
        preview.subtotal, preview.discount_amount, preview.tax_amount, preview.shipping_amount, preview.total);

    let order_id = CheckoutService::complete_checkout(&mut store, &alice_id, Some("SAVE10"), "standard", None).unwrap();
    let order = OrderService::get_order(&store, &order_id).unwrap();
    println!("  Order created: {}... total=${} status={}", &order.id[..8], order.total, order.status);

    OrderService::update_status(&mut store, &order_id, OrderStatus::Confirmed, "").unwrap();
    OrderService::update_status(&mut store, &order_id, OrderStatus::Processing, "Preparing shipment").unwrap();
    OrderService::update_status(&mut store, &order_id, OrderStatus::Shipped, "Tracking: 1Z999...").unwrap();
    let history = OrderService::get_order_status_history(&store, &order_id).unwrap();
    let statuses: Vec<String> = history.iter().map(|h| h.status.to_string()).collect();
    println!("  Status history: {:?}", statuses);

    let user_orders = OrderService::get_user_orders(&store, &alice_id, None, 0, 20);
    println!("  Alice's orders: {}", user_orders.len());

    let laptop_stock = InventoryService::get_stock(&store, &laptop_id).unwrap();
    println!("  Laptop stock after order: {} (was 50)", laptop_stock.quantity);

    // ── Reviews ─────────────────────────────────────────────────────
    println!("\n--- Reviews ---");
    let review1_id = ReviewService::create_review(&mut store, &laptop_id, &alice_id, 5, "Amazing laptop", "Best purchase ever!").unwrap();
    let review1 = &store.reviews[&review1_id];
    println!("  Review by alice: {}/5 - verified={}", review1.rating, review1.is_verified_purchase);

    let review2_id = ReviewService::create_review(&mut store, &laptop_id, &bob_id, 4, "Great but pricey", "Excellent build quality.").unwrap();
    let summary = ReviewService::get_rating_summary(&store, &laptop_id);
    println!("  MacBook Pro ratings: avg={}, count={}", summary.average, summary.count);

    ReviewService::update_review(&mut store, &review2_id, &bob_id, Some(5), None, Some("Changed my mind, worth every penny!")).unwrap();
    let summary = ReviewService::get_rating_summary(&store, &laptop_id);
    println!("  Updated ratings: avg={}", summary.average);

    // ── Bob's Order ─────────────────────────────────────────────────
    println!("\n--- Bob's Order ---");
    let bob_addr = Address {
        id: Uuid::new_v4().to_string(),
        label: "work".into(),
        street: "456 Oak Ave".into(),
        city: "Chicago".into(),
        state: "IL".into(),
        zip_code: "60601".into(),
        country: "US".into(),
        is_default: true,
    };
    UserService::add_address(&mut store, &bob_id, bob_addr).unwrap();
    CartService::add_item(&mut store, &bob_id, &novel_id, 3).unwrap();
    CartService::add_item(&mut store, &bob_id, &headphones_id, 1).unwrap();
    let bob_totals = CartService::get_totals(&store, &bob_id);
    println!("  Bob's cart: ${}", bob_totals.subtotal);

    let bob_order_id = CheckoutService::complete_checkout(&mut store, &bob_id, None, "express", None).unwrap();
    let bob_order = OrderService::get_order(&store, &bob_order_id).unwrap();
    println!("  Bob's order: total=${}", bob_order.total);

    println!("\n{}", "=".repeat(60));
    println!("  Demo complete! All features exercised successfully.");
    println!("{}", "=".repeat(60));
}
