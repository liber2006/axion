//! Core type definitions for the e-commerce system.

use chrono::{DateTime, Utc};
use std::collections::HashMap;
use std::fmt;

// ── Users ──────────────────────────────────────────────────────────

#[derive(Debug, Clone)]
pub struct Address {
    pub id: String,
    pub label: String,
    pub street: String,
    pub city: String,
    pub state: String,
    pub zip_code: String,
    pub country: String,
    pub is_default: bool,
}

#[derive(Debug, Clone)]
pub struct User {
    pub id: String,
    pub email: String,
    pub username: String,
    pub password_hash: String,
    pub salt: String,
    pub first_name: String,
    pub last_name: String,
    pub addresses: Vec<Address>,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

// ── Products ───────────────────────────────────────────────────────

#[derive(Debug, Clone)]
pub struct Category {
    pub id: String,
    pub name: String,
    pub description: String,
    pub parent_id: Option<String>,
}

#[derive(Debug, Clone)]
pub struct Product {
    pub id: String,
    pub name: String,
    pub description: String,
    pub price: f64,
    pub category_id: String,
    pub sku: String,
    pub image_url: String,
    pub tags: Vec<String>,
    pub average_rating: f64,
    pub review_count: usize,
    pub is_active: bool,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

#[derive(Debug, Clone)]
pub struct PriceHistoryEntry {
    pub price: f64,
    pub timestamp: DateTime<Utc>,
}

#[derive(Debug, Clone, Copy)]
pub enum SortField {
    Name,
    Price,
    CreatedAt,
    Rating,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum SortOrder {
    Asc,
    Desc,
}

// ── Cart ───────────────────────────────────────────────────────────

#[derive(Debug, Clone)]
pub struct CartItem {
    pub product_id: String,
    pub quantity: u32,
    pub added_at: DateTime<Utc>,
}

#[derive(Debug, Clone)]
pub struct Cart {
    pub id: String,
    pub user_id: String,
    pub items: Vec<CartItem>,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

#[derive(Debug, Clone)]
pub struct CartTotals {
    pub subtotal: f64,
    pub item_count: u32,
    pub unique_items: usize,
}

#[derive(Debug, Clone)]
pub struct WishlistItem {
    pub product_id: String,
    pub added_at: DateTime<Utc>,
}

#[derive(Debug, Clone)]
pub struct Wishlist {
    pub id: String,
    pub user_id: String,
    pub items: Vec<WishlistItem>,
}

// ── Inventory ──────────────────────────────────────────────────────

#[derive(Debug, Clone)]
pub struct InventoryItem {
    pub product_id: String,
    pub quantity: i64,
    pub reserved: i64,
    pub low_stock_threshold: i64,
    pub updated_at: DateTime<Utc>,
}

impl InventoryItem {
    pub fn available(&self) -> i64 {
        (self.quantity - self.reserved).max(0)
    }

    pub fn is_low_stock(&self) -> bool {
        self.available() <= self.low_stock_threshold
    }
}

#[derive(Debug, Clone)]
pub struct Reservation {
    pub id: String,
    pub product_id: String,
    pub quantity: i64,
    pub user_id: String,
    pub expires_at: DateTime<Utc>,
    pub created_at: DateTime<Utc>,
    pub is_active: bool,
}

// ── Discounts ──────────────────────────────────────────────────────

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum DiscountType {
    Percentage,
    FixedAmount,
    BuyOneGetOne,
}

impl fmt::Display for DiscountType {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Percentage => write!(f, "percentage"),
            Self::FixedAmount => write!(f, "fixed_amount"),
            Self::BuyOneGetOne => write!(f, "buy_one_get_one"),
        }
    }
}

#[derive(Debug, Clone)]
pub struct Discount {
    pub id: String,
    pub code: String,
    pub discount_type: DiscountType,
    pub value: f64,
    pub min_purchase: f64,
    pub max_uses: Option<u32>,
    pub times_used: u32,
    pub applicable_product_ids: Vec<String>,
    pub applicable_category_ids: Vec<String>,
    pub starts_at: DateTime<Utc>,
    pub expires_at: Option<DateTime<Utc>>,
    pub is_active: bool,
    pub created_at: DateTime<Utc>,
}

impl Discount {
    pub fn is_valid(&self) -> bool {
        if !self.is_active {
            return false;
        }
        let now = Utc::now();
        if let Some(exp) = self.expires_at {
            if now > exp {
                return false;
            }
        }
        if now < self.starts_at {
            return false;
        }
        if let Some(max) = self.max_uses {
            if self.times_used >= max {
                return false;
            }
        }
        true
    }
}

#[derive(Debug, Clone)]
pub struct DiscountResult {
    pub discount_id: String,
    pub code: String,
    pub discount_type: DiscountType,
    pub total_discount: f64,
    pub per_item_discounts: HashMap<String, f64>,
}

// ── Orders ─────────────────────────────────────────────────────────

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum OrderStatus {
    Pending,
    Confirmed,
    Processing,
    Shipped,
    Delivered,
    Cancelled,
    Refunded,
}

impl fmt::Display for OrderStatus {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Pending => write!(f, "pending"),
            Self::Confirmed => write!(f, "confirmed"),
            Self::Processing => write!(f, "processing"),
            Self::Shipped => write!(f, "shipped"),
            Self::Delivered => write!(f, "delivered"),
            Self::Cancelled => write!(f, "cancelled"),
            Self::Refunded => write!(f, "refunded"),
        }
    }
}

#[derive(Debug, Clone)]
pub struct OrderItem {
    pub product_id: String,
    pub product_name: String,
    pub quantity: u32,
    pub unit_price: f64,
    pub total: f64,
}

#[derive(Debug, Clone)]
pub struct StatusHistoryEntry {
    pub status: OrderStatus,
    pub timestamp: DateTime<Utc>,
    pub note: String,
}

#[derive(Debug, Clone)]
pub struct Order {
    pub id: String,
    pub user_id: String,
    pub items: Vec<OrderItem>,
    pub subtotal: f64,
    pub discount_amount: f64,
    pub tax_amount: f64,
    pub shipping_amount: f64,
    pub total: f64,
    pub status: OrderStatus,
    pub shipping_address: String,
    pub discount_code: Option<String>,
    pub status_history: Vec<StatusHistoryEntry>,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

// ── Reviews ────────────────────────────────────────────────────────

#[derive(Debug, Clone)]
pub struct Review {
    pub id: String,
    pub product_id: String,
    pub user_id: String,
    pub rating: u8,
    pub title: String,
    pub body: String,
    pub is_verified_purchase: bool,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

#[derive(Debug, Clone)]
pub struct RatingSummary {
    pub average: f64,
    pub count: usize,
    pub distribution: HashMap<u8, usize>,
}

// ── Checkout ───────────────────────────────────────────────────────

#[derive(Debug, Clone)]
pub struct ShippingOption {
    pub id: String,
    pub name: String,
    pub price: f64,
    pub estimated_days: u32,
}

#[derive(Debug, Clone)]
pub struct CheckoutSummary {
    pub subtotal: f64,
    pub discount_amount: f64,
    pub tax_amount: f64,
    pub shipping_amount: f64,
    pub total: f64,
    pub discount_detail: Option<DiscountResult>,
    pub shipping_option: Option<ShippingOption>,
    pub items: Vec<OrderItem>,
}

// ── Error type ─────────────────────────────────────────────────────

#[derive(Debug)]
pub enum EcommerceError {
    NotFound(String),
    Validation(String),
    Permission(String),
    Conflict(String),
}

impl fmt::Display for EcommerceError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::NotFound(msg) => write!(f, "Not found: {msg}"),
            Self::Validation(msg) => write!(f, "Validation error: {msg}"),
            Self::Permission(msg) => write!(f, "Permission denied: {msg}"),
            Self::Conflict(msg) => write!(f, "Conflict: {msg}"),
        }
    }
}

impl std::error::Error for EcommerceError {}

pub type Result<T> = std::result::Result<T, EcommerceError>;
