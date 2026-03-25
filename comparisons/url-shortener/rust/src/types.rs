//! Core types for the URL shortener service.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UrlEntry {
    pub code: String,
    pub original_url: String,
    pub created_at: f64,
    pub ttl_seconds: Option<u64>,
    pub click_count: u64,
    pub custom: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ClickRecord {
    pub code: String,
    pub timestamp: f64,
    pub referrer: String,
    pub user_agent: String,
    pub ip: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ShortenRequest {
    pub url: String,
    pub custom_code: Option<String>,
    pub ttl_seconds: Option<u64>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BulkRequest {
    pub urls: Vec<ShortenRequest>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Analytics {
    pub code: String,
    pub original_url: String,
    pub total_clicks: u64,
    pub created_at: f64,
    pub clicks_over_time: Vec<TimeBucket>,
    pub top_referrers: Vec<CountEntry>,
    pub top_user_agents: Vec<CountEntry>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TimeBucket {
    pub bucket: String,
    pub count: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CountEntry {
    pub name: String,
    pub count: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Stats {
    pub total_urls: usize,
    pub total_clicks: u64,
    pub total_click_records: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ApiError {
    pub error: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BulkResult {
    pub results: Vec<serde_json::Value>,
}

#[derive(Debug, Clone)]
pub struct RateLimitConfig {
    pub max_requests: usize,
    pub window_seconds: f64,
}

impl Default for RateLimitConfig {
    fn default() -> Self {
        Self {
            max_requests: 60,
            window_seconds: 60.0,
        }
    }
}
