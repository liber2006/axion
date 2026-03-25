@module ratelimit

@init
fn init_limiter(max_requests: int, window_secs: float) -> dict
  pre: max_requests > 0 && window_secs > 0
  desc: "Create a rate limiter config with max requests per time window."

@check
fn check_rate(store: dict, ip: str, config: dict) -> dict
  desc: "Check if IP is rate limited. Returns {allowed: bool, remaining: int, reset_at: float}."

@record
fn record_request(store: dict, ip: str) -> dict
  desc: "Record a request timestamp for an IP."

@cleanup_old
fn cleanup_old_events(store: dict, window_secs: float) -> dict
  desc: "Remove rate events older than the time window."

@remaining
fn remaining_requests(store: dict, ip: str, config: dict) -> int
  post: result >= 0
  desc: "Get remaining requests for an IP in current window."

@is_limited
fn is_rate_limited(store: dict, ip: str, config: dict) -> bool
  desc: "Quick check if IP is currently rate limited."

@reset_ip
fn reset_ip(store: dict, ip: str) -> dict
  desc: "Clear all rate limit data for an IP."

@reset_all
fn reset_all(store: dict) -> dict
  desc: "Clear all rate limit data."

@window_count
fn count_in_window(events: list, window_secs: float) -> int
  desc: "Count events within the time window from now."

@get_config
fn get_default_config() -> dict
  desc: "Return default rate limit config: 60 req/min."

@set_custom
fn set_custom_limit(config: dict, ip: str, max_req: int) -> dict
  desc: "Set a custom rate limit for a specific IP."

@get_limit
fn get_limit_for_ip(config: dict, ip: str) -> int
  desc: "Get the effective rate limit for an IP (custom or default)."
