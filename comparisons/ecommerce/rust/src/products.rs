//! Product catalog: CRUD, categories, search, sort, price history, bulk operations.

use chrono::Utc;
use uuid::Uuid;

use crate::store::Store;
use crate::types::*;

pub struct ProductService;

impl ProductService {
    // ── Categories ──────────────────────────────────────────────────

    pub fn create_category(
        store: &mut Store,
        name: &str,
        description: &str,
        parent_id: Option<&str>,
    ) -> Result<String> {
        if let Some(pid) = parent_id {
            if !store.categories.contains_key(pid) {
                return Err(EcommerceError::NotFound(format!("Parent category not found: {pid}")));
            }
        }
        let cat = Category {
            id: Uuid::new_v4().to_string(),
            name: name.to_string(),
            description: description.to_string(),
            parent_id: parent_id.map(|s| s.to_string()),
        };
        let id = cat.id.clone();
        store.categories.insert(id.clone(), cat);
        Ok(id)
    }

    pub fn get_category<'a>(store: &'a Store, category_id: &str) -> Result<&'a Category> {
        store
            .categories
            .get(category_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("Category not found: {category_id}")))
    }

    pub fn list_categories<'a>(store: &'a Store, parent_id: Option<&str>) -> Vec<&'a Category> {
        store
            .categories
            .values()
            .filter(|c| match parent_id {
                Some(pid) => c.parent_id.as_deref() == Some(pid),
                None => true,
            })
            .collect()
    }

    pub fn delete_category(store: &mut Store, category_id: &str) -> Result<()> {
        if !store.categories.contains_key(category_id) {
            return Err(EcommerceError::NotFound(format!("Category not found: {category_id}")));
        }
        for p in store.products.values() {
            if p.category_id == category_id {
                return Err(EcommerceError::Validation(
                    "Cannot delete category with associated products".into(),
                ));
            }
        }
        store.categories.remove(category_id);
        Ok(())
    }

    // ── Products ────────────────────────────────────────────────────

    pub fn create_product(
        store: &mut Store,
        name: &str,
        description: &str,
        price: f64,
        category_id: &str,
        sku: &str,
        tags: Vec<String>,
    ) -> Result<String> {
        if price < 0.0 {
            return Err(EcommerceError::Validation("Price must be non-negative".into()));
        }
        if !store.categories.contains_key(category_id) {
            return Err(EcommerceError::NotFound(format!("Category not found: {category_id}")));
        }
        for p in store.products.values() {
            if p.sku == sku {
                return Err(EcommerceError::Conflict(format!("SKU already exists: {sku}")));
            }
        }
        let product = Product {
            id: Uuid::new_v4().to_string(),
            name: name.to_string(),
            description: description.to_string(),
            price,
            category_id: category_id.to_string(),
            sku: sku.to_string(),
            image_url: String::new(),
            tags,
            average_rating: 0.0,
            review_count: 0,
            is_active: true,
            created_at: Utc::now(),
            updated_at: Utc::now(),
        };
        let id = product.id.clone();
        store
            .price_history
            .insert(id.clone(), vec![PriceHistoryEntry { price, timestamp: Utc::now() }]);
        store.products.insert(id.clone(), product);
        Ok(id)
    }

    pub fn get_product<'a>(store: &'a Store, product_id: &str) -> Result<&'a Product> {
        store
            .products
            .get(product_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("Product not found: {product_id}")))
    }

    pub fn update_product(
        store: &mut Store,
        product_id: &str,
        name: Option<&str>,
        description: Option<&str>,
        price: Option<f64>,
        category_id: Option<&str>,
        tags: Option<Vec<String>>,
        is_active: Option<bool>,
    ) -> Result<()> {
        if let Some(p) = price {
            if p < 0.0 {
                return Err(EcommerceError::Validation("Price must be non-negative".into()));
            }
        }
        if let Some(cid) = category_id {
            if !store.categories.contains_key(cid) {
                return Err(EcommerceError::NotFound(format!("Category not found: {cid}")));
            }
        }
        let product = store
            .products
            .get_mut(product_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("Product not found: {product_id}")))?;
        if let Some(n) = name {
            product.name = n.to_string();
        }
        if let Some(d) = description {
            product.description = d.to_string();
        }
        if let Some(p) = price {
            if (p - product.price).abs() > f64::EPSILON {
                store
                    .price_history
                    .entry(product_id.to_string())
                    .or_default()
                    .push(PriceHistoryEntry { price: p, timestamp: Utc::now() });
            }
            product.price = p;
        }
        if let Some(cid) = category_id {
            product.category_id = cid.to_string();
        }
        if let Some(t) = tags {
            product.tags = t;
        }
        if let Some(a) = is_active {
            product.is_active = a;
        }
        product.updated_at = Utc::now();
        Ok(())
    }

    pub fn delete_product(store: &mut Store, product_id: &str) -> Result<()> {
        if store.products.remove(product_id).is_none() {
            return Err(EcommerceError::NotFound(format!("Product not found: {product_id}")));
        }
        Ok(())
    }

    pub fn list_products<'a>(
        store: &'a Store,
        category_id: Option<&str>,
        active_only: bool,
        sort_by: SortField,
        sort_order: SortOrder,
        offset: usize,
        limit: usize,
    ) -> Vec<&'a Product> {
        let mut products: Vec<&Product> = store
            .products
            .values()
            .filter(|p| !active_only || p.is_active)
            .filter(|p| category_id.map_or(true, |cid| p.category_id == cid))
            .collect();
        products.sort_by(|a, b| {
            let cmp = match sort_by {
                SortField::Name => a.name.cmp(&b.name),
                SortField::Price => a.price.partial_cmp(&b.price).unwrap_or(std::cmp::Ordering::Equal),
                SortField::CreatedAt => a.created_at.cmp(&b.created_at),
                SortField::Rating => a.average_rating.partial_cmp(&b.average_rating).unwrap_or(std::cmp::Ordering::Equal),
            };
            if sort_order == SortOrder::Desc { cmp.reverse() } else { cmp }
        });
        products.into_iter().skip(offset).take(limit).collect()
    }

    pub fn search_products<'a>(
        store: &'a Store,
        query: &str,
        category_id: Option<&str>,
        min_price: Option<f64>,
        max_price: Option<f64>,
        required_tags: Option<&[String]>,
        sort_by: SortField,
        sort_order: SortOrder,
    ) -> Vec<&'a Product> {
        let q = query.to_lowercase();
        let mut results: Vec<&Product> = store
            .products
            .values()
            .filter(|p| {
                if !p.is_active { return false; }
                let matches_text = p.name.to_lowercase().contains(&q)
                    || p.description.to_lowercase().contains(&q)
                    || p.tags.iter().any(|t| t.to_lowercase().contains(&q));
                if !matches_text { return false; }
                if let Some(cid) = category_id {
                    if p.category_id != cid { return false; }
                }
                if let Some(min) = min_price {
                    if p.price < min { return false; }
                }
                if let Some(max) = max_price {
                    if p.price > max { return false; }
                }
                if let Some(tags) = required_tags {
                    if !tags.iter().all(|t| p.tags.contains(t)) { return false; }
                }
                true
            })
            .collect();
        results.sort_by(|a, b| {
            let cmp = match sort_by {
                SortField::Name => a.name.cmp(&b.name),
                SortField::Price => a.price.partial_cmp(&b.price).unwrap_or(std::cmp::Ordering::Equal),
                SortField::CreatedAt => a.created_at.cmp(&b.created_at),
                SortField::Rating => a.average_rating.partial_cmp(&b.average_rating).unwrap_or(std::cmp::Ordering::Equal),
            };
            if sort_order == SortOrder::Desc { cmp.reverse() } else { cmp }
        });
        results
    }

    pub fn get_price_history<'a>(store: &'a Store, product_id: &str) -> Result<&'a Vec<PriceHistoryEntry>> {
        if !store.products.contains_key(product_id) {
            return Err(EcommerceError::NotFound(format!("Product not found: {product_id}")));
        }
        Ok(store.price_history.get(product_id).unwrap_or_else(|| {
            // This shouldn't happen but return empty ref as fallback
            static EMPTY: Vec<PriceHistoryEntry> = Vec::new();
            &EMPTY
        }))
    }

    // ── Bulk Operations ─────────────────────────────────────────────

    pub fn bulk_update_prices(store: &mut Store, updates: &[(String, f64)]) -> Result<()> {
        // Validate
        for (pid, price) in updates {
            if !store.products.contains_key(pid) {
                return Err(EcommerceError::NotFound(format!("Product not found: {pid}")));
            }
            if *price < 0.0 {
                return Err(EcommerceError::Validation(format!(
                    "Price must be non-negative for product {pid}"
                )));
            }
        }
        // Apply
        for (pid, price) in updates {
            let product = store.products.get_mut(pid).unwrap();
            if (*price - product.price).abs() > f64::EPSILON {
                store
                    .price_history
                    .entry(pid.clone())
                    .or_default()
                    .push(PriceHistoryEntry { price: *price, timestamp: Utc::now() });
            }
            product.price = *price;
            product.updated_at = Utc::now();
        }
        Ok(())
    }

    pub fn bulk_activate(store: &mut Store, product_ids: &[String], active: bool) -> usize {
        let mut count = 0;
        for pid in product_ids {
            if let Some(p) = store.products.get_mut(pid) {
                p.is_active = active;
                p.updated_at = Utc::now();
                count += 1;
            }
        }
        count
    }

    pub fn bulk_delete(store: &mut Store, product_ids: &[String]) -> usize {
        let mut count = 0;
        for pid in product_ids {
            if store.products.remove(pid).is_some() {
                count += 1;
            }
        }
        count
    }
}
