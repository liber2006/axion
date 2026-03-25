/**
 * Tag management module.
 * Provides CRUD for tags, tag-post associations, and tag cloud generation.
 */

import { randomBytes } from "crypto";
import { Store } from "./store";
import { Tag, TagCloudEntry, Post } from "./types";

export class TagService {
  constructor(private store: Store) {}

  create(name: string, description = ""): Tag {
    const existing = this.store.query<Tag>(
      "tags",
      (t) => t.name.toLowerCase() === name.toLowerCase()
    );
    if (existing.length > 0) return existing[0];

    const tagId = randomBytes(8).toString("hex");
    const tag: Tag = {
      id: tagId,
      name,
      slug: name.toLowerCase().replace(/\s+/g, "-"),
      description,
      createdAt: new Date().toISOString(),
    };
    this.store.put("tags", tagId, tag);
    return tag;
  }

  get(tagId: string): Tag | undefined {
    return this.store.get<Tag>("tags", tagId);
  }

  getByName(name: string): Tag | undefined {
    const results = this.store.query<Tag>(
      "tags",
      (t) => t.name.toLowerCase() === name.toLowerCase()
    );
    return results[0];
  }

  listAll(): Tag[] {
    return this.store
      .getAll<Tag>("tags")
      .sort((a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase()));
  }

  update(tagId: string, fields: { name?: string; description?: string }): Tag | undefined {
    const tag = this.store.get<Tag>("tags", tagId);
    if (!tag) return undefined;

    if (fields.name !== undefined) {
      tag.name = fields.name;
      tag.slug = fields.name.toLowerCase().replace(/\s+/g, "-");
    }
    if (fields.description !== undefined) {
      tag.description = fields.description;
    }
    this.store.put("tags", tagId, tag);
    return tag;
  }

  delete(tagId: string): boolean {
    const tag = this.store.get<Tag>("tags", tagId);
    if (!tag) return false;

    // Remove tag from all posts
    const posts = this.store.query<Post>("posts", (p) => p.tags.includes(tag.name));
    for (const post of posts) {
      post.tags = post.tags.filter((t) => t !== tag.name);
      this.store.put("posts", post.id, post);
    }

    return this.store.delete("tags", tagId);
  }

  tagCloud(): TagCloudEntry[] {
    const published = this.store.query<Post>("posts", (p) => p.status === "published");

    const counts = new Map<string, number>();
    for (const post of published) {
      for (const tagName of post.tags) {
        counts.set(tagName, (counts.get(tagName) ?? 0) + 1);
      }
    }

    const allTags = this.store.getAll<Tag>("tags");
    return allTags
      .map((tag) => ({ ...tag, count: counts.get(tag.name) ?? 0 }))
      .sort((a, b) => b.count - a.count);
  }
}
