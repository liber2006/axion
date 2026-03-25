/** API route handlers for the URL shortener service. */

import { IncomingMessage, ServerResponse } from "http";
import { Store } from "./store";
import { RateLimiter } from "./ratelimit";
import { getAnalytics } from "./analytics";
import { validateUrl, validateCustomCode } from "./shortener";
import type { UrlEntry } from "./types";

export class Router {
  constructor(
    private store: Store,
    private rateLimiter: RateLimiter,
  ) {}

  /** Main request dispatcher. */
  async handle(req: IncomingMessage, res: ServerResponse): Promise<void> {
    const url = new URL(req.url ?? "/", `http://${req.headers.host ?? "localhost"}`);
    const path = url.pathname.replace(/\/+$/, "") || "/";
    const method = req.method ?? "GET";

    try {
      if (method === "GET") {
        await this.handleGet(path, url, req, res);
      } else if (method === "POST") {
        await this.handlePost(path, req, res);
      } else if (method === "DELETE") {
        await this.handleDelete(path, res);
      } else {
        sendJson(res, 405, { error: "Method not allowed" });
      }
    } catch (err) {
      console.error("Internal error:", err);
      sendJson(res, 500, { error: "Internal server error" });
    }
  }

  private async handleGet(
    path: string,
    url: URL,
    req: IncomingMessage,
    res: ServerResponse,
  ): Promise<void> {
    if (path === "/api/health") {
      sendJson(res, 200, { status: "ok" });
    } else if (path === "/api/stats") {
      sendJson(res, 200, this.store.stats());
    } else if (path.startsWith("/api/analytics/")) {
      const code = path.slice("/api/analytics/".length);
      const bucket = url.searchParams.get("bucket") ?? "hour";
      const analytics = getAnalytics(this.store, code, bucket);
      if (!analytics) {
        sendJson(res, 404, { error: "Short URL not found" });
        return;
      }
      sendJson(res, 200, analytics);
    } else if (path === "/api/urls") {
      const entries = this.store.listAll();
      sendJson(res, 200, { urls: entries });
    } else if (path.length > 1 && !path.startsWith("/api/")) {
      const code = path.slice(1);
      this.handleRedirect(code, req, res);
    } else {
      sendJson(res, 404, { error: "Not found" });
    }
  }

  private async handlePost(
    path: string,
    req: IncomingMessage,
    res: ServerResponse,
  ): Promise<void> {
    const ip = clientIp(req);
    if (!this.rateLimiter.isAllowed(ip)) {
      sendJson(res, 429, {
        error: "Rate limit exceeded",
        remaining: this.rateLimiter.remaining(ip),
      });
      return;
    }

    if (path === "/api/shorten") {
      await this.handleShorten(req, res);
    } else if (path === "/api/bulk") {
      await this.handleBulk(req, res);
    } else {
      sendJson(res, 404, { error: "Not found" });
    }
  }

  private async handleDelete(path: string, res: ServerResponse): Promise<void> {
    if (path.startsWith("/api/urls/")) {
      const code = path.slice("/api/urls/".length);
      if (this.store.delete(code)) {
        sendJson(res, 200, { deleted: true });
      } else {
        sendJson(res, 404, { error: "Short URL not found" });
      }
    } else {
      sendJson(res, 404, { error: "Not found" });
    }
  }

  private async handleShorten(req: IncomingMessage, res: ServerResponse): Promise<void> {
    const body = await readJsonBody(req);
    if (!body || typeof body !== "object" || Array.isArray(body)) {
      sendJson(res, 400, { error: "Invalid JSON body" });
      return;
    }

    const data = body as Record<string, unknown>;
    const url = data.url as string;

    const [valid, err] = validateUrl(url);
    if (!valid) {
      sendJson(res, 400, { error: err });
      return;
    }

    const customCode = data.custom_code as string | undefined;
    if (customCode) {
      const [cValid, cErr] = validateCustomCode(customCode);
      if (!cValid) {
        sendJson(res, 400, { error: cErr });
        return;
      }
    }

    let ttl: number | null = null;
    if (data.ttl_seconds !== undefined) {
      if (typeof data.ttl_seconds !== "number" || data.ttl_seconds <= 0) {
        sendJson(res, 400, { error: "ttl_seconds must be a positive number" });
        return;
      }
      ttl = Math.floor(data.ttl_seconds);
    }

    const entry = this.store.create(url, customCode ?? null, ttl);
    if (!entry) {
      sendJson(res, 409, { error: `Code '${customCode}' is already taken` });
      return;
    }

    sendJson(res, 201, entry);
  }

  private async handleBulk(req: IncomingMessage, res: ServerResponse): Promise<void> {
    const body = await readJsonBody(req);
    if (!body || typeof body !== "object" || !("urls" in (body as object))) {
      sendJson(res, 400, { error: "Expected JSON with 'urls' array" });
      return;
    }

    const data = body as Record<string, unknown>;
    const urls = data.urls;

    if (!Array.isArray(urls) || urls.length === 0) {
      sendJson(res, 400, { error: "'urls' must be a non-empty array" });
      return;
    }

    if (urls.length > 100) {
      sendJson(res, 400, { error: "Maximum 100 URLs per bulk request" });
      return;
    }

    for (let i = 0; i < urls.length; i++) {
      const item = urls[i] as Record<string, unknown>;
      if (!item || typeof item !== "object" || !item.url) {
        sendJson(res, 400, { error: `Item ${i}: must be object with 'url' field` });
        return;
      }
      const [valid, err] = validateUrl(item.url as string);
      if (!valid) {
        sendJson(res, 400, { error: `Item ${i}: ${err}` });
        return;
      }
      if (item.custom_code) {
        const [cValid, cErr] = validateCustomCode(item.custom_code as string);
        if (!cValid) {
          sendJson(res, 400, { error: `Item ${i}: ${cErr}` });
          return;
        }
      }
    }

    const results = this.store.bulkCreate(
      urls.map((u: any) => ({
        url: u.url,
        custom_code: u.custom_code,
        ttl_seconds: u.ttl_seconds,
      })),
    );

    sendJson(res, 201, { results });
  }

  private handleRedirect(code: string, req: IncomingMessage, res: ServerResponse): void {
    const entry = this.store.get(code);
    if (!entry) {
      sendJson(res, 404, { error: "Short URL not found" });
      return;
    }

    this.store.recordClick(
      code,
      (req.headers.referer as string) ?? "",
      (req.headers["user-agent"] as string) ?? "",
      clientIp(req),
    );

    res.writeHead(302, { Location: entry.originalUrl });
    res.end();
  }
}

// --- Helpers ---

function sendJson(res: ServerResponse, status: number, data: unknown): void {
  const body = JSON.stringify(data);
  res.writeHead(status, {
    "Content-Type": "application/json",
    "Content-Length": Buffer.byteLength(body),
  });
  res.end(body);
}

function clientIp(req: IncomingMessage): string {
  const forwarded = req.headers["x-forwarded-for"];
  if (typeof forwarded === "string") return forwarded.split(",")[0].trim();
  return req.socket.remoteAddress ?? "unknown";
}

function readJsonBody(req: IncomingMessage): Promise<unknown> {
  return new Promise((resolve) => {
    const chunks: Buffer[] = [];
    req.on("data", (chunk: Buffer) => chunks.push(chunk));
    req.on("end", () => {
      const raw = Buffer.concat(chunks).toString();
      if (!raw) {
        resolve(null);
        return;
      }
      try {
        resolve(JSON.parse(raw));
      } catch {
        resolve(null);
      }
    });
    req.on("error", () => resolve(null));
  });
}
