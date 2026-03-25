//! Discount system: percentage, fixed-amount, BOGO, minimum purchase, expiry.

use chrono::Utc;
use std::collections::HashMap;
use uuid::Uuid;

use crate::store::Store;
use crate::types::*;

pub struct DiscountService;

impl DiscountService {
    pub fn create_discount(
        store: &mut Store,
        code: &str,
        discount_type: DiscountType,
        value: f64,
        min_purchase: f64,
        max_uses: Option<u32>,
        applicable_product_ids: Vec<String>,
        applicable_category_ids: Vec<String>,
        expires_at: Option<chrono::DateTime<Utc>>,
    ) -> Result<String> {
        if value <= 0.0 {
            return Err(EcommerceError::Validation("Discount value must be positive".into()));
        }
        if discount_type == DiscountType::Percentage && value > 100.0 {
            return Err(EcommerceError::Validation("Percentage discount cannot exceed 100%".into()));
        }
        let upper = code.to_uppercase();
        for d in store.discounts.values() {
            if d.code == upper {
                return Err(EcommerceError::Conflict(format!("Discount code already exists: {upper}")));
            }
        }
        let discount = Discount {
            id: Uuid::new_v4().to_string(),
            code: upper,
            discount_type,
            value,
            min_purchase,
            max_uses,
            times_used: 0,
            applicable_product_ids,
            applicable_category_ids,
            starts_at: Utc::now(),
            expires_at,
            is_active: true,
            created_at: Utc::now(),
        };
        let id = discount.id.clone();
        store.discounts.insert(id.clone(), discount);
        Ok(id)
    }

    pub fn find_by_code<'a>(store: &'a Store, code: &str) -> Result<&'a Discount> {
        let upper = code.to_uppercase();
        store
            .discounts
            .values()
            .find(|d| d.code == upper)
            .ok_or_else(|| EcommerceError::NotFound(format!("Discount code not found: {code}")))
    }

    pub fn deactivate(store: &mut Store, discount_id: &str) -> Result<()> {
        let d = store
            .discounts
            .get_mut(discount_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("Discount not found: {discount_id}")))?;
        d.is_active = false;
        Ok(())
    }

    pub fn validate_discount(
        store: &Store,
        code: &str,
        subtotal: f64,
        product_ids: &[String],
    ) -> Result<String> {
        let discount = Self::find_by_code(store, code)?;
        if !discount.is_valid() {
            return Err(EcommerceError::Validation(format!("Discount code '{code}' is not currently valid")));
        }
        if subtotal < discount.min_purchase {
            return Err(EcommerceError::Validation(format!(
                "Minimum purchase of ${:.2} required",
                discount.min_purchase
            )));
        }
        if !discount.applicable_product_ids.is_empty()
            && !product_ids.iter().any(|pid| discount.applicable_product_ids.contains(pid))
        {
            return Err(EcommerceError::Validation("Discount not applicable to any products in cart".into()));
        }
        if !discount.applicable_category_ids.is_empty() {
            let applicable = product_ids.iter().any(|pid| {
                store
                    .products
                    .get(pid)
                    .map_or(false, |p| discount.applicable_category_ids.contains(&p.category_id))
            });
            if !applicable {
                return Err(EcommerceError::Validation(
                    "Discount not applicable to any product categories in cart".into(),
                ));
            }
        }
        Ok(discount.id.clone())
    }

    /// Apply a discount to cart items: (product_id, quantity, unit_price).
    pub fn apply_discount(
        store: &mut Store,
        code: &str,
        cart_items: &[(String, u32, f64)],
    ) -> Result<DiscountResult> {
        let subtotal: f64 = cart_items.iter().map(|(_, qty, price)| *qty as f64 * price).sum();
        let product_ids: Vec<String> = cart_items.iter().map(|(pid, _, _)| pid.clone()).collect();
        let discount_id = Self::validate_discount(store, code, subtotal, &product_ids)?;

        // We need the discount data but will also mutate times_used
        let discount = store.discounts.get(&discount_id).unwrap().clone();
        let mut per_item: HashMap<String, f64> = HashMap::new();
        let mut total_discount = 0.0;

        match discount.discount_type {
            DiscountType::Percentage => {
                for (pid, qty, price) in cart_items {
                    if Self::is_applicable_static(&discount, pid, store) {
                        let d = (price * *qty as f64 * (discount.value / 100.0) * 100.0).round() / 100.0;
                        per_item.insert(pid.clone(), d);
                        total_discount += d;
                    }
                }
            }
            DiscountType::FixedAmount => {
                let applicable_subtotal: f64 = cart_items
                    .iter()
                    .filter(|(pid, _, _)| Self::is_applicable_static(&discount, pid, store))
                    .map(|(_, qty, price)| *qty as f64 * price)
                    .sum();
                if applicable_subtotal > 0.0 {
                    let fixed = discount.value.min(applicable_subtotal);
                    for (pid, qty, price) in cart_items {
                        if Self::is_applicable_static(&discount, pid, store) {
                            let proportion = (*qty as f64 * price) / applicable_subtotal;
                            let d = (fixed * proportion * 100.0).round() / 100.0;
                            per_item.insert(pid.clone(), d);
                            total_discount += d;
                        }
                    }
                }
            }
            DiscountType::BuyOneGetOne => {
                for (pid, qty, price) in cart_items {
                    if Self::is_applicable_static(&discount, pid, store) && *qty >= 2 {
                        let free_items = *qty / 2;
                        let d = (price * free_items as f64 * 100.0).round() / 100.0;
                        per_item.insert(pid.clone(), d);
                        total_discount += d;
                    }
                }
            }
        }

        total_discount = (total_discount * 100.0).round() / 100.0;
        store.discounts.get_mut(&discount_id).unwrap().times_used += 1;

        Ok(DiscountResult {
            discount_id,
            code: discount.code.clone(),
            discount_type: discount.discount_type,
            total_discount,
            per_item_discounts: per_item,
        })
    }

    fn is_applicable_static(discount: &Discount, product_id: &str, store: &Store) -> bool {
        if discount.applicable_product_ids.is_empty() && discount.applicable_category_ids.is_empty() {
            return true;
        }
        if discount.applicable_product_ids.contains(&product_id.to_string()) {
            return true;
        }
        if let Some(product) = store.products.get(product_id) {
            if discount.applicable_category_ids.contains(&product.category_id) {
                return true;
            }
        }
        false
    }
}
