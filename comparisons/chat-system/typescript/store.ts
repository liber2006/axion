/**
 * In-memory data store for the chat system.
 *
 * Provides centralized storage for users, rooms, messages, and related data.
 * In production, this would be backed by a database (e.g., PostgreSQL + Redis).
 */

import crypto from "crypto";
import {
  User,
  Room,
  Message,
  Notification,
  RateLimitEntry,
} from "./types";

export class Store {
  users: Map<string, User> = new Map();
  usersByUsername: Map<string, string> = new Map(); // username -> userId
  sessions: Map<string, string> = new Map(); // token -> userId

  rooms: Map<string, Room> = new Map();
  roomsByName: Map<string, string> = new Map(); // roomName -> roomId

  messages: Map<string, Message> = new Map();
  roomMessages: Map<string, string[]> = new Map(); // roomId -> [msgIds]

  notifications: Map<string, Notification[]> = new Map(); // userId -> [notifs]

  typingIndicators: Map<string, Map<string, Date>> = new Map(); // roomId -> {userId: timestamp}

  rateLimits: Map<string, RateLimitEntry> = new Map(); // "action:userId" -> entry

  wordFilter: string[] = ["spam", "badword", "slur"];

  genId(): string {
    return crypto.randomBytes(8).toString("hex");
  }

  getRoomMessages(roomId: string): string[] {
    let msgs = this.roomMessages.get(roomId);
    if (!msgs) {
      msgs = [];
      this.roomMessages.set(roomId, msgs);
    }
    return msgs;
  }

  getUserNotifications(userId: string): Notification[] {
    let notifs = this.notifications.get(userId);
    if (!notifs) {
      notifs = [];
      this.notifications.set(userId, notifs);
    }
    return notifs;
  }

  getTypingRoom(roomId: string): Map<string, Date> {
    let typing = this.typingIndicators.get(roomId);
    if (!typing) {
      typing = new Map();
      this.typingIndicators.set(roomId, typing);
    }
    return typing;
  }
}

let store = new Store();

export function getStore(): Store {
  return store;
}

export function resetStore(): void {
  store = new Store();
}
