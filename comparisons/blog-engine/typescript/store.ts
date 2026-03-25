/**
 * In-memory data store with optional JSON file persistence.
 * Provides typed CRUD operations for all collections.
 */

import { readFileSync, writeFileSync, mkdirSync, existsSync } from "fs";
import { join } from "path";

type Collection = "posts" | "tags" | "comments" | "users";

export class Store {
  private data: Record<Collection, Record<string, any>> = {
    posts: {},
    tags: {},
    comments: {},
    users: {},
  };
  private dataDir: string | null;

  constructor(dataDir?: string) {
    this.dataDir = dataDir ?? null;
    if (this.dataDir) {
      mkdirSync(this.dataDir, { recursive: true });
      this.load();
    }
  }

  private load(): void {
    if (!this.dataDir) return;
    for (const collection of Object.keys(this.data) as Collection[]) {
      const path = join(this.dataDir, `${collection}.json`);
      if (existsSync(path)) {
        this.data[collection] = JSON.parse(readFileSync(path, "utf-8"));
      }
    }
  }

  private persist(collection: Collection): void {
    if (!this.dataDir) return;
    const path = join(this.dataDir, `${collection}.json`);
    writeFileSync(path, JSON.stringify(this.data[collection], null, 2));
  }

  get<T>(collection: Collection, id: string): T | undefined {
    return this.data[collection]?.[id] as T | undefined;
  }

  getAll<T>(collection: Collection): T[] {
    return Object.values(this.data[collection] ?? {}) as T[];
  }

  put<T extends Record<string, any>>(collection: Collection, id: string, item: T): T {
    this.data[collection][id] = item;
    this.persist(collection);
    return item;
  }

  delete(collection: Collection, id: string): boolean {
    if (this.data[collection]?.[id]) {
      delete this.data[collection][id];
      this.persist(collection);
      return true;
    }
    return false;
  }

  query<T>(collection: Collection, predicate: (item: T) => boolean): T[] {
    return (Object.values(this.data[collection] ?? {}) as T[]).filter(predicate);
  }

  count(collection: Collection): number {
    return Object.keys(this.data[collection] ?? {}).length;
  }
}
