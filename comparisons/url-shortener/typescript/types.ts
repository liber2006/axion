/** Core types for the URL shortener service. */

export interface UrlEntry {
  code: string;
  originalUrl: string;
  createdAt: number;
  ttlSeconds: number | null;
  clickCount: number;
  custom: boolean;
}

export interface ClickRecord {
  code: string;
  timestamp: number;
  referrer: string;
  userAgent: string;
  ip: string;
}

export interface ShortenRequest {
  url: string;
  custom_code?: string;
  ttl_seconds?: number;
}

export interface BulkRequest {
  urls: ShortenRequest[];
}

export interface Analytics {
  code: string;
  originalUrl: string;
  totalClicks: number;
  createdAt: number;
  clicksOverTime: TimeBucket[];
  topReferrers: CountEntry[];
  topUserAgents: CountEntry[];
}

export interface TimeBucket {
  bucket: string;
  count: number;
}

export interface CountEntry {
  name: string;
  count: number;
}

export interface Stats {
  totalUrls: number;
  totalClicks: number;
  totalClickRecords: number;
}

export interface RateLimitConfig {
  maxRequests: number;
  windowSeconds: number;
}

export interface ApiError {
  error: string;
  remaining?: number;
}
