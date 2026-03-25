@module main

@main
fn main() -> void
  desc: "Entry point - start HTTP API server and dispatch routes"

@route
fn route(method: str, path: str, body: dict) -> dict
  desc: "Route an API request to the appropriate handler"

@r_products
fn handle_products(method: str, path: str, body: dict) -> dict
  desc: "Handle /products/* routes"

@r_cart
fn handle_cart(method: str, path: str, body: dict) -> dict
  desc: "Handle /cart/* routes"

@r_checkout
fn handle_checkout(method: str, path: str, body: dict) -> dict
  desc: "Handle /checkout/* routes"

@r_orders
fn handle_orders(method: str, path: str, body: dict) -> dict
  desc: "Handle /orders/* routes"

@r_users
fn handle_users(method: str, path: str, body: dict) -> dict
  desc: "Handle /users/* routes"

@r_reviews
fn handle_reviews(method: str, path: str, body: dict) -> dict
  desc: "Handle /reviews/* routes"

@r_inventory
fn handle_inventory(method: str, path: str, body: dict) -> dict
  desc: "Handle /inventory/* routes"

@r_discounts
fn handle_discounts(method: str, path: str, body: dict) -> dict
  desc: "Handle /discounts/* routes"

@extract_id
fn extract_id(path: str) -> str
  desc: "Extract resource id from path like /products/abc123"

@parse_qs
fn parse_query_string(path: str) -> dict
  desc: "Parse query string parameters from path"
