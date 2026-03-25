@module checkout

@start
fn begin_checkout(user_id: str) -> dict
  desc: "Initialize checkout session from user's cart"

@validate
fn validate_cart(user_id: str) -> dict
  desc: "Validate all items in stock, prices current, return issues"

@apply_disc
fn apply_discounts(session: dict, codes: list) -> dict
  desc: "Apply discount codes to checkout session"

@calc_tax
fn calculate_tax(subtotal: f64, state: str) -> f64
  post: result >= 0
  desc: "Calculate tax based on subtotal and state/region"

@calc_ship
fn calculate_shipping(session: dict, method: str) -> f64
  pre: method == "standard" || method == "express" || method == "overnight"
  post: result >= 0
  desc: "Calculate shipping cost based on items and method"

@summary
fn order_summary(session: dict) -> dict
  desc: "Generate full summary: items, subtotal, discounts, tax, shipping, total"

@confirm
fn confirm_order(session: dict) -> dict
  desc: "Finalize order: reserve inventory, create order, clear cart"

@cancel
fn cancel_checkout(session_id: str) -> void
  desc: "Cancel checkout, release any reservations"

@set_address
fn set_shipping_address(session_id: str, address_id: str) -> dict
  desc: "Set shipping address for checkout session"

@set_payment
fn set_payment_method(session_id: str, payment: dict) -> dict
  desc: "Set payment method for checkout session"

@estimate
fn estimate_total(user_id: str) -> dict
  desc: "Quick estimate without full checkout session"
