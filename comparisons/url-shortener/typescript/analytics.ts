/** Click tracking and analytics computation. */

import type { ClickRecord, Analytics, TimeBucket, CountEntry } from "./types";
import { Store } from "./store";

/** Aggregate clicks into time buckets. */
export function clicksOverTime(clicks: ClickRecord[], bucket: string = "hour"): TimeBucket[] {
  const buckets = new Map<string, number>();

  for (const click of clicks) {
    const dt = new Date(click.timestamp * 1000);
    const key = formatBucket(dt, bucket);
    buckets.set(key, (buckets.get(key) ?? 0) + 1);
  }

  return Array.from(buckets.entries())
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([bucket, count]) => ({ bucket, count }));
}

/** Return the most common referrers. */
export function topReferrers(clicks: ClickRecord[], limit: number = 10): CountEntry[] {
  return topBy(clicks, (c) => c.referrer || "(direct)", limit);
}

/** Return the most common user agents. */
export function topUserAgents(clicks: ClickRecord[], limit: number = 10): CountEntry[] {
  return topBy(clicks, (c) => c.userAgent || "(unknown)", limit);
}

/** Compute full analytics for a short code. Returns null if code doesn't exist. */
export function getAnalytics(
  store: Store,
  code: string,
  bucket: string = "hour",
): Analytics | null {
  const entry = store.get(code);
  if (!entry) return null;

  const clicks = store.getClicks(code);

  return {
    code,
    originalUrl: entry.originalUrl,
    totalClicks: entry.clickCount,
    createdAt: entry.createdAt,
    clicksOverTime: clicksOverTime(clicks, bucket),
    topReferrers: topReferrers(clicks),
    topUserAgents: topUserAgents(clicks),
  };
}

// --- Helpers ---

function formatBucket(date: Date, bucket: string): string {
  const y = date.getUTCFullYear();
  const m = String(date.getUTCMonth() + 1).padStart(2, "0");
  const d = String(date.getUTCDate()).padStart(2, "0");
  const h = String(date.getUTCHours()).padStart(2, "0");
  const min = String(date.getUTCMinutes()).padStart(2, "0");

  switch (bucket) {
    case "minute":
      return `${y}-${m}-${d} ${h}:${min}`;
    case "day":
      return `${y}-${m}-${d}`;
    default: // hour
      return `${y}-${m}-${d} ${h}:00`;
  }
}

function topBy(clicks: ClickRecord[], keyFn: (c: ClickRecord) => string, limit: number): CountEntry[] {
  const counts = new Map<string, number>();
  for (const click of clicks) {
    const key = keyFn(click);
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }

  return Array.from(counts.entries())
    .sort(([, a], [, b]) => b - a)
    .slice(0, limit)
    .map(([name, count]) => ({ name, count }));
}
