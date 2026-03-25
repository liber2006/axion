//! Data storage: in-memory store with JSON file persistence.

use std::collections::HashMap;
use std::fs;
use std::path::Path;
use std::sync::Mutex;

use serde::{Deserialize, Serialize};

use crate::shortener::{self, generate_code, is_expired};
use crate::types::{ClickRecord, ShortenRequest, Stats, UrlEntry};

#[derive(Serialize, Deserialize)]
struct PersistData {
    urls: HashMap<String, UrlEntry>,
    clicks: Vec<ClickRecord>,
}

pub struct Store {
    urls: Mutex<HashMap<String, UrlEntry>>,
    clicks: Mutex<Vec<ClickRecord>>,
    persist_path: Option<String>,
}

impl Store {
    pub fn new(persist_path: Option<String>) -> Self {
        let store = Self {
            urls: Mutex::new(HashMap::new()),
            clicks: Mutex::new(Vec::new()),
            persist_path: persist_path.clone(),
        };
        if let Some(ref path) = persist_path {
            if Path::new(path).exists() {
                store.load();
            }
        }
        store
    }

    /// Create a short URL entry. Returns None if custom_code is taken.
    pub fn create(
        &self,
        original_url: &str,
        custom_code: Option<&str>,
        ttl_seconds: Option<u64>,
    ) -> Option<UrlEntry> {
        let mut urls = self.urls.lock().unwrap();

        let (code, custom) = if let Some(cc) = custom_code {
            if urls.contains_key(cc) {
                return None;
            }
            (cc.to_string(), true)
        } else {
            let code = Self::generate_unique_code_inner(&urls);
            (code, false)
        };

        let entry = UrlEntry {
            code: code.clone(),
            original_url: original_url.to_string(),
            created_at: shortener::now(),
            ttl_seconds,
            click_count: 0,
            custom,
        };

        urls.insert(code, entry.clone());
        drop(urls);
        self.persist();
        Some(entry)
    }

    /// Look up a URL by short code. Returns None if not found or expired.
    pub fn get(&self, code: &str) -> Option<UrlEntry> {
        let mut urls = self.urls.lock().unwrap();
        if let Some(entry) = urls.get(code) {
            if is_expired(entry.created_at, entry.ttl_seconds) {
                urls.remove(code);
                drop(urls);
                self.persist();
                return None;
            }
            Some(entry.clone())
        } else {
            None
        }
    }

    /// Increment the click counter for a code.
    pub fn increment_clicks(&self, code: &str) {
        let mut urls = self.urls.lock().unwrap();
        if let Some(entry) = urls.get_mut(code) {
            entry.click_count += 1;
        }
    }

    /// Delete a URL entry. Returns true if it existed.
    pub fn delete(&self, code: &str) -> bool {
        let mut urls = self.urls.lock().unwrap();
        let existed = urls.remove(code).is_some();
        if existed {
            drop(urls);
            self.persist();
        }
        existed
    }

    /// Return all non-expired entries.
    pub fn list_all(&self) -> Vec<UrlEntry> {
        let mut urls = self.urls.lock().unwrap();
        Self::cleanup_expired_inner(&mut urls);
        urls.values().cloned().collect()
    }

    /// Create multiple short URLs at once.
    pub fn bulk_create(&self, items: &[ShortenRequest]) -> Vec<Result<UrlEntry, String>> {
        items
            .iter()
            .map(|item| {
                match self.create(
                    &item.url,
                    item.custom_code.as_deref(),
                    item.ttl_seconds,
                ) {
                    Some(entry) => Ok(entry),
                    None => Err(format!(
                        "Code '{}' is already taken",
                        item.custom_code.as_deref().unwrap_or("")
                    )),
                }
            })
            .collect()
    }

    /// Record a click event and increment the counter.
    pub fn record_click(&self, code: &str, referrer: &str, user_agent: &str, ip: &str) {
        self.increment_clicks(code);
        let mut clicks = self.clicks.lock().unwrap();
        clicks.push(ClickRecord {
            code: code.to_string(),
            timestamp: shortener::now(),
            referrer: referrer.to_string(),
            user_agent: user_agent.to_string(),
            ip: ip.to_string(),
        });
    }

    /// Get all click records for a given code.
    pub fn get_clicks(&self, code: &str) -> Vec<ClickRecord> {
        let clicks = self.clicks.lock().unwrap();
        clicks.iter().filter(|c| c.code == code).cloned().collect()
    }

    /// Return global stats.
    pub fn stats(&self) -> Stats {
        let mut urls = self.urls.lock().unwrap();
        Self::cleanup_expired_inner(&mut urls);
        let total_clicks: u64 = urls.values().map(|e| e.click_count).sum();
        let clicks = self.clicks.lock().unwrap();
        Stats {
            total_urls: urls.len(),
            total_clicks,
            total_click_records: clicks.len(),
        }
    }

    // --- Internal ---

    fn generate_unique_code_inner(urls: &HashMap<String, UrlEntry>) -> String {
        for _ in 0..100 {
            let code = generate_code(6);
            if !urls.contains_key(&code) {
                return code;
            }
        }
        panic!("Failed to generate unique code after 100 attempts");
    }

    fn cleanup_expired_inner(urls: &mut HashMap<String, UrlEntry>) {
        let expired: Vec<String> = urls
            .iter()
            .filter(|(_, e)| is_expired(e.created_at, e.ttl_seconds))
            .map(|(k, _)| k.clone())
            .collect();
        for code in expired {
            urls.remove(&code);
        }
    }

    fn persist(&self) {
        let Some(ref path) = self.persist_path else {
            return;
        };
        let urls = self.urls.lock().unwrap();
        let clicks = self.clicks.lock().unwrap();
        let data = PersistData {
            urls: urls.clone(),
            clicks: clicks.clone(),
        };
        if let Some(parent) = Path::new(path).parent() {
            let _ = fs::create_dir_all(parent);
        }
        if let Ok(json) = serde_json::to_string_pretty(&data) {
            let _ = fs::write(path, json);
        }
    }

    fn load(&self) {
        let Some(ref path) = self.persist_path else {
            return;
        };
        let Ok(raw) = fs::read_to_string(path) else {
            return;
        };
        let Ok(data) = serde_json::from_str::<PersistData>(&raw) else {
            return;
        };
        *self.urls.lock().unwrap() = data.urls;
        *self.clicks.lock().unwrap() = data.clicks;
    }
}
