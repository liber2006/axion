/**
 * Moderation: mute, ban, kick, word filtering, spam detection.
 */

import {
  Message,
  MessageType,
  RoleLevel,
} from "./types";
import { getStore } from "./store";

export class ModerationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ModerationError";
  }
}

const ROLE_HIERARCHY: Record<string, number> = {
  [RoleLevel.Member]: 0,
  [RoleLevel.Moderator]: 1,
  [RoleLevel.Admin]: 2,
};

function requirePrivileged(roomId: string, actorId: string): void {
  const store = getStore();
  const room = store.rooms.get(roomId);
  if (!room) throw new ModerationError("Room not found");
  const role = room.members.get(actorId);
  if (role !== RoleLevel.Admin && role !== RoleLevel.Moderator)
    throw new ModerationError("Insufficient permissions");
}

function cannotTargetHigher(roomId: string, actorId: string, targetId: string): void {
  const store = getStore();
  const room = store.rooms.get(roomId);
  if (!room) return;
  const actorLevel = ROLE_HIERARCHY[room.members.get(actorId) || RoleLevel.Member] ?? 0;
  const targetLevel = ROLE_HIERARCHY[room.members.get(targetId) || RoleLevel.Member] ?? 0;
  if (targetLevel >= actorLevel)
    throw new ModerationError("Cannot moderate a user of equal or higher rank");
}

function systemMsg(roomId: string, content: string): void {
  const store = getStore();
  const msg: Message = {
    id: store.genId(),
    roomId,
    senderId: "system",
    content,
    messageType: MessageType.System,
    createdAt: new Date(),
    editedAt: null,
    isDeleted: false,
    fileMetadata: null,
    reactions: new Map(),
    readBy: new Set(),
  };
  store.messages.set(msg.id, msg);
  store.getRoomMessages(roomId).push(msg.id);
}

// ---------------------------------------------------------------------------
// Mute / Unmute
// ---------------------------------------------------------------------------

export function muteUser(
  roomId: string,
  actorId: string,
  targetId: string,
  durationMinutes = 10
): Date {
  const store = getStore();
  requirePrivileged(roomId, actorId);
  cannotTargetHigher(roomId, actorId, targetId);

  const room = store.rooms.get(roomId)!;
  if (!room.members.has(targetId))
    throw new ModerationError("Target user is not in this room");

  const muteUntil = new Date(Date.now() + Math.max(1, durationMinutes) * 60_000);
  room.mutedUsers.set(targetId, muteUntil);

  const target = store.users.get(targetId);
  systemMsg(roomId, `${target?.displayName} has been muted for ${durationMinutes} minutes`);
  return muteUntil;
}

export function unmuteUser(roomId: string, actorId: string, targetId: string): void {
  const store = getStore();
  requirePrivileged(roomId, actorId);
  const room = store.rooms.get(roomId);
  if (!room) throw new ModerationError("Room not found");
  room.mutedUsers.delete(targetId);
  systemMsg(roomId, `${store.users.get(targetId)?.displayName} has been unmuted`);
}

// ---------------------------------------------------------------------------
// Kick
// ---------------------------------------------------------------------------

export function kickUser(
  roomId: string,
  actorId: string,
  targetId: string,
  reason = ""
): void {
  const store = getStore();
  requirePrivileged(roomId, actorId);
  cannotTargetHigher(roomId, actorId, targetId);

  const room = store.rooms.get(roomId)!;
  if (!room.members.has(targetId))
    throw new ModerationError("Target user is not in this room");
  if (targetId === room.ownerId)
    throw new ModerationError("Cannot kick the room owner");

  room.members.delete(targetId);
  const reasonStr = reason ? ` (reason: ${reason})` : "";
  systemMsg(roomId, `${store.users.get(targetId)?.displayName} was kicked${reasonStr}`);
}

// ---------------------------------------------------------------------------
// Ban / Unban
// ---------------------------------------------------------------------------

export function banUser(
  roomId: string,
  actorId: string,
  targetId: string,
  reason = ""
): void {
  const store = getStore();
  requirePrivileged(roomId, actorId);
  cannotTargetHigher(roomId, actorId, targetId);

  const room = store.rooms.get(roomId)!;
  if (targetId === room.ownerId)
    throw new ModerationError("Cannot ban the room owner");

  room.members.delete(targetId);
  room.bannedUsers.add(targetId);

  const reasonStr = reason ? ` (reason: ${reason})` : "";
  systemMsg(roomId, `${store.users.get(targetId)?.displayName} was banned${reasonStr}`);
}

export function unbanUser(roomId: string, actorId: string, targetId: string): void {
  const store = getStore();
  requirePrivileged(roomId, actorId);
  const room = store.rooms.get(roomId);
  if (!room) throw new ModerationError("Room not found");
  room.bannedUsers.delete(targetId);
  systemMsg(roomId, `Ban lifted for user ${targetId}`);
}

// ---------------------------------------------------------------------------
// Word filter
// ---------------------------------------------------------------------------

export function filterContent(content: string): { filtered: string; wasFiltered: boolean } {
  const store = getStore();
  let filtered = content;
  let wasFiltered = false;
  for (const word of store.wordFilter) {
    if (filtered.toLowerCase().includes(word.toLowerCase())) {
      filtered = filtered.replace(new RegExp(word, "gi"), "*".repeat(word.length));
      wasFiltered = true;
    }
  }
  return { filtered, wasFiltered };
}

export function addFilterWord(word: string): void {
  const store = getStore();
  const lower = word.toLowerCase();
  if (!store.wordFilter.includes(lower)) {
    store.wordFilter.push(lower);
  }
}

export function removeFilterWord(word: string): void {
  const store = getStore();
  const idx = store.wordFilter.indexOf(word.toLowerCase());
  if (idx !== -1) store.wordFilter.splice(idx, 1);
}

export function getFilterWords(): string[] {
  return [...getStore().wordFilter];
}

// ---------------------------------------------------------------------------
// Spam detection
// ---------------------------------------------------------------------------

export function detectSpam(userId: string, content: string): boolean {
  // Excessive caps
  if (content.length > 20) {
    const upperCount = content.split("").filter((c) => c === c.toUpperCase() && c !== c.toLowerCase()).length;
    if (upperCount / content.length > 0.7) return true;
  }

  // Repeated characters
  if (content.length > 10) {
    for (let i = 0; i <= content.length - 6; i++) {
      const segment = content.slice(i, i + 6);
      if (new Set(segment).size === 1) return true;
    }
  }

  // Long message without spaces
  if (content.length > 200 && !content.includes(" ")) return true;

  return false;
}
