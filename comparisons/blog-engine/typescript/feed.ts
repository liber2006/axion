/**
 * RSS feed generation module.
 * Generates RSS 2.0 compatible XML feeds for the blog.
 */

import { Store } from "./store";
import { Post } from "./types";

function escapeXml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

function formatRssDate(isoDate: string): string {
  const d = new Date(isoDate);
  return d.toUTCString();
}

export class FeedService {
  constructor(
    private store: Store,
    public siteTitle = "My Blog",
    public siteUrl = "https://example.com",
    public siteDescription = "A markdown blog"
  ) {}

  generate(limit = 20, tag?: string): string {
    let posts: Post[];
    if (tag) {
      posts = this.store.query<Post>(
        "posts",
        (p) => p.status === "published" && p.tags.includes(tag)
      );
    } else {
      posts = this.store.query<Post>("posts", (p) => p.status === "published");
    }

    posts.sort((a, b) => b.createdAt.localeCompare(a.createdAt));
    posts = posts.slice(0, limit);

    const items = posts.map((post) => this.renderItem(post)).join("\n");
    const buildDate = new Date().toUTCString();

    return `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>${escapeXml(this.siteTitle)}</title>
    <link>${escapeXml(this.siteUrl)}</link>
    <description>${escapeXml(this.siteDescription)}</description>
    <lastBuildDate>${buildDate}</lastBuildDate>
    <atom:link href="${escapeXml(this.siteUrl)}/feed.xml" rel="self" type="application/rss+xml"/>
${items}
  </channel>
</rss>`;
  }

  private renderItem(post: Post): string {
    const url = `${this.siteUrl}/posts/${post.slug}`;
    const categories = post.tags
      .map((tag) => `      <category>${escapeXml(tag)}</category>`)
      .join("\n");

    return `    <item>
      <title>${escapeXml(post.title)}</title>
      <link>${escapeXml(url)}</link>
      <guid isPermaLink="true">${escapeXml(url)}</guid>
      <pubDate>${formatRssDate(post.createdAt)}</pubDate>
      <description>${escapeXml(post.html)}</description>
${categories}
    </item>`;
  }
}
