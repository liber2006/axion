@module products

@create
fn create_product(data: dict) -> dict
  pre: has_key(data, "name") && has_key(data, "price")
  post: has_key(result, "id")
  desc: "Create a new product with name, price, category, description"

@get
fn get_product(id: str) -> dict
  pre: len(id) > 0
  desc: "Retrieve a product by its id"

@list_all
fn list_products(filters: dict) -> list
  desc: "List products with optional category/price range filters"

@update
fn update_product(id: str, changes: dict) -> dict
  pre: len(id) > 0
  desc: "Update product fields, track price changes"

@delete
fn delete_product(id: str) -> void
  pre: len(id) > 0
  desc: "Soft-delete a product by marking it inactive"

@search
fn search_products(query: str) -> list
  pre: len(query) > 0
  desc: "Full-text search across product name and description"

@by_category
fn products_by_category(category: str) -> list
  desc: "Get all products in a given category"

@sort_price
fn sort_by_price(products: list, direction: str) -> list
  pre: direction == "asc" || direction == "desc"
  desc: "Sort product list by price ascending or descending"

@sort_name
fn sort_by_name(products: list) -> list
  desc: "Sort product list alphabetically by name"

@sort_rating
fn sort_by_rating(products: list) -> list
  desc: "Sort product list by average rating descending"

@track_price
fn record_price_change(product_id: str, old_price: f64, new_price: f64) -> void
  desc: "Record a price change in price history"

@price_history
fn get_price_history(product_id: str) -> list
  desc: "Get chronological price history for a product"

@bulk_import
fn import_products(products: list) -> list
  pre: len(products) > 0
  post: len(result) == len(products)
  desc: "Bulk import a list of product dicts, return created products"

@batch_price
fn batch_update_prices(updates: dict) -> list
  desc: "Batch update prices: {product_id: new_price, ...}"

@validate
fn validate_product(data: dict) -> dict
  desc: "Validate product data, return {valid: bool, errors: list}"

@categories
fn list_categories() -> list
  desc: "Get list of all unique product categories"
