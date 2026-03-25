/**
 * Slash commands: /nick, /join, /leave, /whisper, /mute, /kick, /ban, and more.
 */

import { CommandResult, RoomVisibility, RoleLevel, PresenceStatus } from "./types";
import { getStore } from "./store";
import * as users from "./users";
import * as rooms from "./rooms";
import * as messages from "./messages";
import * as moderation from "./moderation";
import * as notifications from "./notifications";
import { setPresence } from "./presence";

type CommandHandler = (userId: string, roomId: string, args: string[]) => CommandResult;

function parseCommand(raw: string): { command: string; args: string[] } {
  if (!raw.startsWith("/")) throw new Error("Not a command");
  const parts = raw.trim().split(/\s+/);
  const command = parts[0].slice(1).toLowerCase();
  const args = parts.slice(1);
  return { command, args };
}

export function execute(raw: string, userId: string, currentRoomId: string): CommandResult {
  let command: string;
  let args: string[];
  try {
    ({ command, args } = parseCommand(raw));
  } catch {
    return { success: false, message: "Invalid command syntax" };
  }

  const handler = COMMANDS[command];
  if (!handler) return { success: false, message: `Unknown command: /${command}` };

  try {
    return handler(userId, currentRoomId, args);
  } catch (err: unknown) {
    return { success: false, message: err instanceof Error ? err.message : String(err) };
  }
}

// ---------------------------------------------------------------------------
// Command handlers
// ---------------------------------------------------------------------------

function cmdNick(userId: string, _roomId: string, args: string[]): CommandResult {
  if (!args.length) return { success: false, message: "Usage: /nick <new_name>" };
  const newName = args.join(" ");
  if (newName.length < 1 || newName.length > 64)
    return { success: false, message: "Display name must be 1-64 characters" };
  users.updateProfile(userId, { displayName: newName });
  return { success: true, message: `Display name changed to '${newName}'` };
}

function cmdJoin(userId: string, _roomId: string, args: string[]): CommandResult {
  if (!args.length) return { success: false, message: "Usage: /join <room_name>" };
  const room = rooms.getRoomByName(args[0]);
  if (!room) return { success: false, message: `Room '${args[0]}' not found` };
  rooms.joinRoom(room.id, userId);
  return { success: true, message: `Joined #${room.name}`, data: { roomId: room.id } };
}

function cmdLeave(userId: string, roomId: string, _args: string[]): CommandResult {
  rooms.leaveRoom(roomId, userId);
  return { success: true, message: "You left the room" };
}

function cmdWhisper(userId: string, _roomId: string, args: string[]): CommandResult {
  if (args.length < 2) return { success: false, message: "Usage: /whisper <username> <message>" };
  const target = users.getUserByUsername(args[0]);
  if (!target) return { success: false, message: `User '${args[0]}' not found` };

  const dmRoomName = dmRoomNameFor(userId, target.id);
  let dmRoom = rooms.getRoomByName(dmRoomName);
  if (!dmRoom) {
    dmRoom = rooms.createRoom(dmRoomName, userId, { visibility: RoomVisibility.Private });
    // Add target directly (bypass invite requirement for DMs)
    dmRoom.members.set(target.id, RoleLevel.Member);
  }

  const content = args.slice(1).join(" ");
  const msg = messages.sendMessage(dmRoom.id, userId, content);
  notifications.notifyDM(target.id, userId, dmRoom.id, msg.id);
  return { success: true, message: `Whisper sent to ${target.displayName}`, data: { messageId: msg.id } };
}

function cmdMute(userId: string, roomId: string, args: string[]): CommandResult {
  if (!args.length) return { success: false, message: "Usage: /mute <username> [minutes]" };
  const target = users.getUserByUsername(args[0]);
  if (!target) return { success: false, message: `User '${args[0]}' not found` };
  const duration = args.length > 1 ? parseInt(args[1], 10) : 10;
  const until = moderation.muteUser(roomId, userId, target.id, duration);
  return { success: true, message: `${target.displayName} muted until ${until.toISOString()}` };
}

function cmdUnmute(userId: string, roomId: string, args: string[]): CommandResult {
  if (!args.length) return { success: false, message: "Usage: /unmute <username>" };
  const target = users.getUserByUsername(args[0]);
  if (!target) return { success: false, message: `User '${args[0]}' not found` };
  moderation.unmuteUser(roomId, userId, target.id);
  return { success: true, message: `${target.displayName} unmuted` };
}

function cmdKick(userId: string, roomId: string, args: string[]): CommandResult {
  if (!args.length) return { success: false, message: "Usage: /kick <username> [reason]" };
  const target = users.getUserByUsername(args[0]);
  if (!target) return { success: false, message: `User '${args[0]}' not found` };
  const reason = args.slice(1).join(" ");
  moderation.kickUser(roomId, userId, target.id, reason);
  return { success: true, message: `${target.displayName} kicked` };
}

function cmdBan(userId: string, roomId: string, args: string[]): CommandResult {
  if (!args.length) return { success: false, message: "Usage: /ban <username> [reason]" };
  const target = users.getUserByUsername(args[0]);
  if (!target) return { success: false, message: `User '${args[0]}' not found` };
  const reason = args.slice(1).join(" ");
  moderation.banUser(roomId, userId, target.id, reason);
  return { success: true, message: `${target.displayName} banned` };
}

function cmdUnban(userId: string, roomId: string, args: string[]): CommandResult {
  if (!args.length) return { success: false, message: "Usage: /unban <username>" };
  const target = users.getUserByUsername(args[0]);
  if (!target) return { success: false, message: `User '${args[0]}' not found` };
  moderation.unbanUser(roomId, userId, target.id);
  return { success: true, message: `${target.displayName} unbanned` };
}

function cmdTopic(userId: string, roomId: string, args: string[]): CommandResult {
  if (!args.length) return { success: false, message: "Usage: /topic <text>" };
  const topic = args.join(" ");
  rooms.setTopic(roomId, userId, topic);
  return { success: true, message: `Topic set to: ${topic}` };
}

function cmdAway(userId: string, _roomId: string, _args: string[]): CommandResult {
  setPresence(userId, PresenceStatus.Away);
  return { success: true, message: "You are now away" };
}

function cmdBack(userId: string, _roomId: string, _args: string[]): CommandResult {
  setPresence(userId, PresenceStatus.Online);
  return { success: true, message: "You are now online" };
}

function cmdHelp(_userId: string, _roomId: string, _args: string[]): CommandResult {
  const lines = [
    "Available commands:",
    "  /nick <name> - Change your display name",
    "  /join <room> - Join a room",
    "  /leave - Leave the current room",
    "  /whisper <user> <msg> - Send a private message",
    "  /mute <user> [min] - Mute a user",
    "  /unmute <user> - Unmute a user",
    "  /kick <user> [reason] - Kick a user",
    "  /ban <user> [reason] - Ban a user",
    "  /unban <user> - Unban a user",
    "  /topic <text> - Set room topic",
    "  /away - Set status to away",
    "  /back - Set status to online",
    "  /help - Show this help",
  ];
  return { success: true, message: lines.join("\n") };
}

// ---------------------------------------------------------------------------
// Registry
// ---------------------------------------------------------------------------

const COMMANDS: Record<string, CommandHandler> = {
  nick: cmdNick,
  join: cmdJoin,
  leave: cmdLeave,
  whisper: cmdWhisper,
  w: cmdWhisper,
  mute: cmdMute,
  unmute: cmdUnmute,
  kick: cmdKick,
  ban: cmdBan,
  unban: cmdUnban,
  topic: cmdTopic,
  away: cmdAway,
  back: cmdBack,
  help: cmdHelp,
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function dmRoomNameFor(a: string, b: string): string {
  const pair = [a, b].sort();
  return `dm-${pair[0]}-${pair[1]}`;
}
