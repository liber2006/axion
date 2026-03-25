"""URL Shortener Service — Entry Point.

A simple URL shortener with click tracking, analytics, rate limiting,
bulk creation, custom codes, and URL expiration.

Usage:
    python main.py [--port PORT] [--persist PATH]
"""

import argparse
import signal
import sys
from http.server import HTTPServer

from ratelimit import RateLimiter, RateLimitConfig
from routes import RequestHandler
from store import Store


def create_server(
    port: int = 8000,
    persist_path: str | None = None,
    rate_limit_requests: int = 60,
    rate_limit_window: float = 60.0,
) -> HTTPServer:
    """Create and configure the HTTP server."""
    server = HTTPServer(("0.0.0.0", port), RequestHandler)

    # Attach shared state to the server instance
    server.store = Store(persist_path=persist_path)  # type: ignore[attr-defined]
    server.rate_limiter = RateLimiter(  # type: ignore[attr-defined]
        RateLimitConfig(
            max_requests=rate_limit_requests,
            window_seconds=rate_limit_window,
        )
    )

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="URL Shortener Service")
    parser.add_argument("--port", type=int, default=8000, help="Port to listen on")
    parser.add_argument("--persist", type=str, default=None, help="JSON file path for persistence")
    parser.add_argument("--rate-limit", type=int, default=60, help="Max requests per window per IP")
    parser.add_argument("--rate-window", type=float, default=60.0, help="Rate limit window in seconds")
    args = parser.parse_args()

    server = create_server(
        port=args.port,
        persist_path=args.persist,
        rate_limit_requests=args.rate_limit,
        rate_limit_window=args.rate_window,
    )

    def shutdown(signum: int, frame: object) -> None:
        print("\nShutting down...")
        server.shutdown()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    print(f"URL Shortener running on http://0.0.0.0:{args.port}")
    print(f"  Persistence: {args.persist or 'disabled'}")
    print(f"  Rate limit: {args.rate_limit} req / {args.rate_window}s window")

    server.serve_forever()


if __name__ == "__main__":
    main()
