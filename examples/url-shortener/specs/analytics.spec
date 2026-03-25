@module analytics

@track_click
fn track_click(store: dict, code: str, request: dict) -> dict
  desc: "Record a click event with timestamp, referrer, user_agent, ip."

@click_count
fn get_click_count(store: dict, code: str) -> int
  post: result >= 0
  desc: "Get total click count for a short code."

@clicks_over_time
fn clicks_over_time(clicks: list, bucket_secs: float) -> list
  desc: "Bucket clicks into time intervals. Returns [{t: timestamp, n: count}]."

@top_referrers
fn top_referrers(clicks: list, limit: int) -> list
  pre: limit > 0
  desc: "Get top N referrers by click count."

@top_agents
fn top_user_agents(clicks: list, limit: int) -> list
  pre: limit > 0
  desc: "Get top N user agents by click count."

@geo_breakdown
fn geographic_breakdown(clicks: list) -> dict
  desc: "Group clicks by country. Returns {country: count}."

@hourly_dist
fn hourly_distribution(clicks: list) -> list
  post: result.length == 24
  desc: "Distribute clicks across 24 hours. Returns list of 24 counts."

@daily_stats
fn daily_stats(clicks: list, days: int) -> list
  pre: days > 0
  desc: "Get daily click counts for last N days."

@unique_visitors
fn unique_visitors(clicks: list) -> int
  post: result >= 0
  desc: "Count unique IPs in click list."

@summary
fn url_summary(store: dict, code: str) -> dict
  desc: "Full analytics summary: total clicks, uniques, top referrers, geo, hourly."

@global_stats
fn global_stats(store: dict) -> dict
  desc: "Global system stats: total urls, total clicks, top urls."

@click_rate
fn click_rate(clicks: list, window_secs: float) -> float
  desc: "Calculate clicks per second over a time window."

@bounce_rate
fn estimate_bounce_rate(clicks: list) -> float
  desc: "Estimate bounce rate from single-click IPs."

@peak_hour
fn find_peak_hour(clicks: list) -> int
  post: result >= 0 && result < 24
  desc: "Find the hour with most clicks."
