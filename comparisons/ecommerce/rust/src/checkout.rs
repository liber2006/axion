//! Checkout: validate cart, apply discounts, calculate tax and shipping, create order.

use crate::cart::CartService;
use crate::discounts::DiscountService;
use crate::inventory::InventoryService;
use crate::orders::OrderService;
use crate::store::Store;
use crate::types::*;

const DEFAULT_TAX_RATE: f64 = 0.08;

fn shipping_options() -> Vec<ShippingOption> {
    vec![
        ShippingOption { id: "standard".into(), name: "Standard Shipping".into(), price: 5.99, estimated_days: 7 },
        ShippingOption { id: "express".into(), name: "Express Shipping".into(), price: 14.99, estimated_days: 3 },
        ShippingOption { id: "overnight".into(), name: "Overnight Shipping".into(), price: 29.99, estimated_days: 1 },
        ShippingOption { id: "free".into(), name: "Free Shipping (orders over $50)".into(), price: 0.0, estimated_days: 10 },
    ]
}

fn find_shipping(option_id: &str, subtotal: f64) -> Result<ShippingOption> {
    let opt = shipping_options()
        .into_iter()
        .find(|o| o.id == option_id)
        .ok_or_else(|| EcommerceError::NotFound(format!("Shipping option not found: {option_id}")))?;
    if opt.id == "free" && subtotal < 50.0 {
        return Err(EcommerceError::Validation("Free shipping requires a minimum order of $50".into()));
    }
    Ok(opt)
}

pub struct CheckoutService;

impl CheckoutService {
    pub fn get_shipping_options(subtotal: f64) -> Vec<ShippingOption> {
        shipping_options()
            .into_iter()
            .filter(|o| o.id != "free" || subtotal >= 50.0)
            .collect()
    }

    fn build_item_list(store: &Store, user_id: &str) -> Result<Vec<OrderItem>> {
        let cart = store
            .carts
            .values()
            .find(|c| c.user_id == user_id)
            .ok_or_else(|| EcommerceError::Validation("Cart is empty".into()))?;
        if cart.items.is_empty() {
            return Err(EcommerceError::Validation("Cart is empty".into()));
        }
        let mut items = Vec::new();
        for ci in &cart.items {
            let product = store
                .products
                .get(&ci.product_id)
                .ok_or_else(|| EcommerceError::NotFound(format!("Product not found: {}", ci.product_id)))?;
            if !product.is_active {
                return Err(EcommerceError::Validation(format!("Product is not available: {}", product.name)));
            }
            items.push(OrderItem {
                product_id: product.id.clone(),
                product_name: product.name.clone(),
                quantity: ci.quantity,
                unit_price: product.price,
                total: (product.price * ci.quantity as f64 * 100.0).round() / 100.0,
            });
        }
        Ok(items)
    }

    pub fn preview(
        store: &mut Store,
        user_id: &str,
        discount_code: Option<&str>,
        shipping_option_id: &str,
        tax_rate: Option<f64>,
    ) -> Result<CheckoutSummary> {
        let tax_rate = tax_rate.unwrap_or(DEFAULT_TAX_RATE);
        let items = Self::build_item_list(store, user_id)?;
        let subtotal: f64 = items.iter().map(|i| i.total).sum();

        let mut discount_detail = None;
        let mut discount_amount = 0.0;
        if let Some(code) = discount_code {
            let cart_tuples: Vec<(String, u32, f64)> = items
                .iter()
                .map(|i| (i.product_id.clone(), i.quantity, i.unit_price))
                .collect();
            let result = DiscountService::apply_discount(store, code, &cart_tuples)?;
            discount_amount = result.total_discount;
            discount_detail = Some(result);
        }

        let taxable = (subtotal - discount_amount).max(0.0);
        let tax_amount = (taxable * tax_rate * 100.0).round() / 100.0;
        let shipping = find_shipping(shipping_option_id, subtotal)?;
        let total = ((subtotal - discount_amount + tax_amount + shipping.price).max(0.0) * 100.0).round() / 100.0;

        Ok(CheckoutSummary {
            subtotal: (subtotal * 100.0).round() / 100.0,
            discount_amount: (discount_amount * 100.0).round() / 100.0,
            tax_amount,
            shipping_amount: shipping.price,
            total,
            discount_detail,
            shipping_option: Some(shipping),
            items,
        })
    }

    pub fn complete_checkout(
        store: &mut Store,
        user_id: &str,
        discount_code: Option<&str>,
        shipping_option_id: &str,
        tax_rate: Option<f64>,
    ) -> Result<String> {
        let tax_rate = tax_rate.unwrap_or(DEFAULT_TAX_RATE);

        // Validate user exists
        if !store.users.contains_key(user_id) {
            return Err(EcommerceError::NotFound(format!("User not found: {user_id}")));
        }

        // Get shipping address
        let shipping_address = store
            .users
            .get(user_id)
            .and_then(|u| {
                u.addresses.iter().find(|a| a.is_default).or(u.addresses.first())
            })
            .map(|a| format!("{}, {}", a.street, a.city))
            .unwrap_or_default();

        let items = Self::build_item_list(store, user_id)?;
        let subtotal: f64 = items.iter().map(|i| i.total).sum();

        // Reserve inventory
        let mut reservation_ids: Vec<String> = Vec::new();
        for item in &items {
            match InventoryService::reserve_stock(store, &item.product_id, item.quantity as i64, user_id, None) {
                Ok(rid) => reservation_ids.push(rid),
                Err(e) => {
                    // Rollback
                    for rid in &reservation_ids {
                        let _ = InventoryService::release_reservation(store, rid);
                    }
                    return Err(e);
                }
            }
        }

        // Apply discount
        let mut discount_amount = 0.0;
        if let Some(code) = discount_code {
            let cart_tuples: Vec<(String, u32, f64)> = items
                .iter()
                .map(|i| (i.product_id.clone(), i.quantity, i.unit_price))
                .collect();
            let result = DiscountService::apply_discount(store, code, &cart_tuples)?;
            discount_amount = result.total_discount;
        }

        let taxable = (subtotal - discount_amount).max(0.0);
        let tax_amount = (taxable * tax_rate * 100.0).round() / 100.0;
        let shipping = find_shipping(shipping_option_id, subtotal)?;
        let total = ((subtotal - discount_amount + tax_amount + shipping.price).max(0.0) * 100.0).round() / 100.0;

        let order_id = OrderService::create_order(
            store,
            user_id,
            items,
            (subtotal * 100.0).round() / 100.0,
            (discount_amount * 100.0).round() / 100.0,
            tax_amount,
            shipping.price,
            total,
            &shipping_address,
            discount_code,
        );

        // Confirm reservations
        for rid in &reservation_ids {
            InventoryService::confirm_reservation(store, rid)?;
        }

        // Clear cart
        CartService::clear_cart(store, user_id);

        Ok(order_id)
    }
}
