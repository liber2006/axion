"""
Full-text search module.
Provides simple but effective text search across posts.
"""

import re
from store import Store


class SearchService:
    """Full-text search across published blog posts."""

    def __init__(self, store: Store):
        self._store = store

    def search(
        self,
        query: str,
        page: int = 1,
        per_page: int = 10,
    ) -> dict:
        """
        Search published posts by title, body, and tags.
        Returns results ranked by relevance (number of term matches).
        """
        if not query.strip():
            return {"items": [], "page": 1, "per_page": per_page, "total": 0, "total_pages": 0}

        terms = [t.lower() for t in query.strip().split() if t]
        published = self._store.query(
            "posts", lambda p: p["status"] == "published"
        )

        scored: list[tuple[float, dict]] = []
        for post in published:
            score = self._score(post, terms)
            if score > 0:
                scored.append((score, post))

        scored.sort(key=lambda x: x[0], reverse=True)
        results = [item for _, item in scored]

        total = len(results)
        total_pages = max(1, (total + per_page - 1) // per_page)
        page = max(1, min(page, total_pages))
        start = (page - 1) * per_page

        return {
            "items": results[start : start + per_page],
            "page": page,
            "per_page": per_page,
            "total": total,
            "total_pages": total_pages,
        }

    def _score(self, post: dict, terms: list[str]) -> float:
        """
        Score a post against search terms.
        Title matches are weighted 3x, tag matches 2x, body matches 1x.
        """
        title = post.get("title", "").lower()
        body = post.get("body", "").lower()
        tags = " ".join(post.get("tags", [])).lower()

        score = 0.0
        for term in terms:
            # Title matches weighted heavily
            title_count = len(re.findall(re.escape(term), title))
            score += title_count * 3.0

            # Tag matches weighted moderately
            tag_count = len(re.findall(re.escape(term), tags))
            score += tag_count * 2.0

            # Body matches
            body_count = len(re.findall(re.escape(term), body))
            score += body_count * 1.0

        return score
