/**
 * Full-text search module.
 * Provides simple but effective text search across posts.
 */

import { Store } from "./store";
import { Post, PaginatedResult } from "./types";

export class SearchService {
  constructor(private store: Store) {}

  search(query: string, page = 1, perPage = 10): PaginatedResult<Post> {
    const empty: PaginatedResult<Post> = {
      items: [],
      page: 1,
      perPage,
      total: 0,
      totalPages: 0,
    };

    const trimmed = query.trim();
    if (!trimmed) return empty;

    const terms = trimmed.toLowerCase().split(/\s+/).filter(Boolean);
    const published = this.store.query<Post>("posts", (p) => p.status === "published");

    const scored: Array<[number, Post]> = [];
    for (const post of published) {
      const score = this.score(post, terms);
      if (score > 0) {
        scored.push([score, post]);
      }
    }

    scored.sort((a, b) => b[0] - a[0]);
    const results = scored.map(([, post]) => post);

    const total = results.length;
    const totalPages = Math.max(1, Math.ceil(total / perPage));
    page = Math.max(1, Math.min(page, totalPages));
    const start = (page - 1) * perPage;

    return {
      items: results.slice(start, start + perPage),
      page,
      perPage,
      total,
      totalPages,
    };
  }

  private score(post: Post, terms: string[]): number {
    const title = post.title.toLowerCase();
    const body = post.body.toLowerCase();
    const tags = post.tags.join(" ").toLowerCase();

    let score = 0;
    for (const term of terms) {
      const escaped = term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      const re = new RegExp(escaped, "g");
      score += (title.match(re)?.length ?? 0) * 3;
      score += (tags.match(re)?.length ?? 0) * 2;
      score += (body.match(re)?.length ?? 0) * 1;
    }
    return score;
  }
}
