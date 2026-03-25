/** Data storage: in-memory store with JSON file persistence. */

import { readFileSync, writeFileSync, existsSync, mkdirSync } from "fs";
import { dirname } from "path";
import type { UrlEntry, ClickRecord, Stats, ShortenRequest } from "./types";
import { generateCode, isExpired } from "./shortener";

export class Store {
  private urls: Map<string, UrlEntry> = new Map();
  private clicks: ClickRecord[] = [];
  private persistPath: string | null;

  constructor(persistPath: string | null = null) {
    this.persistPath = persistPath;
    if (persistPath && existsSync(persistPath)) {
      this.load();
    }
  }

  /** Create a short URL entry. Returns null if custom code is taken. */
  create(
    originalUrl: string,
    customCode: string | null = null,
    ttlSeconds: number | null = null,
  ): UrlEntry | null {
    if (customCode) {
      if (this.urls.has(customCode)) return null;
      const entry: UrlEntry = {
        code: customCode,
        originalUrl,
        createdAt: Date.now() / 1000,
        ttlSeconds,
        clickCount: 0,
        custom: true,
      };
      this.urls.set(customCode, entry);
      this.persist();
      return entry;
    }

    const code = this.generateUniqueCode();
    const entry: UrlEntry = {
      code,
      originalUrl,
      createdAt: Date.now() / 1000,
      ttlSeconds,
      clickCount: 0,
      custom: false,
    };
    this.urls.set(code, entry);
    this.persist();
    return entry;
  }

  /** Look up a URL by short code. Returns null if not found or expired. */
  get(code: string): UrlEntry | null {
    const entry = this.urls.get(code);
    if (!entry) return null;
    if (isExpired(entry.createdAt, entry.ttlSeconds)) {
      this.urls.delete(code);
      this.persist();
      return null;
    }
    return entry;
  }

  /** Increment click counter for a code. */
  incrementClicks(code: string): void {
    const entry = this.urls.get(code);
    if (entry) {
      entry.clickCount++;
      this.persist();
    }
  }

  /** Delete a URL entry. Returns true if it existed. */
  delete(code: string): boolean {
    if (this.urls.has(code)) {
      this.urls.delete(code);
      this.persist();
      return true;
    }
    return false;
  }

  /** Return all non-expired entries. */
  listAll(): UrlEntry[] {
    this.cleanupExpired();
    return Array.from(this.urls.values());
  }

  /** Create multiple short URLs at once. */
  bulkCreate(items: ShortenRequest[]): (UrlEntry | { error: string; url: string })[] {
    return items.map((item) => {
      const entry = this.create(item.url, item.custom_code ?? null, item.ttl_seconds ?? null);
      if (entry === null) {
        return { error: `Code '${item.custom_code}' is already taken`, url: item.url };
      }
      return entry;
    });
  }

  /** Record a click event. */
  recordClick(code: string, referrer: string = "", userAgent: string = "", ip: string = ""): void {
    this.incrementClicks(code);
    this.clicks.push({
      code,
      timestamp: Date.now() / 1000,
      referrer,
      userAgent,
      ip,
    });
  }

  /** Get all click records for a given code. */
  getClicks(code: string): ClickRecord[] {
    return this.clicks.filter((c) => c.code === code);
  }

  /** Return global stats. */
  stats(): Stats {
    this.cleanupExpired();
    let totalClicks = 0;
    for (const entry of this.urls.values()) {
      totalClicks += entry.clickCount;
    }
    return {
      totalUrls: this.urls.size,
      totalClicks,
      totalClickRecords: this.clicks.length,
    };
  }

  // --- Internal ---

  private generateUniqueCode(): string {
    for (let i = 0; i < 100; i++) {
      const code = generateCode();
      if (!this.urls.has(code)) return code;
    }
    throw new Error("Failed to generate unique code after 100 attempts");
  }

  private cleanupExpired(): void {
    let changed = false;
    for (const [code, entry] of this.urls) {
      if (isExpired(entry.createdAt, entry.ttlSeconds)) {
        this.urls.delete(code);
        changed = true;
      }
    }
    if (changed) this.persist();
  }

  private persist(): void {
    if (!this.persistPath) return;
    const data = {
      urls: Object.fromEntries(this.urls),
      clicks: this.clicks,
    };
    const dir = dirname(this.persistPath);
    mkdirSync(dir, { recursive: true });
    writeFileSync(this.persistPath, JSON.stringify(data, null, 2));
  }

  private load(): void {
    try {
      const raw = readFileSync(this.persistPath!, "utf-8");
      const data = JSON.parse(raw);
      if (data.urls) {
        for (const [code, entry] of Object.entries(data.urls)) {
          this.urls.set(code, entry as UrlEntry);
        }
      }
      if (Array.isArray(data.clicks)) {
        this.clicks = data.clicks;
      }
    } catch {
      // Start fresh on corrupt data
    }
  }
}
