//! Inventory management: stock levels, reservations, low-stock alerts.

use chrono::{Duration, Utc};
use uuid::Uuid;

use crate::store::Store;
use crate::types::*;

pub struct InventoryService;

impl InventoryService {
    pub fn set_stock(
        store: &mut Store,
        product_id: &str,
        quantity: i64,
        low_stock_threshold: i64,
    ) -> Result<()> {
        if quantity < 0 {
            return Err(EcommerceError::Validation("Quantity must be non-negative".into()));
        }
        if !store.products.contains_key(product_id) {
            return Err(EcommerceError::NotFound(format!("Product not found: {product_id}")));
        }
        let item = store.inventory.entry(product_id.to_string()).or_insert_with(|| InventoryItem {
            product_id: product_id.to_string(),
            quantity: 0,
            reserved: 0,
            low_stock_threshold: 10,
            updated_at: Utc::now(),
        });
        item.quantity = quantity;
        item.low_stock_threshold = low_stock_threshold;
        item.updated_at = Utc::now();
        Ok(())
    }

    pub fn get_stock<'a>(store: &'a Store, product_id: &str) -> Result<&'a InventoryItem> {
        store
            .inventory
            .get(product_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("No inventory record for product: {product_id}")))
    }

    pub fn adjust_stock(store: &mut Store, product_id: &str, delta: i64) -> Result<()> {
        let item = store
            .inventory
            .get_mut(product_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("No inventory record for product: {product_id}")))?;
        let new_qty = item.quantity + delta;
        if new_qty < 0 {
            return Err(EcommerceError::Validation(format!(
                "Insufficient stock: have {}, tried to remove {}",
                item.quantity,
                delta.unsigned_abs()
            )));
        }
        item.quantity = new_qty;
        item.updated_at = Utc::now();
        Ok(())
    }

    pub fn reserve_stock(
        store: &mut Store,
        product_id: &str,
        quantity: i64,
        user_id: &str,
        ttl_minutes: Option<i64>,
    ) -> Result<String> {
        if quantity <= 0 {
            return Err(EcommerceError::Validation("Reservation quantity must be positive".into()));
        }
        Self::expire_reservations(store, product_id);
        let item = store
            .inventory
            .get(product_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("No inventory record for product: {product_id}")))?;
        let avail = item.available();
        if avail < quantity {
            return Err(EcommerceError::Validation(format!(
                "Insufficient available stock: {avail} available, {quantity} requested"
            )));
        }
        let ttl = Duration::minutes(ttl_minutes.unwrap_or(15));
        let reservation = Reservation {
            id: Uuid::new_v4().to_string(),
            product_id: product_id.to_string(),
            quantity,
            user_id: user_id.to_string(),
            expires_at: Utc::now() + ttl,
            created_at: Utc::now(),
            is_active: true,
        };
        let rid = reservation.id.clone();
        store.inventory.get_mut(product_id).unwrap().reserved += quantity;
        store.inventory.get_mut(product_id).unwrap().updated_at = Utc::now();
        store.reservations.insert(rid.clone(), reservation);
        Ok(rid)
    }

    pub fn release_reservation(store: &mut Store, reservation_id: &str) -> Result<()> {
        let res = store
            .reservations
            .get_mut(reservation_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("Active reservation not found: {reservation_id}")))?;
        if !res.is_active {
            return Err(EcommerceError::NotFound(format!("Active reservation not found: {reservation_id}")));
        }
        res.is_active = false;
        let pid = res.product_id.clone();
        let qty = res.quantity;
        if let Some(item) = store.inventory.get_mut(&pid) {
            item.reserved = (item.reserved - qty).max(0);
            item.updated_at = Utc::now();
        }
        Ok(())
    }

    pub fn confirm_reservation(store: &mut Store, reservation_id: &str) -> Result<()> {
        let res = store
            .reservations
            .get_mut(reservation_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("Active reservation not found: {reservation_id}")))?;
        if !res.is_active {
            return Err(EcommerceError::NotFound(format!("Active reservation not found: {reservation_id}")));
        }
        res.is_active = false;
        let pid = res.product_id.clone();
        let qty = res.quantity;
        if let Some(item) = store.inventory.get_mut(&pid) {
            item.quantity -= qty;
            item.reserved = (item.reserved - qty).max(0);
            item.updated_at = Utc::now();
        }
        Ok(())
    }

    pub fn get_low_stock_alerts(store: &Store) -> Vec<&InventoryItem> {
        store.inventory.values().filter(|i| i.is_low_stock()).collect()
    }

    pub fn bulk_set_stock(store: &mut Store, updates: &[(String, i64)]) -> Result<()> {
        for (pid, qty) in updates {
            Self::set_stock(store, pid, *qty, 10)?;
        }
        Ok(())
    }

    fn expire_reservations(store: &mut Store, product_id: &str) {
        let now = Utc::now();
        let expired: Vec<(String, i64)> = store
            .reservations
            .values()
            .filter(|r| r.product_id == product_id && r.is_active && r.expires_at <= now)
            .map(|r| (r.id.clone(), r.quantity))
            .collect();
        for (rid, qty) in expired {
            if let Some(r) = store.reservations.get_mut(&rid) {
                r.is_active = false;
            }
            if let Some(item) = store.inventory.get_mut(product_id) {
                item.reserved = (item.reserved - qty).max(0);
            }
        }
    }
}
