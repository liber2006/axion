@module orders

@create
fn create_order(data: dict) -> dict
  pre: has_key(data, "user_id") && has_key(data, "items")
  post: has_key(result, "id")
  desc: "Create a new order from checkout data"

@get
fn get_order(order_id: str) -> dict
  desc: "Retrieve order by id"

@status
fn update_status(order_id: str, status: str) -> dict
  pre: status == "pending" || status == "confirmed" || status == "shipped" || status == "delivered" || status == "cancelled"
  desc: "Update order status with timestamp"

@history
fn order_history(user_id: str) -> list
  desc: "Get all orders for a user, newest first"

@cancel
fn cancel_order(order_id: str) -> dict
  desc: "Cancel order if not yet shipped, release inventory"

@refund
fn process_refund(order_id: str) -> dict
  desc: "Process refund for cancelled/returned order"

@track
fn get_tracking(order_id: str) -> dict
  desc: "Get shipping tracking info for an order"

@search
fn search_orders(query: dict) -> list
  desc: "Search orders by status, date range, user"

@stats
fn order_statistics(user_id: str) -> dict
  desc: "Get order stats: total orders, total spent, avg order value"

@add_note
fn add_order_note(order_id: str, note: str) -> dict
  desc: "Add internal note to an order"

@timeline
fn order_timeline(order_id: str) -> list
  desc: "Get full status change timeline for an order"

@recent
fn recent_orders(limit: int) -> list
  pre: limit > 0
  desc: "Get most recent orders across all users"
