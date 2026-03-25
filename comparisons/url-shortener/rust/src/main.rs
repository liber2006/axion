//! URL Shortener Service — Entry Point.
//!
//! A simple URL shortener with click tracking, analytics, rate limiting,
//! bulk creation, custom codes, and URL expiration.
//!
//! Usage:
//!     cargo run -- [--port PORT] [--persist PATH]

mod analytics;
mod ratelimit;
mod routes;
mod shortener;
mod store;
mod types;

use std::env;
use std::net::TcpListener;
use std::sync::Arc;
use std::thread;

use ratelimit::RateLimiter;
use routes::Router;
use store::Store;
use types::RateLimitConfig;

fn parse_args() -> (u16, Option<String>, usize, f64) {
    let args: Vec<String> = env::args().collect();
    let mut port: u16 = 8000;
    let mut persist: Option<String> = None;
    let mut rate_limit: usize = 60;
    let mut rate_window: f64 = 60.0;

    let mut i = 1;
    while i < args.len() {
        match args[i].as_str() {
            "--port" if i + 1 < args.len() => {
                port = args[i + 1].parse().unwrap_or(8000);
                i += 2;
            }
            "--persist" if i + 1 < args.len() => {
                persist = Some(args[i + 1].clone());
                i += 2;
            }
            "--rate-limit" if i + 1 < args.len() => {
                rate_limit = args[i + 1].parse().unwrap_or(60);
                i += 2;
            }
            "--rate-window" if i + 1 < args.len() => {
                rate_window = args[i + 1].parse().unwrap_or(60.0);
                i += 2;
            }
            _ => {
                i += 1;
            }
        }
    }

    (port, persist, rate_limit, rate_window)
}

fn main() {
    let (port, persist, rate_limit, rate_window) = parse_args();

    let store = Arc::new(Store::new(persist.clone()));
    let rate_limiter = Arc::new(RateLimiter::new(RateLimitConfig {
        max_requests: rate_limit,
        window_seconds: rate_window,
    }));

    let addr = format!("0.0.0.0:{}", port);
    let listener = TcpListener::bind(&addr).unwrap_or_else(|e| {
        eprintln!("Failed to bind to {}: {}", addr, e);
        std::process::exit(1);
    });

    println!("URL Shortener running on http://{}", addr);
    println!(
        "  Persistence: {}",
        persist.as_deref().unwrap_or("disabled")
    );
    println!("  Rate limit: {} req / {}s window", rate_limit, rate_window);

    for stream in listener.incoming() {
        match stream {
            Ok(stream) => {
                let router = Router {
                    store: Arc::clone(&store),
                    rate_limiter: Arc::clone(&rate_limiter),
                };
                thread::spawn(move || {
                    router.handle(stream);
                });
            }
            Err(e) => {
                eprintln!("Connection error: {}", e);
            }
        }
    }
}
