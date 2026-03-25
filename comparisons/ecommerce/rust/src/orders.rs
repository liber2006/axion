//! Order management: creation, status tracking, history.

use chrono::Utc;
use uuid::Uuid;

use crate::store::Store;
use crate::types::*;

pub struct OrderService;

impl OrderService {
    fn allowed_transitions(status: OrderStatus) -> Vec<OrderStatus> {
        match status {
            OrderStatus::Pending => vec![OrderStatus::Confirmed, OrderStatus::Cancelled],
            OrderStatus::Confirmed => vec![OrderStatus::Processing, OrderStatus::Cancelled],
            OrderStatus::Processing => vec![OrderStatus::Shipped, OrderStatus::Cancelled],
            OrderStatus::Shipped => vec![OrderStatus::Delivered],
            OrderStatus::Delivered => vec![OrderStatus::Refunded],
            OrderStatus::Cancelled | OrderStatus::Refunded => vec![],
        }
    }

    pub fn create_order(
        store: &mut Store,
        user_id: &str,
        items: Vec<OrderItem>,
        subtotal: f64,
        discount_amount: f64,
        tax_amount: f64,
        shipping_amount: f64,
        total: f64,
        shipping_address: &str,
        discount_code: Option<&str>,
    ) -> String {
        let order = Order {
            id: Uuid::new_v4().to_string(),
            user_id: user_id.to_string(),
            items,
            subtotal,
            discount_amount,
            tax_amount,
            shipping_amount,
            total,
            status: OrderStatus::Pending,
            shipping_address: shipping_address.to_string(),
            discount_code: discount_code.map(|s| s.to_string()),
            status_history: vec![StatusHistoryEntry {
                status: OrderStatus::Pending,
                timestamp: Utc::now(),
                note: String::new(),
            }],
            created_at: Utc::now(),
            updated_at: Utc::now(),
        };
        let id = order.id.clone();
        store.orders.insert(id.clone(), order);
        id
    }

    pub fn get_order<'a>(store: &'a Store, order_id: &str) -> Result<&'a Order> {
        store
            .orders
            .get(order_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("Order not found: {order_id}")))
    }

    pub fn update_status(
        store: &mut Store,
        order_id: &str,
        new_status: OrderStatus,
        note: &str,
    ) -> Result<()> {
        let order = store
            .orders
            .get(order_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("Order not found: {order_id}")))?;
        let allowed = Self::allowed_transitions(order.status);
        if !allowed.contains(&new_status) {
            return Err(EcommerceError::Validation(format!(
                "Cannot transition from {} to {}",
                order.status, new_status
            )));
        }
        let order = store.orders.get_mut(order_id).unwrap();
        order.status = new_status;
        order.status_history.push(StatusHistoryEntry {
            status: new_status,
            timestamp: Utc::now(),
            note: note.to_string(),
        });
        order.updated_at = Utc::now();
        Ok(())
    }

    pub fn cancel_order(store: &mut Store, order_id: &str, reason: &str) -> Result<()> {
        Self::update_status(store, order_id, OrderStatus::Cancelled, reason)
    }

    pub fn get_user_orders<'a>(
        store: &'a Store,
        user_id: &str,
        status: Option<OrderStatus>,
        offset: usize,
        limit: usize,
    ) -> Vec<&'a Order> {
        let mut orders: Vec<&Order> = store
            .orders
            .values()
            .filter(|o| o.user_id == user_id)
            .filter(|o| status.map_or(true, |s| o.status == s))
            .collect();
        orders.sort_by(|a, b| b.created_at.cmp(&a.created_at));
        orders.into_iter().skip(offset).take(limit).collect()
    }

    pub fn get_order_status_history<'a>(store: &'a Store, order_id: &str) -> Result<Vec<&'a StatusHistoryEntry>> {
        let order = Self::get_order(store, order_id)?;
        Ok(order.status_history.iter().collect())
    }
}
