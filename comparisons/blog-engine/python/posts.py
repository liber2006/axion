"""
Blog post management module.
Handles creation, editing, deletion, slugification, drafts, pagination,
archiving, and related post discovery.
"""

import re
import time
import secrets
from typing import Optional
from collections import defaultdict

from store import Store


def slugify(title: str) -> str:
    """Convert a title to a URL-friendly slug."""
    slug = title.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-+", "-", slug)
    return slug.strip("-")


def render_markdown(text: str) -> str:
    """
    Convert markdown to HTML. Supports:
    - Headers (h1-h6)
    - Bold, italic
    - Links
    - Fenced code blocks
    - Inline code
    - Unordered and ordered lists
    - Paragraphs
    """
    lines = text.split("\n")
    html_parts: list[str] = []
    in_code_block = False
    code_lang = ""
    code_lines: list[str] = []
    in_list: Optional[str] = None  # "ul" or "ol"
    list_items: list[str] = []

    def flush_list():
        nonlocal in_list, list_items
        if in_list and list_items:
            tag = in_list
            items = "".join(f"<li>{_inline(item)}</li>" for item in list_items)
            html_parts.append(f"<{tag}>{items}</{tag}>")
            in_list = None
            list_items = []

    def _inline(text: str) -> str:
        """Process inline markdown elements."""
        # Inline code
        text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
        # Bold
        text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
        text = re.sub(r"__(.+?)__", r"<strong>\1</strong>", text)
        # Italic
        text = re.sub(r"\*(.+?)\*", r"<em>\1</em>", text)
        text = re.sub(r"_(.+?)_", r"<em>\1</em>", text)
        # Links
        text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
        return text

    for line in lines:
        # Fenced code blocks
        if line.strip().startswith("```"):
            if in_code_block:
                lang_attr = f' class="language-{code_lang}"' if code_lang else ""
                code_content = "\n".join(code_lines)
                html_parts.append(f"<pre><code{lang_attr}>{code_content}</code></pre>")
                code_lines = []
                in_code_block = False
                code_lang = ""
            else:
                flush_list()
                in_code_block = True
                code_lang = line.strip()[3:].strip()
            continue

        if in_code_block:
            code_lines.append(line)
            continue

        stripped = line.strip()

        # Empty line breaks lists and paragraphs
        if not stripped:
            flush_list()
            continue

        # Headers
        header_match = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if header_match:
            flush_list()
            level = len(header_match.group(1))
            content = _inline(header_match.group(2))
            html_parts.append(f"<h{level}>{content}</h{level}>")
            continue

        # Unordered list
        ul_match = re.match(r"^[-*+]\s+(.+)$", stripped)
        if ul_match:
            if in_list != "ul":
                flush_list()
                in_list = "ul"
            list_items.append(ul_match.group(1))
            continue

        # Ordered list
        ol_match = re.match(r"^\d+\.\s+(.+)$", stripped)
        if ol_match:
            if in_list != "ol":
                flush_list()
                in_list = "ol"
            list_items.append(ol_match.group(1))
            continue

        # Regular paragraph
        flush_list()
        html_parts.append(f"<p>{_inline(stripped)}</p>")

    flush_list()
    return "\n".join(html_parts)


class PostService:
    """Manages blog posts with full CRUD, pagination, and archiving."""

    def __init__(self, store: Store):
        self._store = store

    def create(
        self,
        title: str,
        body: str,
        author_id: str,
        tags: Optional[list[str]] = None,
        status: str = "draft",
    ) -> dict:
        """Create a new blog post."""
        post_id = secrets.token_hex(8)
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        slug = slugify(title)

        # Ensure slug uniqueness
        existing = self._store.query("posts", lambda p: p["slug"] == slug)
        if existing:
            slug = f"{slug}-{post_id[:6]}"

        post = {
            "id": post_id,
            "title": title,
            "slug": slug,
            "body": body,
            "html": render_markdown(body),
            "author_id": author_id,
            "tags": tags or [],
            "status": status,
            "created_at": now,
            "updated_at": now,
        }
        self._store.put("posts", post_id, post)
        return post

    def get_by_id(self, post_id: str) -> Optional[dict]:
        return self._store.get("posts", post_id)

    def get_by_slug(self, slug: str) -> Optional[dict]:
        results = self._store.query("posts", lambda p: p["slug"] == slug)
        return results[0] if results else None

    def update(self, post_id: str, **fields) -> Optional[dict]:
        """Update a post. Allowed fields: title, body, tags, status."""
        post = self._store.get("posts", post_id)
        if not post:
            return None

        allowed = {"title", "body", "tags", "status"}
        for key, value in fields.items():
            if key in allowed:
                post[key] = value

        if "title" in fields:
            post["slug"] = slugify(fields["title"])
        if "body" in fields:
            post["html"] = render_markdown(fields["body"])

        post["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self._store.put("posts", post_id, post)
        return post

    def delete(self, post_id: str) -> bool:
        return self._store.delete("posts", post_id)

    def list_published(
        self, page: int = 1, per_page: int = 10
    ) -> dict:
        """Return paginated published posts, newest first."""
        posts = self._store.query("posts", lambda p: p["status"] == "published")
        posts.sort(key=lambda p: p["created_at"], reverse=True)
        return self._paginate(posts, page, per_page)

    def list_drafts(self, author_id: str, page: int = 1, per_page: int = 10) -> dict:
        """Return paginated drafts for a given author."""
        posts = self._store.query(
            "posts",
            lambda p: p["status"] == "draft" and p["author_id"] == author_id,
        )
        posts.sort(key=lambda p: p["created_at"], reverse=True)
        return self._paginate(posts, page, per_page)

    def list_by_tag(self, tag: str, page: int = 1, per_page: int = 10) -> dict:
        """Return paginated published posts with a given tag."""
        posts = self._store.query(
            "posts",
            lambda p: p["status"] == "published" and tag in p.get("tags", []),
        )
        posts.sort(key=lambda p: p["created_at"], reverse=True)
        return self._paginate(posts, page, per_page)

    def archive(self) -> dict[str, dict[str, list[dict]]]:
        """
        Return published posts grouped by year and month.
        Structure: { "2024": { "01": [...], "03": [...] }, ... }
        """
        posts = self._store.query("posts", lambda p: p["status"] == "published")
        archive: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
        for post in posts:
            dt = post["created_at"][:10]  # "YYYY-MM-DD"
            year, month, _ = dt.split("-")
            archive[year][month].append(post)

        # Sort within each month
        for year in archive:
            for month in archive[year]:
                archive[year][month].sort(key=lambda p: p["created_at"], reverse=True)

        return dict(archive)

    def related(self, post_id: str, limit: int = 5) -> list[dict]:
        """Find related published posts by shared tag count."""
        post = self._store.get("posts", post_id)
        if not post:
            return []

        post_tags = set(post.get("tags", []))
        if not post_tags:
            return []

        candidates = self._store.query(
            "posts",
            lambda p: p["id"] != post_id
            and p["status"] == "published"
            and bool(set(p.get("tags", [])) & post_tags),
        )
        candidates.sort(
            key=lambda p: len(set(p.get("tags", [])) & post_tags), reverse=True
        )
        return candidates[:limit]

    def _paginate(self, items: list[dict], page: int, per_page: int) -> dict:
        total = len(items)
        total_pages = max(1, (total + per_page - 1) // per_page)
        page = max(1, min(page, total_pages))
        start = (page - 1) * per_page
        return {
            "items": items[start : start + per_page],
            "page": page,
            "per_page": per_page,
            "total": total,
            "total_pages": total_pages,
        }
