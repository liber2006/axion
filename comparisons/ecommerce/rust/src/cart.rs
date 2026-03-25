//! Shopping cart and wishlist management.

use chrono::Utc;
use uuid::Uuid;

use crate::store::Store;
use crate::types::*;

pub struct CartService;

impl CartService {
    /// Get or create a cart for the user. Returns the cart ID.
    pub fn get_or_create_cart(store: &mut Store, user_id: &str) -> String {
        for cart in store.carts.values() {
            if cart.user_id == user_id {
                return cart.id.clone();
            }
        }
        let cart = Cart {
            id: Uuid::new_v4().to_string(),
            user_id: user_id.to_string(),
            items: Vec::new(),
            created_at: Utc::now(),
            updated_at: Utc::now(),
        };
        let id = cart.id.clone();
        store.carts.insert(id.clone(), cart);
        id
    }

    pub fn add_item(store: &mut Store, user_id: &str, product_id: &str, quantity: u32) -> Result<()> {
        if quantity == 0 {
            return Err(EcommerceError::Validation("Quantity must be positive".into()));
        }
        let product = store
            .products
            .get(product_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("Product not found: {product_id}")))?;
        if !product.is_active {
            return Err(EcommerceError::Validation("Product is not available".into()));
        }
        let cart_id = Self::get_or_create_cart(store, user_id);
        let cart = store.carts.get_mut(&cart_id).unwrap();
        if let Some(item) = cart.items.iter_mut().find(|i| i.product_id == product_id) {
            item.quantity += quantity;
        } else {
            cart.items.push(CartItem {
                product_id: product_id.to_string(),
                quantity,
                added_at: Utc::now(),
            });
        }
        cart.updated_at = Utc::now();
        Ok(())
    }

    pub fn remove_item(store: &mut Store, user_id: &str, product_id: &str) -> Result<()> {
        let cart_id = Self::get_or_create_cart(store, user_id);
        let cart = store.carts.get_mut(&cart_id).unwrap();
        let original_len = cart.items.len();
        cart.items.retain(|i| i.product_id != product_id);
        if cart.items.len() == original_len {
            return Err(EcommerceError::NotFound(format!("Product not in cart: {product_id}")));
        }
        cart.updated_at = Utc::now();
        Ok(())
    }

    pub fn update_quantity(store: &mut Store, user_id: &str, product_id: &str, quantity: u32) -> Result<()> {
        if quantity == 0 {
            return Self::remove_item(store, user_id, product_id);
        }
        let cart_id = Self::get_or_create_cart(store, user_id);
        let cart = store.carts.get_mut(&cart_id).unwrap();
        let item = cart
            .items
            .iter_mut()
            .find(|i| i.product_id == product_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("Product not in cart: {product_id}")))?;
        item.quantity = quantity;
        cart.updated_at = Utc::now();
        Ok(())
    }

    pub fn clear_cart(store: &mut Store, user_id: &str) {
        let cart_id = Self::get_or_create_cart(store, user_id);
        let cart = store.carts.get_mut(&cart_id).unwrap();
        cart.items.clear();
        cart.updated_at = Utc::now();
    }

    pub fn get_totals(store: &Store, user_id: &str) -> CartTotals {
        let cart = store.carts.values().find(|c| c.user_id == user_id);
        match cart {
            None => CartTotals { subtotal: 0.0, item_count: 0, unique_items: 0 },
            Some(cart) => {
                let mut subtotal = 0.0;
                let mut item_count: u32 = 0;
                for item in &cart.items {
                    if let Some(product) = store.products.get(&item.product_id) {
                        subtotal += product.price * item.quantity as f64;
                        item_count += item.quantity;
                    }
                }
                CartTotals {
                    subtotal: (subtotal * 100.0).round() / 100.0,
                    item_count,
                    unique_items: cart.items.len(),
                }
            }
        }
    }

    // ── Wishlist ────────────────────────────────────────────────────

    pub fn get_or_create_wishlist(store: &mut Store, user_id: &str) -> String {
        for wl in store.wishlists.values() {
            if wl.user_id == user_id {
                return wl.id.clone();
            }
        }
        let wl = Wishlist {
            id: Uuid::new_v4().to_string(),
            user_id: user_id.to_string(),
            items: Vec::new(),
        };
        let id = wl.id.clone();
        store.wishlists.insert(id.clone(), wl);
        id
    }

    pub fn add_to_wishlist(store: &mut Store, user_id: &str, product_id: &str) -> Result<()> {
        if !store.products.contains_key(product_id) {
            return Err(EcommerceError::NotFound(format!("Product not found: {product_id}")));
        }
        let wl_id = Self::get_or_create_wishlist(store, user_id);
        let wl = store.wishlists.get_mut(&wl_id).unwrap();
        if wl.items.iter().any(|i| i.product_id == product_id) {
            return Err(EcommerceError::Conflict("Product already in wishlist".into()));
        }
        wl.items.push(WishlistItem {
            product_id: product_id.to_string(),
            added_at: Utc::now(),
        });
        Ok(())
    }

    pub fn remove_from_wishlist(store: &mut Store, user_id: &str, product_id: &str) -> Result<()> {
        let wl_id = Self::get_or_create_wishlist(store, user_id);
        let wl = store.wishlists.get_mut(&wl_id).unwrap();
        let original_len = wl.items.len();
        wl.items.retain(|i| i.product_id != product_id);
        if wl.items.len() == original_len {
            return Err(EcommerceError::NotFound(format!("Product not in wishlist: {product_id}")));
        }
        Ok(())
    }

    pub fn move_wishlist_to_cart(store: &mut Store, user_id: &str, product_id: &str) -> Result<()> {
        Self::remove_from_wishlist(store, user_id, product_id)?;
        Self::add_item(store, user_id, product_id, 1)
    }

    pub fn wishlist_item_count(store: &Store, user_id: &str) -> usize {
        store
            .wishlists
            .values()
            .find(|wl| wl.user_id == user_id)
            .map_or(0, |wl| wl.items.len())
    }
}
