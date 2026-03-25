"""Data storage: in-memory store with JSON file persistence."""

import json
import os
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from shortener import generate_code, is_expired


@dataclass
class UrlEntry:
    """A stored URL mapping."""
    code: str
    original_url: str
    created_at: float
    ttl_seconds: int | None = None
    click_count: int = 0
    custom: bool = False


@dataclass
class ClickRecord:
    """A single click event."""
    code: str
    timestamp: float
    referrer: str = ""
    user_agent: str = ""
    ip: str = ""


class Store:
    """Thread-safe in-memory URL store with optional JSON persistence."""

    def __init__(self, persist_path: str | None = None):
        self._lock = threading.Lock()
        self._urls: dict[str, UrlEntry] = {}
        self._clicks: list[ClickRecord] = []
        self._persist_path = persist_path
        if persist_path and os.path.exists(persist_path):
            self._load()

    # --- URL CRUD ---

    def create(
        self,
        original_url: str,
        custom_code: str | None = None,
        ttl_seconds: int | None = None,
    ) -> UrlEntry | None:
        """Create a short URL entry. Returns None if custom_code is taken."""
        with self._lock:
            if custom_code:
                if custom_code in self._urls:
                    return None
                code = custom_code
                custom = True
            else:
                code = self._generate_unique_code()
                custom = False

            entry = UrlEntry(
                code=code,
                original_url=original_url,
                created_at=time.time(),
                ttl_seconds=ttl_seconds,
                custom=custom,
            )
            self._urls[code] = entry
            self._persist()
            return entry

    def get(self, code: str) -> UrlEntry | None:
        """Look up a URL by its short code. Returns None if not found or expired."""
        with self._lock:
            entry = self._urls.get(code)
            if entry is None:
                return None
            if is_expired(entry.created_at, entry.ttl_seconds):
                del self._urls[code]
                self._persist()
                return None
            return entry

    def increment_clicks(self, code: str) -> None:
        """Increment the click counter for a code."""
        with self._lock:
            entry = self._urls.get(code)
            if entry:
                entry.click_count += 1
                self._persist()

    def delete(self, code: str) -> bool:
        """Delete a URL entry. Returns True if it existed."""
        with self._lock:
            if code in self._urls:
                del self._urls[code]
                self._persist()
                return True
            return False

    def list_all(self) -> list[UrlEntry]:
        """Return all non-expired entries."""
        with self._lock:
            self._cleanup_expired()
            return list(self._urls.values())

    def bulk_create(
        self,
        urls: list[dict],
    ) -> list[UrlEntry | dict]:
        """Create multiple short URLs at once.

        Each item in `urls` should have 'url' and optionally 'custom_code' and 'ttl_seconds'.
        Returns a list of UrlEntry on success or error dicts on failure.
        """
        results: list[UrlEntry | dict] = []
        for item in urls:
            original_url = item.get("url", "")
            custom_code = item.get("custom_code")
            ttl = item.get("ttl_seconds")
            entry = self.create(original_url, custom_code=custom_code, ttl_seconds=ttl)
            if entry is None:
                results.append({"error": f"Code '{custom_code}' is already taken", "url": original_url})
            else:
                results.append(entry)
        return results

    # --- Click tracking ---

    def record_click(self, code: str, referrer: str = "", user_agent: str = "", ip: str = "") -> None:
        """Record a click event and increment the counter."""
        self.increment_clicks(code)
        with self._lock:
            self._clicks.append(ClickRecord(
                code=code,
                timestamp=time.time(),
                referrer=referrer,
                user_agent=user_agent,
                ip=ip,
            ))

    def get_clicks(self, code: str) -> list[ClickRecord]:
        """Get all click records for a given code."""
        with self._lock:
            return [c for c in self._clicks if c.code == code]

    # --- Stats ---

    def stats(self) -> dict:
        """Return global stats."""
        with self._lock:
            self._cleanup_expired()
            total_urls = len(self._urls)
            total_clicks = sum(e.click_count for e in self._urls.values())
            return {
                "total_urls": total_urls,
                "total_clicks": total_clicks,
                "total_click_records": len(self._clicks),
            }

    # --- Internal ---

    def _generate_unique_code(self) -> str:
        for _ in range(100):
            code = generate_code()
            if code not in self._urls:
                return code
        raise RuntimeError("Failed to generate unique code after 100 attempts")

    def _cleanup_expired(self) -> None:
        expired = [
            code for code, entry in self._urls.items()
            if is_expired(entry.created_at, entry.ttl_seconds)
        ]
        for code in expired:
            del self._urls[code]
        if expired:
            self._persist()

    def _persist(self) -> None:
        if not self._persist_path:
            return
        data = {
            "urls": {code: asdict(entry) for code, entry in self._urls.items()},
            "clicks": [asdict(c) for c in self._clicks],
        }
        Path(self._persist_path).parent.mkdir(parents=True, exist_ok=True)
        with open(self._persist_path, "w") as f:
            json.dump(data, f, indent=2)

    def _load(self) -> None:
        try:
            with open(self._persist_path, "r") as f:  # type: ignore[arg-type]
                data = json.load(f)
            for code, entry_data in data.get("urls", {}).items():
                self._urls[code] = UrlEntry(**entry_data)
            for click_data in data.get("clicks", []):
                self._clicks.append(ClickRecord(**click_data))
        except (json.JSONDecodeError, KeyError, TypeError):
            pass  # Start fresh on corrupt data
