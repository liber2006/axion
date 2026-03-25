"""
Comment system module.
Supports CRUD operations and nested (threaded) replies.
"""

import secrets
import time
from typing import Optional

from store import Store


class CommentService:
    """Manages comments with support for nested replies."""

    def __init__(self, store: Store):
        self._store = store

    def create(
        self,
        post_id: str,
        author_id: str,
        body: str,
        parent_id: Optional[str] = None,
    ) -> dict:
        """
        Create a comment on a post. If parent_id is provided, the comment
        becomes a reply to the specified parent comment.
        """
        # Verify post exists
        post = self._store.get("posts", post_id)
        if not post:
            raise ValueError(f"Post '{post_id}' not found")

        # Verify parent comment exists if specified
        if parent_id:
            parent = self._store.get("comments", parent_id)
            if not parent:
                raise ValueError(f"Parent comment '{parent_id}' not found")
            if parent["post_id"] != post_id:
                raise ValueError("Parent comment belongs to a different post")

        comment_id = secrets.token_hex(8)
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

        comment = {
            "id": comment_id,
            "post_id": post_id,
            "author_id": author_id,
            "body": body,
            "parent_id": parent_id,
            "created_at": now,
            "updated_at": now,
        }
        self._store.put("comments", comment_id, comment)
        return comment

    def get(self, comment_id: str) -> Optional[dict]:
        return self._store.get("comments", comment_id)

    def update(self, comment_id: str, body: str) -> Optional[dict]:
        comment = self._store.get("comments", comment_id)
        if not comment:
            return None
        comment["body"] = body
        comment["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self._store.put("comments", comment_id, comment)
        return comment

    def delete(self, comment_id: str) -> bool:
        """Delete a comment and all its nested replies."""
        comment = self._store.get("comments", comment_id)
        if not comment:
            return False

        # Recursively delete child comments
        children = self._store.query(
            "comments", lambda c: c.get("parent_id") == comment_id
        )
        for child in children:
            self.delete(child["id"])

        return self._store.delete("comments", comment_id)

    def list_for_post(self, post_id: str) -> list[dict]:
        """
        Return all comments for a post as a nested tree.
        Each comment has a 'replies' list containing child comments.
        """
        all_comments = self._store.query(
            "comments", lambda c: c["post_id"] == post_id
        )
        all_comments.sort(key=lambda c: c["created_at"])

        by_id: dict[str, dict] = {}
        for comment in all_comments:
            comment_with_replies = {**comment, "replies": []}
            by_id[comment["id"]] = comment_with_replies

        roots: list[dict] = []
        for comment in all_comments:
            node = by_id[comment["id"]]
            parent_id = comment.get("parent_id")
            if parent_id and parent_id in by_id:
                by_id[parent_id]["replies"].append(node)
            else:
                roots.append(node)

        return roots

    def count_for_post(self, post_id: str) -> int:
        comments = self._store.query(
            "comments", lambda c: c["post_id"] == post_id
        )
        return len(comments)
