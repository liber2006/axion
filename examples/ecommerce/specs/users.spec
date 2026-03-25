@module users

@register
fn register_user(data: dict) -> dict
  pre: has_key(data, "email") && has_key(data, "password")
  post: has_key(result, "id")
  desc: "Register a new user account"

@login
fn authenticate(email: str, password: str) -> dict
  pre: len(email) > 0 && len(password) > 0
  desc: "Authenticate user, return user dict with token or error"

@profile
fn get_profile(user_id: str) -> dict
  desc: "Get user profile (excludes password)"

@update
fn update_profile(user_id: str, changes: dict) -> dict
  desc: "Update user profile fields"

@add_addr
fn add_address(user_id: str, address: dict) -> dict
  pre: has_key(address, "street") && has_key(address, "city")
  desc: "Add a shipping address to user account"

@rm_addr
fn remove_address(user_id: str, address_id: str) -> dict
  desc: "Remove a shipping address"

@set_default
fn set_default_address(user_id: str, address_id: str) -> dict
  desc: "Set an address as the default shipping address"

@passwd
fn change_password(user_id: str, old_pass: str, new_pass: str) -> bool
  pre: len(new_pass) >= 8
  desc: "Change password after verifying old password"

@deactivate
fn deactivate_account(user_id: str) -> void
  desc: "Soft-delete user account"

@wish_add
fn add_to_wishlist(user_id: str, product_id: str) -> dict
  desc: "Add a product to user's wishlist"

@wish_rm
fn remove_from_wishlist(user_id: str, product_id: str) -> dict
  desc: "Remove a product from user's wishlist"

@wish_get
fn get_wishlist(user_id: str) -> list
  desc: "Get all products on user's wishlist"

@wish_to_cart
fn move_wishlist_to_cart(user_id: str, product_id: str) -> dict
  desc: "Move a wishlist item into the user's cart"

@validate_email
fn validate_email(email: str) -> bool
  desc: "Check if email format is valid and not already registered"

@by_email
fn find_by_email(email: str) -> dict
  desc: "Look up user by email address"
