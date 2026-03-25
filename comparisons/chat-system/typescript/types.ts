/**
 * Core type definitions for the chat system.
 */

// ---------------------------------------------------------------------------
// Enums
// ---------------------------------------------------------------------------

export enum MessageType {
  Text = "text",
  Image = "image",
  System = "system",
  File = "file",
}

export enum RoomVisibility {
  Public = "public",
  Private = "private",
}

export enum RoleLevel {
  Member = "member",
  Moderator = "moderator",
  Admin = "admin",
}

export enum PresenceStatus {
  Online = "online",
  Away = "away",
  Offline = "offline",
}

export enum NotificationType {
  Mention = "mention",
  DM = "dm",
  Invite = "invite",
  System = "system",
}

// ---------------------------------------------------------------------------
// Data models
// ---------------------------------------------------------------------------

export interface User {
  id: string;
  username: string;
  passwordHash: string;
  displayName: string;
  avatarUrl: string;
  bio: string;
  createdAt: Date;
  lastSeen: Date;
  presence: PresenceStatus;
  isActive: boolean;
}

export interface Room {
  id: string;
  name: string;
  topic: string;
  visibility: RoomVisibility;
  ownerId: string;
  createdAt: Date;
  members: Map<string, RoleLevel>;
  bannedUsers: Set<string>;
  mutedUsers: Map<string, Date>; // userId -> muteUntil
  pinnedMessageIds: string[];
  maxPinned: number;
}

export interface FileMetadata {
  filename: string;
  sizeBytes: number;
  mimeType: string;
  url: string;
}

export interface Message {
  id: string;
  roomId: string;
  senderId: string;
  content: string;
  messageType: MessageType;
  createdAt: Date;
  editedAt: Date | null;
  isDeleted: boolean;
  fileMetadata: FileMetadata | null;
  reactions: Map<string, Set<string>>; // emoji -> Set<userId>
  readBy: Set<string>;
}

export interface Notification {
  id: string;
  userId: string;
  notificationType: NotificationType;
  content: string;
  roomId: string;
  messageId: string;
  fromUserId: string;
  createdAt: Date;
  isRead: boolean;
}

export interface RateLimitEntry {
  count: number;
  windowStart: Date;
}

export interface CommandResult {
  success: boolean;
  message: string;
  data?: Record<string, unknown>;
}
