/**
 * URL Shortener Service — Entry Point.
 *
 * A simple URL shortener with click tracking, analytics, rate limiting,
 * bulk creation, custom codes, and URL expiration.
 *
 * Usage:
 *   npx ts-node main.ts [--port PORT] [--persist PATH]
 */

import { createServer } from "http";
import { Store } from "./store";
import { RateLimiter } from "./ratelimit";
import { Router } from "./routes";

function parseArgs(args: string[]): Record<string, string> {
  const result: Record<string, string> = {};
  for (let i = 0; i < args.length; i++) {
    if (args[i].startsWith("--") && i + 1 < args.length) {
      result[args[i].slice(2)] = args[i + 1];
      i++;
    }
  }
  return result;
}

function main(): void {
  const args = parseArgs(process.argv.slice(2));

  const port = parseInt(args.port ?? "8000", 10);
  const persistPath = args.persist ?? null;
  const rateLimit = parseInt(args["rate-limit"] ?? "60", 10);
  const rateWindow = parseFloat(args["rate-window"] ?? "60");

  const store = new Store(persistPath);
  const rateLimiter = new RateLimiter({
    maxRequests: rateLimit,
    windowSeconds: rateWindow,
  });
  const router = new Router(store, rateLimiter);

  const server = createServer((req, res) => {
    router.handle(req, res);
  });

  process.on("SIGINT", () => {
    console.log("\nShutting down...");
    server.close();
    process.exit(0);
  });

  process.on("SIGTERM", () => {
    server.close();
    process.exit(0);
  });

  server.listen(port, "0.0.0.0", () => {
    console.log(`URL Shortener running on http://0.0.0.0:${port}`);
    console.log(`  Persistence: ${persistPath ?? "disabled"}`);
    console.log(`  Rate limit: ${rateLimit} req / ${rateWindow}s window`);
  });
}

main();
