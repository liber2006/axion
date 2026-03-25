@module main

@main
fn main() -> void
  desc: "Entry point. Initialize store, configure rate limiter, start HTTP server."

@init_state
fn init_state() -> dict
  desc: "Initialize application state: store, rate limiter config, base URL."

@dispatch
fn dispatch(request: dict, state: dict) -> dict
  desc: "Route dispatcher. Match request method+path to handler."

@match_route
fn match_route(method: str, path: str) -> str
  desc: "Pattern match method+path to route name."

@auto_save
fn auto_save_loop(state: dict) -> void
  desc: "Periodic save loop. Persists store to disk every 30 seconds."

@shutdown
fn handle_shutdown(state: dict) -> void
  desc: "Graceful shutdown: save store, log message."

@parse_request
fn parse_request(raw: dict) -> dict
  desc: "Normalize raw HTTP request into standard format."

@log_request
fn log_request(method: str, path: str, status: int) -> void
  desc: "Log HTTP request with method, path, status code."

@cors_headers
fn add_cors_headers(response: dict) -> dict
  desc: "Add CORS headers to response."

@config
fn load_config() -> dict
  desc: "Load config from env vars with defaults."
