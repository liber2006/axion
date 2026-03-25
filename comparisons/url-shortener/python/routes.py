"""API route handlers for the URL shortener service."""

import json
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

from analytics import get_analytics
from ratelimit import RateLimiter
from shortener import validate_custom_code, validate_url
from store import Store


class RequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler for the URL shortener API.

    Expects `server.store` and `server.rate_limiter` to be set.
    """

    def _store(self) -> Store:
        return self.server.store  # type: ignore[attr-defined]

    def _rate_limiter(self) -> RateLimiter:
        return self.server.rate_limiter  # type: ignore[attr-defined]

    def _client_ip(self) -> str:
        return self.client_address[0]

    def _send_json(self, status: int, data: dict | list) -> None:
        body = json.dumps(data, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_error(self, status: int, message: str) -> None:
        self._send_json(status, {"error": message})

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", 0))
        return self.rfile.read(length)

    def _parse_json_body(self) -> dict | list | None:
        body = self._read_body()
        if not body:
            return None
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            return None

    def _check_rate_limit(self) -> bool:
        """Returns True if request should proceed, False if rate-limited."""
        ip = self._client_ip()
        if not self._rate_limiter().is_allowed(ip):
            remaining = self._rate_limiter().remaining(ip)
            self._send_json(429, {
                "error": "Rate limit exceeded",
                "remaining": remaining,
            })
            return False
        return True

    # --- Routing ---

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        query = parse_qs(parsed.query)

        if path == "/api/health":
            self._send_json(200, {"status": "ok"})
        elif path == "/api/stats":
            self._handle_stats()
        elif path.startswith("/api/analytics/"):
            code = path[len("/api/analytics/"):]
            bucket = query.get("bucket", ["hour"])[0]
            self._handle_analytics(code, bucket)
        elif path == "/api/urls":
            self._handle_list_urls()
        elif path.startswith("/") and len(path) > 1 and not path.startswith("/api/"):
            code = path[1:]
            self._handle_redirect(code)
        else:
            self._send_error(404, "Not found")

    def do_POST(self) -> None:
        path = urlparse(self.path).path.rstrip("/")

        if not self._check_rate_limit():
            return

        if path == "/api/shorten":
            self._handle_shorten()
        elif path == "/api/bulk":
            self._handle_bulk()
        else:
            self._send_error(404, "Not found")

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path.rstrip("/")

        if path.startswith("/api/urls/"):
            code = path[len("/api/urls/"):]
            self._handle_delete(code)
        else:
            self._send_error(404, "Not found")

    # --- Handlers ---

    def _handle_shorten(self) -> None:
        data = self._parse_json_body()
        if not isinstance(data, dict):
            self._send_error(400, "Invalid JSON body")
            return

        url = data.get("url", "")
        valid, err = validate_url(url)
        if not valid:
            self._send_error(400, err)
            return

        custom_code = data.get("custom_code")
        if custom_code:
            valid, err = validate_custom_code(custom_code)
            if not valid:
                self._send_error(400, err)
                return

        ttl = data.get("ttl_seconds")
        if ttl is not None:
            if not isinstance(ttl, (int, float)) or ttl <= 0:
                self._send_error(400, "ttl_seconds must be a positive number")
                return
            ttl = int(ttl)

        entry = self._store().create(url, custom_code=custom_code, ttl_seconds=ttl)
        if entry is None:
            self._send_error(409, f"Code '{custom_code}' is already taken")
            return

        self._send_json(201, asdict(entry))

    def _handle_bulk(self) -> None:
        data = self._parse_json_body()
        if not isinstance(data, dict) or "urls" not in data:
            self._send_error(400, "Expected JSON with 'urls' array")
            return

        urls = data["urls"]
        if not isinstance(urls, list) or len(urls) == 0:
            self._send_error(400, "'urls' must be a non-empty array")
            return

        if len(urls) > 100:
            self._send_error(400, "Maximum 100 URLs per bulk request")
            return

        # Validate all URLs first
        for i, item in enumerate(urls):
            if not isinstance(item, dict) or "url" not in item:
                self._send_error(400, f"Item {i}: must be object with 'url' field")
                return
            valid, err = validate_url(item["url"])
            if not valid:
                self._send_error(400, f"Item {i}: {err}")
                return
            if item.get("custom_code"):
                valid, err = validate_custom_code(item["custom_code"])
                if not valid:
                    self._send_error(400, f"Item {i}: {err}")
                    return

        results = self._store().bulk_create(urls)
        serialized = []
        for r in results:
            if isinstance(r, dict):
                serialized.append(r)
            else:
                serialized.append(asdict(r))

        self._send_json(201, {"results": serialized})

    def _handle_redirect(self, code: str) -> None:
        entry = self._store().get(code)
        if entry is None:
            self._send_error(404, "Short URL not found")
            return

        self._store().record_click(
            code,
            referrer=self.headers.get("Referer", ""),
            user_agent=self.headers.get("User-Agent", ""),
            ip=self._client_ip(),
        )

        self.send_response(302)
        self.send_header("Location", entry.original_url)
        self.end_headers()

    def _handle_analytics(self, code: str, bucket: str) -> None:
        result = get_analytics(self._store(), code, bucket)
        if result is None:
            self._send_error(404, "Short URL not found")
            return
        self._send_json(200, result)

    def _handle_list_urls(self) -> None:
        entries = self._store().list_all()
        self._send_json(200, {"urls": [asdict(e) for e in entries]})

    def _handle_stats(self) -> None:
        self._send_json(200, self._store().stats())

    def _handle_delete(self, code: str) -> None:
        if self._store().delete(code):
            self._send_json(200, {"deleted": True})
        else:
            self._send_error(404, "Short URL not found")

    def log_message(self, format: str, *args: object) -> None:
        """Suppress default request logging."""
        pass
