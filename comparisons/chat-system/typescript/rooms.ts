/**
 * Room management: create, join, leave, list, visibility, permissions.
 */

import {
  Room,
  Message,
  RoomVisibility,
  RoleLevel,
  MessageType,
} from "./types";
import { getStore } from "./store";

export class RoomError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "RoomError";
  }
}

function postSystemMessage(roomId: string, content: string): void {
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

export function createRoom(
  name: string,
  ownerId: string,
  options: { topic?: string; visibility?: RoomVisibility } = {}
): Room {
  const store = getStore();
  if (!name || name.length < 2 || name.length > 64)
    throw new RoomError("Room name must be 2-64 characters");

  const normalized = name.toLowerCase().replace(/ /g, "-");
  if (store.roomsByName.has(normalized))
    throw new RoomError(`Room '${name}' already exists`);
  if (!store.users.has(ownerId)) throw new RoomError("Owner user not found");

  const room: Room = {
    id: store.genId(),
    name: normalized,
    topic: options.topic || "",
    visibility: options.visibility || RoomVisibility.Public,
    ownerId,
    createdAt: new Date(),
    members: new Map([[ownerId, RoleLevel.Admin]]),
    bannedUsers: new Set(),
    mutedUsers: new Map(),
    pinnedMessageIds: [],
    maxPinned: 50,
  };

  store.rooms.set(room.id, room);
  store.roomsByName.set(normalized, room.id);
  return room;
}

export function getRoom(roomId: string): Room | undefined {
  return getStore().rooms.get(roomId);
}

export function getRoomByName(name: string): Room | undefined {
  const store = getStore();
  const rid = store.roomsByName.get(name.toLowerCase().replace(/ /g, "-"));
  return rid ? store.rooms.get(rid) : undefined;
}

export function listRooms(includePrivate = false): Room[] {
  const store = getStore();
  return Array.from(store.rooms.values()).filter(
    (r) => includePrivate || r.visibility === RoomVisibility.Public
  );
}

export function joinRoom(roomId: string, userId: string): Room {
  const store = getStore();
  const room = store.rooms.get(roomId);
  if (!room) throw new RoomError("Room not found");
  if (!store.users.has(userId)) throw new RoomError("User not found");
  if (room.bannedUsers.has(userId))
    throw new RoomError("You are banned from this room");
  if (room.visibility === RoomVisibility.Private && !room.members.has(userId))
    throw new RoomError("This is a private room; you need an invite");

  if (!room.members.has(userId)) {
    room.members.set(userId, RoleLevel.Member);
  }
  postSystemMessage(roomId, `${store.users.get(userId)!.displayName} joined the room`);
  return room;
}

export function leaveRoom(roomId: string, userId: string): void {
  const store = getStore();
  const room = store.rooms.get(roomId);
  if (!room) throw new RoomError("Room not found");
  if (!room.members.has(userId)) throw new RoomError("Not a member of this room");
  if (userId === room.ownerId)
    throw new RoomError("Room owner cannot leave; transfer ownership first");

  room.members.delete(userId);
  postSystemMessage(roomId, `${store.users.get(userId)!.displayName} left the room`);
}

export function inviteUser(roomId: string, inviterId: string, inviteeId: string): Room {
  const store = getStore();
  const room = store.rooms.get(roomId);
  if (!room) throw new RoomError("Room not found");
  if (!room.members.has(inviterId)) throw new RoomError("You are not a member of this room");

  const role = room.members.get(inviterId)!;
  if (role !== RoleLevel.Admin && role !== RoleLevel.Moderator)
    throw new RoomError("Only admins and moderators can invite users");
  if (!store.users.has(inviteeId)) throw new RoomError("Invitee user not found");
  if (room.bannedUsers.has(inviteeId))
    throw new RoomError("That user is banned from this room");

  room.members.set(inviteeId, RoleLevel.Member);
  postSystemMessage(
    roomId,
    `${store.users.get(inviteeId)!.displayName} was invited by ${store.users.get(inviterId)!.displayName}`
  );
  return room;
}

export function setRole(
  roomId: string,
  actorId: string,
  targetId: string,
  role: RoleLevel
): void {
  const store = getStore();
  const room = store.rooms.get(roomId);
  if (!room) throw new RoomError("Room not found");
  if (room.members.get(actorId) !== RoleLevel.Admin)
    throw new RoomError("Only admins can change roles");
  if (!room.members.has(targetId))
    throw new RoomError("Target user is not a member");
  if (targetId === room.ownerId && role !== RoleLevel.Admin)
    throw new RoomError("Cannot demote the room owner");
  room.members.set(targetId, role);
}

export function setTopic(roomId: string, userId: string, topic: string): Room {
  const store = getStore();
  const room = store.rooms.get(roomId);
  if (!room) throw new RoomError("Room not found");
  const role = room.members.get(userId);
  if (role !== RoleLevel.Admin && role !== RoleLevel.Moderator)
    throw new RoomError("Insufficient permissions");
  room.topic = topic;
  postSystemMessage(roomId, `Room topic changed to: ${topic}`);
  return room;
}

export function getMembers(roomId: string): Map<string, RoleLevel> {
  const store = getStore();
  const room = store.rooms.get(roomId);
  if (!room) throw new RoomError("Room not found");
  return new Map(room.members);
}

export function transferOwnership(
  roomId: string,
  currentOwnerId: string,
  newOwnerId: string
): void {
  const store = getStore();
  const room = store.rooms.get(roomId);
  if (!room) throw new RoomError("Room not found");
  if (room.ownerId !== currentOwnerId)
    throw new RoomError("Only the current owner can transfer ownership");
  if (!room.members.has(newOwnerId))
    throw new RoomError("New owner must be a room member");
  room.ownerId = newOwnerId;
  room.members.set(newOwnerId, RoleLevel.Admin);
  postSystemMessage(
    roomId,
    `Ownership transferred to ${store.users.get(newOwnerId)!.displayName}`
  );
}

export function deleteRoom(roomId: string, userId: string): void {
  const store = getStore();
  const room = store.rooms.get(roomId);
  if (!room) throw new RoomError("Room not found");
  if (room.ownerId !== userId)
    throw new RoomError("Only the room owner can delete the room");
  store.rooms.delete(roomId);
  store.roomsByName.delete(room.name);
  store.roomMessages.delete(roomId);
}
