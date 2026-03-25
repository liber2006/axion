//! Product reviews: CRUD, rating aggregation.

use chrono::Utc;
use uuid::Uuid;

use crate::store::Store;
use crate::types::*;

pub struct ReviewService;

impl ReviewService {
    pub fn create_review(
        store: &mut Store,
        product_id: &str,
        user_id: &str,
        rating: u8,
        title: &str,
        body: &str,
    ) -> Result<String> {
        if !(1..=5).contains(&rating) {
            return Err(EcommerceError::Validation("Rating must be between 1 and 5".into()));
        }
        if !store.products.contains_key(product_id) {
            return Err(EcommerceError::NotFound(format!("Product not found: {product_id}")));
        }
        if !store.users.contains_key(user_id) {
            return Err(EcommerceError::NotFound(format!("User not found: {user_id}")));
        }
        for r in store.reviews.values() {
            if r.product_id == product_id && r.user_id == user_id {
                return Err(EcommerceError::Conflict("User has already reviewed this product".into()));
            }
        }
        let is_verified = store.orders.values().any(|o| {
            o.user_id == user_id && o.items.iter().any(|i| i.product_id == product_id)
        });
        let review = Review {
            id: Uuid::new_v4().to_string(),
            product_id: product_id.to_string(),
            user_id: user_id.to_string(),
            rating,
            title: title.to_string(),
            body: body.to_string(),
            is_verified_purchase: is_verified,
            created_at: Utc::now(),
            updated_at: Utc::now(),
        };
        let id = review.id.clone();
        store.reviews.insert(id.clone(), review);
        Self::update_product_rating(store, product_id);
        Ok(id)
    }

    pub fn update_review(
        store: &mut Store,
        review_id: &str,
        user_id: &str,
        rating: Option<u8>,
        title: Option<&str>,
        body: Option<&str>,
    ) -> Result<()> {
        let review = store
            .reviews
            .get(review_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("Review not found: {review_id}")))?;
        if review.user_id != user_id {
            return Err(EcommerceError::Permission("Only the author can update this review".into()));
        }
        let pid = review.product_id.clone();
        let review = store.reviews.get_mut(review_id).unwrap();
        if let Some(r) = rating {
            if !(1..=5).contains(&r) {
                return Err(EcommerceError::Validation("Rating must be between 1 and 5".into()));
            }
            review.rating = r;
        }
        if let Some(t) = title {
            review.title = t.to_string();
        }
        if let Some(b) = body {
            review.body = b.to_string();
        }
        review.updated_at = Utc::now();
        Self::update_product_rating(store, &pid);
        Ok(())
    }

    pub fn delete_review(store: &mut Store, review_id: &str, user_id: &str) -> Result<()> {
        let review = store
            .reviews
            .get(review_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("Review not found: {review_id}")))?;
        if review.user_id != user_id {
            return Err(EcommerceError::Permission("Only the author can delete this review".into()));
        }
        let pid = review.product_id.clone();
        store.reviews.remove(review_id);
        Self::update_product_rating(store, &pid);
        Ok(())
    }

    pub fn get_product_reviews<'a>(store: &'a Store, product_id: &str) -> Vec<&'a Review> {
        let mut reviews: Vec<&Review> = store
            .reviews
            .values()
            .filter(|r| r.product_id == product_id)
            .collect();
        reviews.sort_by(|a, b| b.created_at.cmp(&a.created_at));
        reviews
    }

    pub fn get_user_reviews<'a>(store: &'a Store, user_id: &str) -> Vec<&'a Review> {
        store.reviews.values().filter(|r| r.user_id == user_id).collect()
    }

    pub fn get_rating_summary(store: &Store, product_id: &str) -> RatingSummary {
        let reviews: Vec<&Review> = store
            .reviews
            .values()
            .filter(|r| r.product_id == product_id)
            .collect();
        let mut distribution = std::collections::HashMap::new();
        for i in 1..=5u8 {
            distribution.insert(i, 0usize);
        }
        if reviews.is_empty() {
            return RatingSummary { average: 0.0, count: 0, distribution };
        }
        for r in &reviews {
            *distribution.entry(r.rating).or_insert(0) += 1;
        }
        let sum: f64 = reviews.iter().map(|r| r.rating as f64).sum();
        let avg = (sum / reviews.len() as f64 * 100.0).round() / 100.0;
        RatingSummary { average: avg, count: reviews.len(), distribution }
    }

    fn update_product_rating(store: &mut Store, product_id: &str) {
        let reviews: Vec<u8> = store
            .reviews
            .values()
            .filter(|r| r.product_id == product_id)
            .map(|r| r.rating)
            .collect();
        if let Some(product) = store.products.get_mut(product_id) {
            if reviews.is_empty() {
                product.average_rating = 0.0;
                product.review_count = 0;
            } else {
                let sum: f64 = reviews.iter().map(|&r| r as f64).sum();
                product.average_rating = (sum / reviews.len() as f64 * 100.0).round() / 100.0;
                product.review_count = reviews.len();
            }
        }
    }
}
