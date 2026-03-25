//! Click tracking and analytics computation.

use std::collections::HashMap;

use crate::store::Store;
use crate::types::{Analytics, ClickRecord, CountEntry, TimeBucket};

/// Aggregate clicks into time buckets.
pub fn clicks_over_time(clicks: &[ClickRecord], bucket: &str) -> Vec<TimeBucket> {
    let mut buckets: HashMap<String, u64> = HashMap::new();

    for click in clicks {
        let key = format_bucket(click.timestamp, bucket);
        *buckets.entry(key).or_insert(0) += 1;
    }

    let mut result: Vec<TimeBucket> = buckets
        .into_iter()
        .map(|(bucket, count)| TimeBucket { bucket, count })
        .collect();
    result.sort_by(|a, b| a.bucket.cmp(&b.bucket));
    result
}

/// Return the most common referrers.
pub fn top_referrers(clicks: &[ClickRecord], limit: usize) -> Vec<CountEntry> {
    top_by(clicks, |c| {
        if c.referrer.is_empty() {
            "(direct)".to_string()
        } else {
            c.referrer.clone()
        }
    }, limit)
}

/// Return the most common user agents.
pub fn top_user_agents(clicks: &[ClickRecord], limit: usize) -> Vec<CountEntry> {
    top_by(clicks, |c| {
        if c.user_agent.is_empty() {
            "(unknown)".to_string()
        } else {
            c.user_agent.clone()
        }
    }, limit)
}

/// Compute full analytics for a short code. Returns None if code doesn't exist.
pub fn get_analytics(store: &Store, code: &str, bucket: &str) -> Option<Analytics> {
    let entry = store.get(code)?;
    let clicks = store.get_clicks(code);

    Some(Analytics {
        code: code.to_string(),
        original_url: entry.original_url,
        total_clicks: entry.click_count,
        created_at: entry.created_at,
        clicks_over_time: clicks_over_time(&clicks, bucket),
        top_referrers: top_referrers(&clicks, 10),
        top_user_agents: top_user_agents(&clicks, 10),
    })
}

// --- Helpers ---

fn format_bucket(timestamp: f64, bucket: &str) -> String {
    let secs = timestamp as i64;
    // Manual UTC time decomposition (no chrono dependency)
    let days_since_epoch = secs / 86400;
    let time_of_day = secs % 86400;
    let hours = time_of_day / 3600;
    let minutes = (time_of_day % 3600) / 60;

    // Civil date from days since epoch (algorithm from Howard Hinnant)
    let z = days_since_epoch + 719468;
    let era = (if z >= 0 { z } else { z - 146096 }) / 146097;
    let doe = (z - era * 146097) as u64;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let y = yoe as i64 + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = if m <= 2 { y + 1 } else { y };

    match bucket {
        "minute" => format!("{:04}-{:02}-{:02} {:02}:{:02}", y, m, d, hours, minutes),
        "day" => format!("{:04}-{:02}-{:02}", y, m, d),
        _ => format!("{:04}-{:02}-{:02} {:02}:00", y, m, d, hours), // hour
    }
}

fn top_by<F>(clicks: &[ClickRecord], key_fn: F, limit: usize) -> Vec<CountEntry>
where
    F: Fn(&ClickRecord) -> String,
{
    let mut counts: HashMap<String, u64> = HashMap::new();
    for click in clicks {
        let key = key_fn(click);
        *counts.entry(key).or_insert(0) += 1;
    }

    let mut entries: Vec<CountEntry> = counts
        .into_iter()
        .map(|(name, count)| CountEntry { name, count })
        .collect();
    entries.sort_by(|a, b| b.count.cmp(&a.count));
    entries.truncate(limit);
    entries
}
