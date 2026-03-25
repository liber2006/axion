"""
RSS feed generation module.
Generates RSS 2.0 compatible XML feeds for the blog.
"""

import html
import time
from typing import Optional

from store import Store


class FeedService:
    """Generates RSS 2.0 feeds from published blog posts."""

    def __init__(
        self,
        store: Store,
        site_title: str = "My Blog",
        site_url: str = "https://example.com",
        site_description: str = "A markdown blog",
    ):
        self._store = store
        self.site_title = site_title
        self.site_url = site_url
        self.site_description = site_description

    def generate(self, limit: int = 20, tag: Optional[str] = None) -> str:
        """
        Generate an RSS 2.0 feed XML string.
        Optionally filter by tag.
        """
        if tag:
            posts = self._store.query(
                "posts",
                lambda p: p["status"] == "published" and tag in p.get("tags", []),
            )
        else:
            posts = self._store.query(
                "posts", lambda p: p["status"] == "published"
            )

        posts.sort(key=lambda p: p["created_at"], reverse=True)
        posts = posts[:limit]

        items_xml = "\n".join(self._render_item(post) for post in posts)
        build_date = time.strftime("%a, %d %b %Y %H:%M:%S +0000", time.gmtime())

        return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{_escape(self.site_title)}</title>
    <link>{_escape(self.site_url)}</link>
    <description>{_escape(self.site_description)}</description>
    <lastBuildDate>{build_date}</lastBuildDate>
    <atom:link href="{_escape(self.site_url)}/feed.xml" rel="self" type="application/rss+xml"/>
{items_xml}
  </channel>
</rss>"""

    def _render_item(self, post: dict) -> str:
        url = f"{self.site_url}/posts/{post['slug']}"
        categories = "\n".join(
            f"      <category>{_escape(tag)}</category>"
            for tag in post.get("tags", [])
        )
        pub_date = _format_rss_date(post["created_at"])

        return f"""    <item>
      <title>{_escape(post['title'])}</title>
      <link>{_escape(url)}</link>
      <guid isPermaLink="true">{_escape(url)}</guid>
      <pubDate>{pub_date}</pubDate>
      <description>{_escape(post.get('html', ''))}</description>
{categories}
    </item>"""


def _escape(text: str) -> str:
    return html.escape(text, quote=True)


def _format_rss_date(iso_date: str) -> str:
    """Convert ISO 8601 date to RFC 822 format for RSS."""
    try:
        t = time.strptime(iso_date, "%Y-%m-%dT%H:%M:%SZ")
        return time.strftime("%a, %d %b %Y %H:%M:%S +0000", t)
    except ValueError:
        return iso_date
