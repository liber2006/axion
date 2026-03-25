/** URL shortening logic: code generation, validation, and URL management. */

import { createHash } from "crypto";

const CHARSET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
const CODE_LENGTH = 6;
const RESERVED_CODES = new Set(["api", "admin", "health", "stats", "bulk"]);

const URL_REGEX =
  /^https?:\/\/(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,}(?::\d{1,5})?(?:\/[^\s]*)?$/;

/** Generate a random short code. */
export function generateCode(length: number = CODE_LENGTH): string {
  let code = "";
  for (let i = 0; i < length; i++) {
    code += CHARSET[Math.floor(Math.random() * CHARSET.length)];
  }
  return code;
}

/** Generate a deterministic short code from a URL via SHA-256. */
export function generateCodeFromUrl(url: string): string {
  const hash = createHash("sha256").update(url).digest("hex");
  let code = "";
  for (let i = 0; i < CODE_LENGTH; i++) {
    const idx = parseInt(hash.substring(i * 2, i * 2 + 2), 16) % CHARSET.length;
    code += CHARSET[idx];
  }
  return code;
}

/** Validate a URL. Returns [isValid, errorMessage]. */
export function validateUrl(url: string): [boolean, string] {
  if (!url) return [false, "URL is empty"];
  if (url.length > 2048) return [false, "URL exceeds maximum length of 2048 characters"];

  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    return [false, "URL format is invalid"];
  }

  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    return [false, `Invalid scheme '${parsed.protocol}': only http and https are allowed`];
  }

  if (!parsed.hostname) return [false, "URL has no host"];
  if (!URL_REGEX.test(url)) return [false, "URL format is invalid"];

  return [true, ""];
}

/** Validate a custom short code. Returns [isValid, errorMessage]. */
export function validateCustomCode(code: string): [boolean, string] {
  if (!code) return [false, "Code is empty"];
  if (code.length < 3 || code.length > 32) {
    return [false, "Code must be between 3 and 32 characters"];
  }
  if (!/^[a-zA-Z0-9_-]+$/.test(code)) {
    return [false, "Code may only contain letters, digits, hyphens, and underscores"];
  }
  if (RESERVED_CODES.has(code.toLowerCase())) {
    return [false, `Code '${code}' is reserved`];
  }
  return [true, ""];
}

/** Check whether a URL entry has expired. */
export function isExpired(createdAt: number, ttlSeconds: number | null): boolean {
  if (ttlSeconds === null) return false;
  return Date.now() / 1000 > createdAt + ttlSeconds;
}
