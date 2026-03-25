//! API route handlers for the URL shortener service.
//!
//! Uses only the standard library's TCP listener — no HTTP framework.
//! Parses raw HTTP/1.1 requests and writes raw responses.

use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::net::TcpStream;
use std::sync::Arc;

use crate::analytics::get_analytics;
use crate::ratelimit::RateLimiter;
use crate::shortener::{validate_custom_code, validate_url};
use crate::store::Store;
use crate::types::ShortenRequest;

pub struct Router {
    pub store: Arc<Store>,
    pub rate_limiter: Arc<RateLimiter>,
}

impl Router {
    pub fn handle(&self, mut stream: TcpStream) {
        let peer_ip = stream
            .peer_addr()
            .map(|a| a.ip().to_string())
            .unwrap_or_else(|_| "unknown".to_string());

        let mut reader = BufReader::new(stream.try_clone().unwrap());

        // Parse request line
        let mut request_line = String::new();
        if reader.read_line(&mut request_line).is_err() {
            return;
        }
        let parts: Vec<&str> = request_line.trim().split_whitespace().collect();
        if parts.len() < 2 {
            return;
        }
        let method = parts[0];
        let raw_path = parts[1];

        // Parse headers
        let mut headers: HashMap<String, String> = HashMap::new();
        let mut content_length: usize = 0;
        loop {
            let mut line = String::new();
            if reader.read_line(&mut line).is_err() {
                return;
            }
            let trimmed = line.trim();
            if trimmed.is_empty() {
                break;
            }
            if let Some((key, value)) = trimmed.split_once(':') {
                let k = key.trim().to_lowercase();
                let v = value.trim().to_string();
                if k == "content-length" {
                    content_length = v.parse().unwrap_or(0);
                }
                headers.insert(k, v);
            }
        }

        // Read body
        let body = if content_length > 0 {
            let mut buf = vec![0u8; content_length];
            if std::io::Read::read_exact(&mut reader, &mut buf).is_err() {
                return;
            }
            String::from_utf8_lossy(&buf).to_string()
        } else {
            String::new()
        };

        // Parse path and query
        let (path, query_string) = raw_path.split_once('?').unwrap_or((raw_path, ""));
        let path = path.trim_end_matches('/');
        let path = if path.is_empty() { "/" } else { path };
        let query = parse_query(query_string);

        let referrer = headers.get("referer").cloned().unwrap_or_default();
        let user_agent = headers.get("user-agent").cloned().unwrap_or_default();
        let ip = headers
            .get("x-forwarded-for")
            .and_then(|v| v.split(',').next().map(|s| s.trim().to_string()))
            .unwrap_or(peer_ip);

        // Route
        let response = match method {
            "GET" => self.handle_get(path, &query, &referrer, &user_agent, &ip),
            "POST" => self.handle_post(path, &body, &ip),
            "DELETE" => self.handle_delete(path),
            _ => Response::json(405, r#"{"error":"Method not allowed"}"#),
        };

        let _ = write!(
            stream,
            "HTTP/1.1 {} {}\r\n{}\r\n{}",
            response.status,
            status_text(response.status),
            response
                .headers
                .iter()
                .map(|(k, v)| format!("{}: {}\r\n", k, v))
                .collect::<String>(),
            response.body,
        );
    }

    fn handle_get(
        &self,
        path: &str,
        query: &HashMap<String, String>,
        referrer: &str,
        user_agent: &str,
        ip: &str,
    ) -> Response {
        if path == "/api/health" {
            return Response::json(200, r#"{"status":"ok"}"#);
        }
        if path == "/api/stats" {
            let stats = self.store.stats();
            return Response::json(200, &serde_json::to_string(&stats).unwrap());
        }
        if let Some(code) = path.strip_prefix("/api/analytics/") {
            let bucket = query.get("bucket").map(|s| s.as_str()).unwrap_or("hour");
            return match get_analytics(&self.store, code, bucket) {
                Some(analytics) => {
                    Response::json(200, &serde_json::to_string(&analytics).unwrap())
                }
                None => Response::json(404, r#"{"error":"Short URL not found"}"#),
            };
        }
        if path == "/api/urls" {
            let entries = self.store.list_all();
            let body = serde_json::json!({ "urls": entries });
            return Response::json(200, &body.to_string());
        }
        // Redirect
        if path.len() > 1 && !path.starts_with("/api/") {
            let code = &path[1..];
            return match self.store.get(code) {
                Some(entry) => {
                    self.store.record_click(code, referrer, user_agent, ip);
                    Response::redirect(&entry.original_url)
                }
                None => Response::json(404, r#"{"error":"Short URL not found"}"#),
            };
        }
        Response::json(404, r#"{"error":"Not found"}"#)
    }

    fn handle_post(&self, path: &str, body: &str, ip: &str) -> Response {
        if !self.rate_limiter.is_allowed(ip) {
            let remaining = self.rate_limiter.remaining(ip);
            return Response::json(
                429,
                &format!(r#"{{"error":"Rate limit exceeded","remaining":{}}}"#, remaining),
            );
        }

        if path == "/api/shorten" {
            return self.handle_shorten(body);
        }
        if path == "/api/bulk" {
            return self.handle_bulk(body);
        }
        Response::json(404, r#"{"error":"Not found"}"#)
    }

    fn handle_delete(&self, path: &str) -> Response {
        if let Some(code) = path.strip_prefix("/api/urls/") {
            if self.store.delete(code) {
                return Response::json(200, r#"{"deleted":true}"#);
            }
            return Response::json(404, r#"{"error":"Short URL not found"}"#);
        }
        Response::json(404, r#"{"error":"Not found"}"#)
    }

    fn handle_shorten(&self, body: &str) -> Response {
        let data: serde_json::Value = match serde_json::from_str(body) {
            Ok(v) => v,
            Err(_) => return Response::json(400, r#"{"error":"Invalid JSON body"}"#),
        };

        let url = data["url"].as_str().unwrap_or("");
        if let Err(e) = validate_url(url) {
            return Response::json(400, &format!(r#"{{"error":"{}"}}"#, e));
        }

        let custom_code = data["custom_code"].as_str();
        if let Some(cc) = custom_code {
            if let Err(e) = validate_custom_code(cc) {
                return Response::json(400, &format!(r#"{{"error":"{}"}}"#, e));
            }
        }

        let ttl = data["ttl_seconds"].as_u64();
        if let Some(serde_json::Value::Number(n)) = data.get("ttl_seconds") {
            if n.as_f64().map_or(true, |v| v <= 0.0) {
                return Response::json(400, r#"{"error":"ttl_seconds must be a positive number"}"#);
            }
        }

        match self.store.create(url, custom_code, ttl) {
            Some(entry) => Response::json(201, &serde_json::to_string(&entry).unwrap()),
            None => Response::json(
                409,
                &format!(
                    r#"{{"error":"Code '{}' is already taken"}}"#,
                    custom_code.unwrap_or("")
                ),
            ),
        }
    }

    fn handle_bulk(&self, body: &str) -> Response {
        let data: serde_json::Value = match serde_json::from_str(body) {
            Ok(v) => v,
            Err(_) => return Response::json(400, r#"{"error":"Expected JSON with 'urls' array"}"#),
        };

        let urls = match data.get("urls").and_then(|v| v.as_array()) {
            Some(arr) if !arr.is_empty() => arr,
            Some(_) => {
                return Response::json(400, r#"{"error":"'urls' must be a non-empty array"}"#)
            }
            None => {
                return Response::json(400, r#"{"error":"Expected JSON with 'urls' array"}"#)
            }
        };

        if urls.len() > 100 {
            return Response::json(400, r#"{"error":"Maximum 100 URLs per bulk request"}"#);
        }

        let mut items: Vec<ShortenRequest> = Vec::new();
        for (i, item) in urls.iter().enumerate() {
            let url = match item["url"].as_str() {
                Some(u) => u,
                None => {
                    return Response::json(
                        400,
                        &format!(r#"{{"error":"Item {}: must be object with 'url' field"}}"#, i),
                    )
                }
            };
            if let Err(e) = validate_url(url) {
                return Response::json(400, &format!(r#"{{"error":"Item {}: {}"}}"#, i, e));
            }
            if let Some(cc) = item["custom_code"].as_str() {
                if let Err(e) = validate_custom_code(cc) {
                    return Response::json(400, &format!(r#"{{"error":"Item {}: {}"}}"#, i, e));
                }
            }
            items.push(ShortenRequest {
                url: url.to_string(),
                custom_code: item["custom_code"].as_str().map(|s| s.to_string()),
                ttl_seconds: item["ttl_seconds"].as_u64(),
            });
        }

        let results = self.store.bulk_create(&items);
        let json_results: Vec<serde_json::Value> = results
            .into_iter()
            .zip(items.iter())
            .map(|(r, item)| match r {
                Ok(entry) => serde_json::to_value(&entry).unwrap(),
                Err(e) => serde_json::json!({"error": e, "url": item.url}),
            })
            .collect();

        let body = serde_json::json!({ "results": json_results });
        Response::json(201, &body.to_string())
    }
}

// --- HTTP Response ---

struct Response {
    status: u16,
    headers: Vec<(String, String)>,
    body: String,
}

impl Response {
    fn json(status: u16, body: &str) -> Self {
        Self {
            status,
            headers: vec![
                ("Content-Type".into(), "application/json".into()),
                ("Content-Length".into(), body.len().to_string()),
            ],
            body: body.to_string(),
        }
    }

    fn redirect(location: &str) -> Self {
        Self {
            status: 302,
            headers: vec![
                ("Location".into(), location.to_string()),
                ("Content-Length".into(), "0".into()),
            ],
            body: String::new(),
        }
    }
}

fn status_text(status: u16) -> &'static str {
    match status {
        200 => "OK",
        201 => "Created",
        302 => "Found",
        400 => "Bad Request",
        404 => "Not Found",
        405 => "Method Not Allowed",
        409 => "Conflict",
        429 => "Too Many Requests",
        500 => "Internal Server Error",
        _ => "Unknown",
    }
}

fn parse_query(query: &str) -> HashMap<String, String> {
    let mut map = HashMap::new();
    if query.is_empty() {
        return map;
    }
    for pair in query.split('&') {
        if let Some((k, v)) = pair.split_once('=') {
            map.insert(k.to_string(), v.to_string());
        }
    }
    map
}
