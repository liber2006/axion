"""
Markdown Blog Engine - Python Implementation

A complete blog engine with markdown rendering, tag management,
full-text search, comments, RSS feeds, and token-based auth.

Usage:
    from main import BlogEngine

    engine = BlogEngine()
    user = engine.auth.register("alice", "password123", "Alice")
    token = engine.auth.login("alice", "password123")
    post = engine.posts.create("Hello World", "# Hi\nThis is my first post.", user["id"], tags=["intro"], status="published")
    results = engine.search.search("hello")
    feed = engine.feed.generate()
"""

from store import Store
from auth import AuthService
from posts import PostService
from tags import TagService
from search import SearchService
from comments import CommentService
from feed import FeedService
from typing import Optional


class BlogEngine:
    """
    Main entry point for the blog engine.
    Composes all services with a shared store.
    """

    def __init__(
        self,
        data_dir: Optional[str] = None,
        site_title: str = "My Blog",
        site_url: str = "https://example.com",
        site_description: str = "A markdown blog",
    ):
        self.store = Store(data_dir)
        self.auth = AuthService(self.store)
        self.posts = PostService(self.store)
        self.tags = TagService(self.store)
        self.search = SearchService(self.store)
        self.comments = CommentService(self.store)
        self.feed = FeedService(self.store, site_title, site_url, site_description)


def main():
    """Demo showing core functionality."""
    engine = BlogEngine()

    # Register and login
    user = engine.auth.register("alice", "secret123", "Alice Johnson")
    token = engine.auth.login("alice", "secret123")
    current_user = engine.auth.validate_token(token)
    print(f"Logged in as: {current_user['display_name']}")

    # Create tags
    engine.tags.create("python", "Python programming language")
    engine.tags.create("tutorial", "Step-by-step guides")
    engine.tags.create("web", "Web development")

    # Create posts
    post1 = engine.posts.create(
        title="Getting Started with Python",
        body="# Getting Started\n\nPython is a **great** language.\n\n## Features\n\n- Easy to learn\n- Versatile\n- Great community\n\n```python\nprint('Hello, World!')\n```\n\nVisit [python.org](https://python.org) for more.",
        author_id=user["id"],
        tags=["python", "tutorial"],
        status="published",
    )

    post2 = engine.posts.create(
        title="Web Development Basics",
        body="# Web Dev\n\nLearn the *fundamentals* of web development.\n\n1. HTML\n2. CSS\n3. JavaScript",
        author_id=user["id"],
        tags=["web", "tutorial"],
        status="published",
    )

    post3 = engine.posts.create(
        title="My Draft Post",
        body="This is not ready yet.",
        author_id=user["id"],
        status="draft",
    )

    print(f"\nCreated post: {post1['title']} (slug: {post1['slug']})")
    print(f"HTML preview: {post1['html'][:100]}...")

    # Comments
    comment = engine.comments.create(post1["id"], user["id"], "Great article!")
    reply = engine.comments.create(
        post1["id"], user["id"], "Thanks!", parent_id=comment["id"]
    )
    tree = engine.comments.list_for_post(post1["id"])
    print(f"\nComments on post: {len(tree)} top-level, {len(tree[0]['replies'])} replies")

    # Search
    results = engine.search.search("python")
    print(f"\nSearch 'python': {results['total']} result(s)")

    # Tag cloud
    cloud = engine.tags.tag_cloud()
    print(f"\nTag cloud: {[(t['name'], t['count']) for t in cloud]}")

    # Pagination
    page = engine.posts.list_published(page=1, per_page=2)
    print(f"\nPublished: {page['total']} posts, page {page['page']}/{page['total_pages']}")

    # Related posts
    related = engine.posts.related(post1["id"])
    print(f"Related to '{post1['title']}': {[p['title'] for p in related]}")

    # Archive
    archive = engine.posts.archive()
    print(f"\nArchive: {dict(archive)}")

    # RSS
    rss = engine.feed.generate(limit=10)
    print(f"\nRSS feed length: {len(rss)} chars")
    print(rss[:200] + "...")

    # Drafts
    drafts = engine.posts.list_drafts(user["id"])
    print(f"\nDrafts: {[d['title'] for d in drafts['items']]}")

    # Logout
    engine.auth.logout(token)
    print("\nLogged out successfully.")


if __name__ == "__main__":
    main()
