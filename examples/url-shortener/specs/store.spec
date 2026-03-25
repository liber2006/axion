@module store

@init
fn init_store(path: str) -> dict
  desc: "Initialize store, loading from JSON file if exists. Returns store state dict."

@save
fn save_store(store: dict, path: str) -> void
  desc: "Persist store state to JSON file."

@put_url
fn put_url(store: dict, code: str, entry: dict) -> dict
  pre: code != "" && entry.url != ""
  desc: "Store a URL entry keyed by short code. Entry has url, created, expires, owner_ip."

@get_url
fn get_url(store: dict, code: str) -> dict
  pre: code != ""
  desc: "Retrieve URL entry by code. Returns null if not found or expired."

@del_url
fn delete_url(store: dict, code: str) -> dict
  pre: code != ""
  desc: "Remove a URL entry by code."

@has_code
fn has_code(store: dict, code: str) -> bool
  desc: "Check if a short code already exists in store."

@list_urls
fn list_urls(store: dict, offset: int, limit: int) -> list
  pre: offset >= 0 && limit > 0
  desc: "List URL entries with pagination."

@count_urls
fn count_urls(store: dict) -> int
  post: result >= 0
  desc: "Return total number of stored URLs."

@put_click
fn record_click(store: dict, code: str, click: dict) -> dict
  desc: "Append a click event to the click log for a code."

@get_clicks
fn get_clicks(store: dict, code: str) -> list
  desc: "Get all click events for a code."

@is_expired
fn is_expired(entry: dict) -> bool
  desc: "Check if a URL entry has passed its TTL."

@cleanup
fn cleanup_expired(store: dict) -> dict
  desc: "Remove all expired URL entries from store."

@put_rate
fn record_rate_event(store: dict, ip: str, timestamp: float) -> dict
  desc: "Record a rate limit event for an IP."

@get_rate
fn get_rate_events(store: dict, ip: str) -> list
  desc: "Get rate limit events for an IP."

@url_count_by_ip
fn count_urls_by_ip(store: dict, ip: str) -> int
  desc: "Count URLs created by a specific IP."

@search
fn search_urls(store: dict, query: str) -> list
  desc: "Search URL entries by original URL substring match."
