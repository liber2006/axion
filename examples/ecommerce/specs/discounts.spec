@module discounts

@create
fn create_discount(data: dict) -> dict
  pre: has_key(data, "code") && has_key(data, "type")
  post: has_key(result, "id")
  desc: "Create a discount: type=percentage|fixed|bogo"

@get
fn get_discount(code: str) -> dict
  desc: "Retrieve discount by code"

@apply
fn apply_discount(code: str, cart: dict) -> dict
  desc: "Apply discount code to cart, return adjusted totals"

@validate
fn validate_discount(code: str, cart: dict) -> dict
  desc: "Check if discount is valid for this cart, return {valid, reason}"

@calc_pct
fn percentage_discount(price: f64, percent: f64) -> f64
  pre: percent > 0 && percent <= 100
  desc: "Calculate price after percentage discount"

@calc_fixed
fn fixed_discount(price: f64, amount: f64) -> f64
  pre: amount > 0
  post: result >= 0
  desc: "Calculate price after fixed amount discount"

@calc_bogo
fn buy_one_get_one(items: list) -> list
  desc: "Apply BOGO: cheapest qualifying item free"

@check_min
fn check_minimum(cart_total: f64, minimum: f64) -> bool
  desc: "Check if cart meets minimum purchase requirement"

@is_expired
fn is_expired(discount: dict) -> bool
  desc: "Check if discount has passed its expiry date"

@stack
fn stack_discounts(codes: list, cart: dict) -> dict
  desc: "Apply multiple stackable discounts in best order"

@best
fn find_best_discount(codes: list, cart: dict) -> dict
  desc: "Find the single discount giving the greatest savings"

@list_active
fn list_active_discounts() -> list
  desc: "Get all currently active (non-expired) discounts"

@deactivate
fn deactivate_discount(code: str) -> void
  desc: "Manually deactivate a discount code"

@usage_count
fn get_usage_count(code: str) -> int
  post: result >= 0
  desc: "Get how many times a discount code has been used"
