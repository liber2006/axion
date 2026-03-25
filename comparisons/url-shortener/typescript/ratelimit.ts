/** Per-IP rate limiting using a sliding window counter. */

import type { RateLimitConfig } from "./types";

interface WindowEntry {
  timestamps: number[];
}

export class RateLimiter {
  private config: RateLimitConfig;
  private windows: Map<string, WindowEntry> = new Map();

  constructor(config?: Partial<RateLimitConfig>) {
    this.config = {
      maxRequests: config?.maxRequests ?? 60,
      windowSeconds: config?.windowSeconds ?? 60,
    };
  }

  /** Check if a request from the given IP is allowed. */
  isAllowed(ip: string): boolean {
    const now = Date.now() / 1000;
    const cutoff = now - this.config.windowSeconds;

    let entry = this.windows.get(ip);
    if (!entry) {
      entry = { timestamps: [] };
      this.windows.set(ip, entry);
    }

    entry.timestamps = entry.timestamps.filter((t) => t > cutoff);

    if (entry.timestamps.length >= this.config.maxRequests) {
      return false;
    }

    entry.timestamps.push(now);
    return true;
  }

  /** Return how many requests remain in the current window. */
  remaining(ip: string): number {
    const now = Date.now() / 1000;
    const cutoff = now - this.config.windowSeconds;

    const entry = this.windows.get(ip);
    if (!entry) return this.config.maxRequests;

    const count = entry.timestamps.filter((t) => t > cutoff).length;
    return Math.max(0, this.config.maxRequests - count);
  }

  /** Reset the rate limit window for an IP. */
  reset(ip: string): void {
    this.windows.delete(ip);
  }

  /** Remove stale entries. Returns number of entries cleaned. */
  cleanup(): number {
    const now = Date.now() / 1000;
    const cutoff = now - this.config.windowSeconds;
    let removed = 0;

    for (const [ip, entry] of this.windows) {
      if (!entry.timestamps.some((t) => t > cutoff)) {
        this.windows.delete(ip);
        removed++;
      }
    }

    return removed;
  }
}
