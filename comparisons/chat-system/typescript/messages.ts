/**
 * Messaging: send, edit, delete, history, search, reactions, pins, read receipts.
 */

import {
  Message,
  MessageType,
  FileMetadata,
  RoleLevel,
} from "./types";
import { getStore } from "./store";

export class MessageError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "MessageError";
  }
}

export function sendMessage(
  roomId: string,
  senderId: string,
  content: string,
  options: { messageType?: MessageType; fileMetadata?: FileMetadata } = {}
): Message {
  const store = getStore();
  const room = store.rooms.get(roomId);
  if (!room) throw new MessageError("Room not found");
  if (!room.members.has(senderId))
    throw new MessageError("You are not a member of this room");

  const muteUntil = room.mutedUsers.get(senderId);
  if (muteUntil && new Date() < muteUntil)
    throw new MessageError("You are muted in this room");

  const msgType = options.messageType || MessageType.Text;
  if (!content && msgType === MessageType.Text)
    throw new MessageError("Message content cannot be empty");

  const msg: Message = {
    id: store.genId(),
    roomId,
    senderId,
    content,
    messageType: msgType,
    createdAt: new Date(),
    editedAt: null,
    isDeleted: false,
    fileMetadata: options.fileMetadata || null,
    reactions: new Map(),
    readBy: new Set([senderId]),
  };

  store.messages.set(msg.id, msg);
  store.getRoomMessages(roomId).push(msg.id);
  return msg;
}

export function editMessage(
  messageId: string,
  userId: string,
  newContent: string
): Message {
  const store = getStore();
  const msg = store.messages.get(messageId);
  if (!msg) throw new MessageError("Message not found");
  if (msg.senderId !== userId)
    throw new MessageError("You can only edit your own messages");
  if (msg.isDeleted) throw new MessageError("Cannot edit a deleted message");
  if (msg.messageType === MessageType.System)
    throw new MessageError("Cannot edit system messages");
  if (!newContent) throw new MessageError("Message content cannot be empty");

  msg.content = newContent;
  msg.editedAt = new Date();
  return msg;
}

export function deleteMessage(messageId: string, userId: string): Message {
  const store = getStore();
  const msg = store.messages.get(messageId);
  if (!msg) throw new MessageError("Message not found");
  if (msg.isDeleted) throw new MessageError("Message is already deleted");

  const room = store.rooms.get(msg.roomId);
  const isSender = msg.senderId === userId;
  const role = room?.members.get(userId);
  const isPrivileged = role === RoleLevel.Admin || role === RoleLevel.Moderator;

  if (!isSender && !isPrivileged)
    throw new MessageError("Insufficient permissions to delete this message");

  msg.isDeleted = true;
  msg.content = "[deleted]";
  return msg;
}

export function getMessage(messageId: string): Message | undefined {
  return getStore().messages.get(messageId);
}

export function getRoomHistory(
  roomId: string,
  page = 1,
  pageSize = 50
): { messages: Message[]; total: number } {
  const store = getStore();
  const msgIds = store.roomMessages.get(roomId) || [];
  const total = msgIds.length;

  const start = Math.max(0, total - page * pageSize);
  const end = Math.max(0, total - (page - 1) * pageSize);
  const pageIds = msgIds.slice(start, end);

  const messages = pageIds
    .map((id) => store.messages.get(id))
    .filter((m): m is Message => m !== undefined);

  return { messages, total };
}

export function searchMessages(
  roomId: string,
  query: string,
  page = 1,
  pageSize = 20
): { messages: Message[]; total: number } {
  const store = getStore();
  const msgIds = store.roomMessages.get(roomId) || [];
  const queryLower = query.toLowerCase();

  const matching = msgIds
    .map((id) => store.messages.get(id))
    .filter(
      (m): m is Message =>
        m !== undefined &&
        !m.isDeleted &&
        m.content.toLowerCase().includes(queryLower)
    );

  const total = matching.length;
  const start = (page - 1) * pageSize;
  return { messages: matching.slice(start, start + pageSize), total };
}

export function addReaction(
  messageId: string,
  userId: string,
  emoji: string
): Message {
  const store = getStore();
  const msg = store.messages.get(messageId);
  if (!msg) throw new MessageError("Message not found");
  if (msg.isDeleted) throw new MessageError("Cannot react to a deleted message");
  if (!emoji || emoji.length > 32) throw new MessageError("Invalid emoji");

  let users = msg.reactions.get(emoji);
  if (!users) {
    users = new Set();
    msg.reactions.set(emoji, users);
  }
  users.add(userId);
  return msg;
}

export function removeReaction(
  messageId: string,
  userId: string,
  emoji: string
): Message {
  const store = getStore();
  const msg = store.messages.get(messageId);
  if (!msg) throw new MessageError("Message not found");
  const users = msg.reactions.get(emoji);
  if (users) {
    users.delete(userId);
    if (users.size === 0) msg.reactions.delete(emoji);
  }
  return msg;
}

export function pinMessage(messageId: string, userId: string): Message {
  const store = getStore();
  const msg = store.messages.get(messageId);
  if (!msg) throw new MessageError("Message not found");
  const room = store.rooms.get(msg.roomId);
  if (!room) throw new MessageError("Room not found");
  const role = room.members.get(userId);
  if (role !== RoleLevel.Admin && role !== RoleLevel.Moderator)
    throw new MessageError("Only admins and moderators can pin messages");
  if (room.pinnedMessageIds.includes(messageId))
    throw new MessageError("Message is already pinned");
  if (room.pinnedMessageIds.length >= room.maxPinned)
    throw new MessageError("Maximum pinned messages reached");
  room.pinnedMessageIds.push(messageId);
  return msg;
}

export function unpinMessage(messageId: string, userId: string): Message {
  const store = getStore();
  const msg = store.messages.get(messageId);
  if (!msg) throw new MessageError("Message not found");
  const room = store.rooms.get(msg.roomId);
  if (!room) throw new MessageError("Room not found");
  const role = room.members.get(userId);
  if (role !== RoleLevel.Admin && role !== RoleLevel.Moderator)
    throw new MessageError("Only admins and moderators can unpin messages");
  const idx = room.pinnedMessageIds.indexOf(messageId);
  if (idx === -1) throw new MessageError("Message is not pinned");
  room.pinnedMessageIds.splice(idx, 1);
  return msg;
}

export function getPinnedMessages(roomId: string): Message[] {
  const store = getStore();
  const room = store.rooms.get(roomId);
  if (!room) throw new MessageError("Room not found");
  return room.pinnedMessageIds
    .map((id) => store.messages.get(id))
    .filter((m): m is Message => m !== undefined);
}

export function markRead(messageId: string, userId: string): void {
  const store = getStore();
  const msg = store.messages.get(messageId);
  if (!msg) throw new MessageError("Message not found");
  msg.readBy.add(userId);
}

export function markRoomRead(roomId: string, userId: string): number {
  const store = getStore();
  const msgIds = store.roomMessages.get(roomId) || [];
  let count = 0;
  for (const mid of msgIds) {
    const msg = store.messages.get(mid);
    if (msg && !msg.readBy.has(userId)) {
      msg.readBy.add(userId);
      count++;
    }
  }
  return count;
}
