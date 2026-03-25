//! In-memory data store for the e-commerce application.

use std::collections::HashMap;

use crate::types::*;

#[derive(Debug, Default)]
pub struct Store {
    pub products: HashMap<String, Product>,
    pub categories: HashMap<String, Category>,
    pub carts: HashMap<String, Cart>,
    pub inventory: HashMap<String, InventoryItem>,
    pub discounts: HashMap<String, Discount>,
    pub orders: HashMap<String, Order>,
    pub users: HashMap<String, User>,
    pub reviews: HashMap<String, Review>,
    pub wishlists: HashMap<String, Wishlist>,
    pub price_history: HashMap<String, Vec<PriceHistoryEntry>>,
    pub reservations: HashMap<String, Reservation>,
    pub sessions: HashMap<String, String>,
}
