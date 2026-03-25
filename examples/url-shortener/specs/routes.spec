@module routes

@create_short
fn handle_create(request: dict, state: dict) -> dict
  desc: "POST /api/shorten - Create short URL. Body: {url, custom_code?, ttl?}. Returns {code, short_url, expires?}."

@create_bulk
fn handle_bulk_create(request: dict, state: dict) -> dict
  desc: "POST /api/shorten/bulk - Create multiple short URLs. Body: {urls: [{url, custom_code?, ttl?}]}."

@redirect
fn handle_redirect(request: dict, state: dict) -> dict
  desc: "GET /:code - Redirect to original URL. Records click analytics."

@get_stats
fn handle_stats(request: dict, state: dict) -> dict
  desc: "GET /api/stats/:code - Get analytics for a short URL."

@get_info
fn handle_info(request: dict, state: dict) -> dict
  desc: "GET /api/info/:code - Get URL metadata without analytics."

@delete_url
fn handle_delete(request: dict, state: dict) -> dict
  desc: "DELETE /api/urls/:code - Delete a short URL."

@list_urls
fn handle_list(request: dict, state: dict) -> dict
  desc: "GET /api/urls - List all URLs with pagination. Query: offset, limit."

@global_stats
fn handle_global_stats(request: dict, state: dict) -> dict
  desc: "GET /api/stats - Global system statistics."

@search
fn handle_search(request: dict, state: dict) -> dict
  desc: "GET /api/search?q=query - Search URLs by original URL."

@health
fn handle_health(request: dict, state: dict) -> dict
  desc: "GET /api/health - Health check endpoint."

@extract_ip
fn extract_client_ip(request: dict) -> str
  desc: "Extract client IP from request headers (X-Forwarded-For or remote_addr)."

@extract_code
fn extract_code_from_path(path: str) -> str
  desc: "Extract short code from URL path."

@parse_pagination
fn parse_pagination(request: dict) -> dict
  desc: "Parse offset and limit from query params with defaults."

@apply_rate_limit
fn apply_rate_limit(request: dict, state: dict) -> dict
  desc: "Check rate limit for request IP. Returns {allowed: bool, state: dict, response?: dict}."

@build_short_url
fn build_short_url(code: str, base_url: str) -> str
  desc: "Construct full short URL from code and base URL."
