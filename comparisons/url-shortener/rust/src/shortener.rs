//! URL shortening logic: code generation, validation, and URL management.

use std::time::{SystemTime, UNIX_EPOCH};

const CHARSET: &[u8] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
const CODE_LENGTH: usize = 6;

const RESERVED_CODES: &[&str] = &["api", "admin", "health", "stats", "bulk"];

/// Generate a random short code using a simple LCG PRNG seeded from system time.
pub fn generate_code(length: usize) -> String {
    let mut seed = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_nanos() as u64;

    let mut code = String::with_capacity(length);
    for _ in 0..length {
        // LCG: seed = seed * 6364136223846793005 + 1442695040888963407
        seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        let idx = (seed >> 33) as usize % CHARSET.len();
        code.push(CHARSET[idx] as char);
    }
    code
}

/// Generate a deterministic short code from a URL using a simple hash.
pub fn generate_code_from_url(url: &str) -> String {
    // Simple DJB2-style hash
    let mut hash: u64 = 5381;
    for byte in url.bytes() {
        hash = hash.wrapping_mul(33).wrapping_add(byte as u64);
    }

    let mut code = String::with_capacity(CODE_LENGTH);
    for i in 0..CODE_LENGTH {
        let shifted = hash.wrapping_shr((i as u32) * 8);
        let idx = (shifted as usize) % CHARSET.len();
        code.push(CHARSET[idx] as char);
    }
    code
}

/// Validate a URL. Returns Ok(()) or Err(error_message).
pub fn validate_url(url: &str) -> Result<(), String> {
    if url.is_empty() {
        return Err("URL is empty".into());
    }
    if url.len() > 2048 {
        return Err("URL exceeds maximum length of 2048 characters".into());
    }

    // Check scheme
    if !url.starts_with("http://") && !url.starts_with("https://") {
        return Err("Invalid scheme: only http and https are allowed".into());
    }

    // Extract host portion
    let after_scheme = if url.starts_with("https://") {
        &url[8..]
    } else {
        &url[7..]
    };

    if after_scheme.is_empty() {
        return Err("URL has no host".into());
    }

    // Basic host validation: must have at least one dot and valid chars before the path
    let host_end = after_scheme.find('/').unwrap_or(after_scheme.len());
    let host_port = &after_scheme[..host_end];
    let host = if let Some(colon_pos) = host_port.rfind(':') {
        // Could be port; check if everything after colon is digits
        let after_colon = &host_port[colon_pos + 1..];
        if after_colon.chars().all(|c| c.is_ascii_digit()) && !after_colon.is_empty() {
            &host_port[..colon_pos]
        } else {
            host_port
        }
    } else {
        host_port
    };

    if host.is_empty() {
        return Err("URL has no host".into());
    }

    if !host.contains('.') {
        return Err("URL format is invalid".into());
    }

    // Check host chars
    for ch in host.chars() {
        if !ch.is_ascii_alphanumeric() && ch != '-' && ch != '.' {
            return Err("URL format is invalid".into());
        }
    }

    Ok(())
}

/// Validate a custom short code. Returns Ok(()) or Err(error_message).
pub fn validate_custom_code(code: &str) -> Result<(), String> {
    if code.is_empty() {
        return Err("Code is empty".into());
    }
    if code.len() < 3 || code.len() > 32 {
        return Err("Code must be between 3 and 32 characters".into());
    }
    if !code
        .chars()
        .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')
    {
        return Err("Code may only contain letters, digits, hyphens, and underscores".into());
    }
    if RESERVED_CODES.contains(&code.to_lowercase().as_str()) {
        return Err(format!("Code '{}' is reserved", code));
    }
    Ok(())
}

/// Check whether a URL entry has expired.
pub fn is_expired(created_at: f64, ttl_seconds: Option<u64>) -> bool {
    match ttl_seconds {
        None => false,
        Some(ttl) => {
            let now = SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap()
                .as_secs_f64();
            now > created_at + ttl as f64
        }
    }
}

/// Get current unix timestamp as f64.
pub fn now() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_secs_f64()
}
