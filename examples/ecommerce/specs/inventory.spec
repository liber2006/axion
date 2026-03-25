@module inventory

@check
fn check_stock(product_id: str) -> int
  post: result >= 0
  desc: "Get current available stock for a product"

@reserve
fn reserve_stock(product_id: str, quantity: int) -> bool
  pre: quantity > 0
  desc: "Reserve stock for a pending order, returns success"

@release
fn release_stock(product_id: str, quantity: int) -> void
  pre: quantity > 0
  desc: "Release previously reserved stock back to available"

@restock
fn add_stock(product_id: str, quantity: int) -> int
  pre: quantity > 0
  post: result >= quantity
  desc: "Add stock quantity, return new total"

@low_alerts
fn low_stock_alerts(threshold: int) -> list
  desc: "Get products with stock at or below threshold"

@bulk_check
fn check_multiple(product_ids: list) -> dict
  desc: "Check stock levels for multiple products at once"

@set_threshold
fn set_threshold(product_id: str, threshold: int) -> void
  pre: threshold >= 0
  desc: "Set low-stock alert threshold for a product"

@history
fn stock_history(product_id: str) -> list
  desc: "Get stock change history for a product"

@available
fn is_available(product_id: str, quantity: int) -> bool
  pre: quantity > 0
  desc: "Check if requested quantity is available"

@deduct
fn deduct_stock(product_id: str, quantity: int) -> int
  pre: quantity > 0
  desc: "Permanently deduct stock after order confirmed"

@summary
fn inventory_summary() -> dict
  desc: "Get total products, total stock, low stock count"

@adjust
fn adjust_stock(product_id: str, quantity: int, reason: str) -> dict
  desc: "Manual stock adjustment with reason logging"
