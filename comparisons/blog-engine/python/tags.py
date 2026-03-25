"""
Tag management module.
Provides CRUD for tags, tag-post associations, and tag cloud generation.
"""

import secrets
import time
from typing import Optional

from store import Store


class TagService:
    """Manages tags and their associations with posts."""

    def __init__(self, store: Store):
        self._store = store

    def create(self, name: str, description: str = "") -> dict:
        """Create a new tag. Returns existing tag if name already exists."""
        existing = self._store.query(
            "tags", lambda t: t["name"].lower() == name.lower()
        )
        if existing:
            return existing[0]

        tag_id = secrets.token_hex(8)
        tag = {
            "id": tag_id,
            "name": name,
            "slug": name.lower().replace(" ", "-"),
            "description": description,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        self._store.put("tags", tag_id, tag)
        return tag

    def get(self, tag_id: str) -> Optional[dict]:
        return self._store.get("tags", tag_id)

    def get_by_name(self, name: str) -> Optional[dict]:
        results = self._store.query(
            "tags", lambda t: t["name"].lower() == name.lower()
        )
        return results[0] if results else None

    def list_all(self) -> list[dict]:
        tags = self._store.get_all("tags")
        tags.sort(key=lambda t: t["name"].lower())
        return tags

    def update(self, tag_id: str, name: Optional[str] = None, description: Optional[str] = None) -> Optional[dict]:
        tag = self._store.get("tags", tag_id)
        if not tag:
            return None
        if name is not None:
            tag["name"] = name
            tag["slug"] = name.lower().replace(" ", "-")
        if description is not None:
            tag["description"] = description
        self._store.put("tags", tag_id, tag)
        return tag

    def delete(self, tag_id: str) -> bool:
        """Delete a tag and remove it from all posts."""
        tag = self._store.get("tags", tag_id)
        if not tag:
            return False

        # Remove tag from all posts that reference it
        tag_name = tag["name"]
        posts = self._store.query(
            "posts", lambda p: tag_name in p.get("tags", [])
        )
        for post in posts:
            post["tags"] = [t for t in post["tags"] if t != tag_name]
            self._store.put("posts", post["id"], post)

        return self._store.delete("tags", tag_id)

    def tag_cloud(self) -> list[dict]:
        """
        Generate a tag cloud with usage counts.
        Returns tags sorted by count descending.
        """
        published = self._store.query(
            "posts", lambda p: p["status"] == "published"
        )

        counts: dict[str, int] = {}
        for post in published:
            for tag_name in post.get("tags", []):
                counts[tag_name] = counts.get(tag_name, 0) + 1

        all_tags = self._store.get_all("tags")
        cloud = []
        for tag in all_tags:
            count = counts.get(tag["name"], 0)
            cloud.append({**tag, "count": count})

        cloud.sort(key=lambda t: t["count"], reverse=True)
        return cloud
