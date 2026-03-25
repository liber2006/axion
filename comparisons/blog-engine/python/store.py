"""
In-memory data store for the blog engine.
Provides thread-safe CRUD operations with JSON persistence.
"""

import json
import threading
from pathlib import Path
from typing import Any, Optional
from datetime import datetime


class Store:
    """Thread-safe in-memory store with optional JSON file persistence."""

    def __init__(self, data_dir: Optional[str] = None):
        self._lock = threading.RLock()
        self._data: dict[str, dict[str, Any]] = {
            "posts": {},
            "tags": {},
            "comments": {},
            "users": {},
        }
        self._data_dir = Path(data_dir) if data_dir else None
        if self._data_dir:
            self._data_dir.mkdir(parents=True, exist_ok=True)
            self._load()

    def _load(self) -> None:
        """Load all collections from disk."""
        if not self._data_dir:
            return
        for collection in self._data:
            path = self._data_dir / f"{collection}.json"
            if path.exists():
                with open(path, "r") as f:
                    self._data[collection] = json.load(f)

    def _persist(self, collection: str) -> None:
        """Persist a single collection to disk."""
        if not self._data_dir:
            return
        path = self._data_dir / f"{collection}.json"
        with open(path, "w") as f:
            json.dump(self._data[collection], f, indent=2, default=str)

    def get(self, collection: str, id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            return self._data.get(collection, {}).get(id)

    def get_all(self, collection: str) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._data.get(collection, {}).values())

    def put(self, collection: str, id: str, item: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            if collection not in self._data:
                self._data[collection] = {}
            self._data[collection][id] = item
            self._persist(collection)
            return item

    def delete(self, collection: str, id: str) -> bool:
        with self._lock:
            if collection in self._data and id in self._data[collection]:
                del self._data[collection][id]
                self._persist(collection)
                return True
            return False

    def query(
        self, collection: str, predicate: Any
    ) -> list[dict[str, Any]]:
        """Return all items in a collection matching a predicate function."""
        with self._lock:
            return [
                item
                for item in self._data.get(collection, {}).values()
                if predicate(item)
            ]

    def count(self, collection: str) -> int:
        with self._lock:
            return len(self._data.get(collection, {}))
