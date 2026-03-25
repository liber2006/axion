/**
 * Presence: online/away/offline tracking, typing indicators, rate limiting.
 */

import { PresenceStatus, RateLimitEntry } from "./types";
import { getStore } from "./store";

export class PresenceError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "PresenceError";
  }
}

export class RateLimitError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "RateLimitError";
  }
}

// ---------------------------------------------------------------------------
// Presence
// ---------------------------------------------------------------------------

export function setPresence(userId: string, status: PresenceStatus): void {
  const store = getStore();
  const user = store.users.get(userId);
  if (!user) throw new PresenceError("User not found");
  user.presence = status;
  user.lastSeen = new Date();
}

export function getPresence(userId: string): PresenceStatus {
  const store = getStore();
  const user = store.users.get(userId);
  if (!user) throw new PresenceError("User not found");
  return user.presence;
}

export function getRoomPresence(roomId: string): Map<string, PresenceStatus> {
  const store = getStore();
  const room = store.rooms.get(roomId);
  if (!room) throw new PresenceError("Room not found");
  const result = new Map<string, PresenceStatus>();
  for (const uid of room.members.keys()) {
    const user = store.users.get(uid);
    if (user) result.set(uid, user.presence);
  }
  return result;
}

export function autoAway(timeoutMinutes = 15): string[] {
  const store = getStore();
  const cutoff = new Date(Date.now() - timeoutMinutes * 60_000);
  const transitioned: string[] = [];
  for (const user of store.users.values()) {
    if (user.presence === PresenceStatus.Online && user.lastSeen < cutoff) {
      user.presence = PresenceStatus.Away;
      transitioned.push(user.id);
    }
  }
  return transitioned;
}

// ---------------------------------------------------------------------------
// Typing indicators
// ---------------------------------------------------------------------------

export function setTyping(roomId: string, userId: string): void {
  const store = getStore();
  store.getTypingRoom(roomId).set(userId, new Date());
}

export function clearTyping(roomId: string, userId: string): void {
  const store = getStore();
  store.getTypingRoom(roomId).delete(userId);
}

export function getTypingUsers(roomId: string, timeoutSeconds = 5): string[] {
  const store = getStore();
  const cutoff = new Date(Date.now() - timeoutSeconds * 1000);
  const typing = store.typingIndicators.get(roomId);
  if (!typing) return [];

  const active: string[] = [];
  const stale: string[] = [];
  for (const [uid, ts] of typing) {
    if (ts >= cutoff) active.push(uid);
    else stale.push(uid);
  }
  for (const uid of stale) typing.delete(uid);
  return active;
}

// ---------------------------------------------------------------------------
// Rate limiting
// ---------------------------------------------------------------------------

export function checkRateLimit(
  action: string,
  userId: string,
  options: { maxRequests?: number; windowSeconds?: number } = {}
): boolean {
  const store = getStore();
  const maxRequests = options.maxRequests ?? 30;
  const windowSeconds = options.windowSeconds ?? 60;
  const key = `${action}:${userId}`;
  const now = new Date();

  let entry = store.rateLimits.get(key);
  if (!entry) {
    store.rateLimits.set(key, { count: 1, windowStart: now });
    return true;
  }

  const elapsed = (now.getTime() - entry.windowStart.getTime()) / 1000;
  if (elapsed > windowSeconds) {
    entry.count = 1;
    entry.windowStart = now;
    return true;
  }

  if (entry.count >= maxRequests) {
    const remaining = windowSeconds - elapsed;
    throw new RateLimitError(
      `Rate limit exceeded for '${action}'. Try again in ${remaining.toFixed(0)}s`
    );
  }

  entry.count++;
  return true;
}

export function getRateLimitInfo(
  action: string,
  userId: string,
  windowSeconds = 60
): { count: number; remainingSeconds: number } {
  const store = getStore();
  const key = `${action}:${userId}`;
  const entry = store.rateLimits.get(key);
  if (!entry) return { count: 0, remainingSeconds: 0 };
  const elapsed = (Date.now() - entry.windowStart.getTime()) / 1000;
  return {
    count: entry.count,
    remainingSeconds: Math.max(0, windowSeconds - elapsed),
  };
}
