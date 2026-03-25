@module cart

@create
fn create_cart(user_id: str) -> dict
  post: has_key(result, "id")
  desc: "Create a new empty shopping cart for a user"

@get
fn get_cart(user_id: str) -> dict
  desc: "Retrieve the active cart for a user"

@add
fn add_item(user_id: str, product_id: str, quantity: int) -> dict
  pre: quantity > 0
  desc: "Add a product to cart or increase quantity if exists"

@remove
fn remove_item(user_id: str, product_id: str) -> dict
  desc: "Remove a product entirely from cart"

@update_qty
fn update_quantity(user_id: str, product_id: str, quantity: int) -> dict
  pre: quantity >= 0
  desc: "Set exact quantity for a product in cart, remove if 0"

@clear
fn clear_cart(user_id: str) -> dict
  post: len(result.items) == 0
  desc: "Remove all items from a user's cart"

@total
fn calculate_total(user_id: str) -> dict
  desc: "Calculate subtotal, item count, and per-item totals"

@item_count
fn count_items(user_id: str) -> int
  post: result >= 0
  desc: "Count total number of items in cart"

@merge
fn merge_carts(user_id: str, guest_cart_id: str) -> dict
  desc: "Merge a guest cart into a user's cart after login"

@abandoned
fn detect_abandoned(hours_threshold: f64) -> list
  pre: hours_threshold > 0
  desc: "Find carts not updated within threshold hours"

@restore
fn restore_cart(cart_id: str) -> dict
  desc: "Restore an abandoned cart, mark as active"

@validate_items
fn validate_cart_items(user_id: str) -> dict
  desc: "Check all cart items still exist and are in stock"

@apply_coupon
fn apply_coupon(user_id: str, code: str) -> dict
  desc: "Apply a coupon code to the cart"

@remove_coupon
fn remove_coupon(user_id: str) -> dict
  desc: "Remove applied coupon from cart"
