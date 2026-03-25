/**
 * Blog post management module.
 * Handles creation, editing, deletion, slugification, drafts,
 * pagination, archiving, and related post discovery.
 */

import { randomBytes } from "crypto";
import { Store } from "./store";
import { Post, PostUpdate, PaginatedResult, Archive } from "./types";

/** Convert a title to a URL-friendly slug. */
export function slugify(title: string): string {
  return title
    .toLowerCase()
    .trim()
    .replace(/[^\w\s-]/g, "")
    .replace(/[\s_]+/g, "-")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "");
}

/** Convert markdown to HTML. */
export function renderMarkdown(text: string): string {
  const lines = text.split("\n");
  const htmlParts: string[] = [];
  let inCodeBlock = false;
  let codeLang = "";
  let codeLines: string[] = [];
  let inList: "ul" | "ol" | null = null;
  let listItems: string[] = [];

  function flushList(): void {
    if (inList && listItems.length > 0) {
      const tag = inList;
      const items = listItems.map((item) => `<li>${processInline(item)}</li>`).join("");
      htmlParts.push(`<${tag}>${items}</${tag}>`);
      inList = null;
      listItems = [];
    }
  }

  for (const line of lines) {
    // Fenced code blocks
    if (line.trim().startsWith("```")) {
      if (inCodeBlock) {
        const langAttr = codeLang ? ` class="language-${codeLang}"` : "";
        htmlParts.push(`<pre><code${langAttr}>${codeLines.join("\n")}</code></pre>`);
        codeLines = [];
        inCodeBlock = false;
        codeLang = "";
      } else {
        flushList();
        inCodeBlock = true;
        codeLang = line.trim().slice(3).trim();
      }
      continue;
    }

    if (inCodeBlock) {
      codeLines.push(line);
      continue;
    }

    const stripped = line.trim();

    if (!stripped) {
      flushList();
      continue;
    }

    // Headers
    const headerMatch = stripped.match(/^(#{1,6})\s+(.+)$/);
    if (headerMatch) {
      flushList();
      const level = headerMatch[1].length;
      htmlParts.push(`<h${level}>${processInline(headerMatch[2])}</h${level}>`);
      continue;
    }

    // Unordered list
    const ulMatch = stripped.match(/^[-*+]\s+(.+)$/);
    if (ulMatch) {
      if (inList !== "ul") {
        flushList();
        inList = "ul";
      }
      listItems.push(ulMatch[1]);
      continue;
    }

    // Ordered list
    const olMatch = stripped.match(/^\d+\.\s+(.+)$/);
    if (olMatch) {
      if (inList !== "ol") {
        flushList();
        inList = "ol";
      }
      listItems.push(olMatch[1]);
      continue;
    }

    // Paragraph
    flushList();
    htmlParts.push(`<p>${processInline(stripped)}</p>`);
  }

  flushList();
  return htmlParts.join("\n");
}

/** Process inline markdown: bold, italic, code, links. */
function processInline(text: string): string {
  return text
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/__(.+?)__/g, "<strong>$1</strong>")
    .replace(/\*(.+?)\*/g, "<em>$1</em>")
    .replace(/_(.+?)_/g, "<em>$1</em>")
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2">$1</a>');
}

function generateId(): string {
  return randomBytes(8).toString("hex");
}

function paginate<T>(items: T[], page: number, perPage: number): PaginatedResult<T> {
  const total = items.length;
  const totalPages = Math.max(1, Math.ceil(total / perPage));
  page = Math.max(1, Math.min(page, totalPages));
  const start = (page - 1) * perPage;
  return {
    items: items.slice(start, start + perPage),
    page,
    perPage,
    total,
    totalPages,
  };
}

export class PostService {
  constructor(private store: Store) {}

  create(
    title: string,
    body: string,
    authorId: string,
    tags: string[] = [],
    status: "draft" | "published" = "draft"
  ): Post {
    const postId = generateId();
    const now = new Date().toISOString();
    let slug = slugify(title);

    const existing = this.store.query<Post>("posts", (p) => p.slug === slug);
    if (existing.length > 0) {
      slug = `${slug}-${postId.slice(0, 6)}`;
    }

    const post: Post = {
      id: postId,
      title,
      slug,
      body,
      html: renderMarkdown(body),
      authorId,
      tags,
      status,
      createdAt: now,
      updatedAt: now,
    };

    this.store.put("posts", postId, post);
    return post;
  }

  getById(postId: string): Post | undefined {
    return this.store.get<Post>("posts", postId);
  }

  getBySlug(slug: string): Post | undefined {
    const results = this.store.query<Post>("posts", (p) => p.slug === slug);
    return results[0];
  }

  update(postId: string, fields: PostUpdate): Post | undefined {
    const post = this.store.get<Post>("posts", postId);
    if (!post) return undefined;

    if (fields.title !== undefined) {
      post.title = fields.title;
      post.slug = slugify(fields.title);
    }
    if (fields.body !== undefined) {
      post.body = fields.body;
      post.html = renderMarkdown(fields.body);
    }
    if (fields.tags !== undefined) post.tags = fields.tags;
    if (fields.status !== undefined) post.status = fields.status;

    post.updatedAt = new Date().toISOString();
    this.store.put("posts", postId, post);
    return post;
  }

  delete(postId: string): boolean {
    return this.store.delete("posts", postId);
  }

  listPublished(page = 1, perPage = 10): PaginatedResult<Post> {
    const posts = this.store
      .query<Post>("posts", (p) => p.status === "published")
      .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
    return paginate(posts, page, perPage);
  }

  listDrafts(authorId: string, page = 1, perPage = 10): PaginatedResult<Post> {
    const posts = this.store
      .query<Post>("posts", (p) => p.status === "draft" && p.authorId === authorId)
      .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
    return paginate(posts, page, perPage);
  }

  listByTag(tag: string, page = 1, perPage = 10): PaginatedResult<Post> {
    const posts = this.store
      .query<Post>("posts", (p) => p.status === "published" && p.tags.includes(tag))
      .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
    return paginate(posts, page, perPage);
  }

  archive(): Archive {
    const posts = this.store.query<Post>("posts", (p) => p.status === "published");
    const archive: Archive = {};

    for (const post of posts) {
      const [year, month] = post.createdAt.slice(0, 10).split("-");
      if (!archive[year]) archive[year] = {};
      if (!archive[year][month]) archive[year][month] = [];
      archive[year][month].push(post);
    }

    for (const year of Object.keys(archive)) {
      for (const month of Object.keys(archive[year])) {
        archive[year][month].sort((a, b) => b.createdAt.localeCompare(a.createdAt));
      }
    }

    return archive;
  }

  related(postId: string, limit = 5): Post[] {
    const post = this.store.get<Post>("posts", postId);
    if (!post || post.tags.length === 0) return [];

    const postTags = new Set(post.tags);
    const candidates = this.store.query<Post>(
      "posts",
      (p) => p.id !== postId && p.status === "published" && p.tags.some((t) => postTags.has(t))
    );

    candidates.sort((a, b) => {
      const aShared = a.tags.filter((t) => postTags.has(t)).length;
      const bShared = b.tags.filter((t) => postTags.has(t)).length;
      return bShared - aShared;
    });

    return candidates.slice(0, limit);
  }
}
