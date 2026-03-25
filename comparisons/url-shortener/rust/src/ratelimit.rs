//! Per-IP rate limiting using a sliding window counter.

use std::collections::HashMap;
use std::sync::Mutex;

use crate::shortener;
use crate::types::RateLimitConfig;

struct WindowEntry {
    timestamps: Vec<f64>,
}

pub struct RateLimiter {
    config: RateLimitConfig,
    windows: Mutex<HashMap<String, WindowEntry>>,
}

impl RateLimiter {
    pub fn new(config: RateLimitConfig) -> Self {
        Self {
            config,
            windows: Mutex::new(HashMap::new()),
        }
    }

    /// Check if a request from the given IP is allowed.
    pub fn is_allowed(&self, ip: &str) -> bool {
        let now = shortener::now();
        let cutoff = now - self.config.window_seconds;

        let mut windows = self.windows.lock().unwrap();
        let entry = windows
            .entry(ip.to_string())
            .or_insert_with(|| WindowEntry {
                timestamps: Vec::new(),
            });

        entry.timestamps.retain(|&t| t > cutoff);

        if entry.timestamps.len() >= self.config.max_requests {
            return false;
        }

        entry.timestamps.push(now);
        true
    }

    /// Return how many requests remain in the current window for this IP.
    pub fn remaining(&self, ip: &str) -> usize {
        let now = shortener::now();
        let cutoff = now - self.config.window_seconds;

        let windows = self.windows.lock().unwrap();
        match windows.get(ip) {
            None => self.config.max_requests,
            Some(entry) => {
                let count = entry.timestamps.iter().filter(|&&t| t > cutoff).count();
                self.config.max_requests.saturating_sub(count)
            }
        }
    }

    /// Reset the rate limit window for an IP.
    pub fn reset(&self, ip: &str) {
        let mut windows = self.windows.lock().unwrap();
        windows.remove(ip);
    }

    /// Remove stale entries. Returns number of entries cleaned.
    pub fn cleanup(&self) -> usize {
        let now = shortener::now();
        let cutoff = now - self.config.window_seconds;
        let mut windows = self.windows.lock().unwrap();

        let stale: Vec<String> = windows
            .iter()
            .filter(|(_, entry)| !entry.timestamps.iter().any(|&t| t > cutoff))
            .map(|(ip, _)| ip.clone())
            .collect();

        let count = stale.len();
        for ip in stale {
            windows.remove(&ip);
        }
        count
    }
}
