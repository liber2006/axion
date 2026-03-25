/**
 * Real-time Chat System - TypeScript Implementation
 *
 * Demonstrates a complete chat system with rooms, users, messaging,
 * moderation, slash commands, notifications, and presence tracking.
 */

import { MessageType, RoomVisibility, PresenceStatus } from "./types";
import { getStore, resetStore } from "./store";
import * as users from "./users";
import * as rooms from "./rooms";
import * as messages from "./messages";
import * as commands from "./commands";
import * as moderation from "./moderation";
import * as notifications from "./notifications";
import * as presence from "./presence";
import { Message } from "./types";

function ts(d: Date): string {
  return d.toISOString().slice(11, 19);
}

function printMsg(msg: Message): void {
  const store = getStore();
  const sender = store.users.get(msg.senderId);
  const name = sender?.displayName ?? msg.senderId;
  const tag = msg.messageType !== MessageType.Text ? `[${msg.messageType}]` : "";
  const edited = msg.editedAt ? " (edited)" : "";
  console.log(`  [${ts(msg.createdAt)}] ${name}${tag}: ${msg.content}${edited}`);
  if (msg.reactions.size > 0) {
    const rxns = Array.from(msg.reactions.entries())
      .map(([e, uids]) => `${e}(${uids.size})`)
      .join(" ");
    console.log(`           reactions: ${rxns}`);
  }
}

function main(): void {
  resetStore();
  console.log("=".repeat(60));
  console.log("  Real-time Chat System - TypeScript Demo");
  console.log("=".repeat(60));

  // -- Register users --
  console.log("\n-- Registering users --");
  const alice = users.register("alice", "password123", "Alice");
  const bob = users.register("bob", "password123", "Bob");
  const charlie = users.register("charlie", "password123", "Charlie");
  console.log(`  Registered: ${alice.displayName}, ${bob.displayName}, ${charlie.displayName}`);

  // -- Login --
  console.log("\n-- Logging in --");
  const aliceSession = users.login("alice", "password123");
  const bobSession = users.login("bob", "password123");
  const charlieSession = users.login("charlie", "password123");
  console.log(`  Online: ${users.listOnlineUsers().map((u) => u.displayName)}`);

  // -- Create rooms --
  console.log("\n-- Creating rooms --");
  const general = rooms.createRoom("general", alice.id, { topic: "General chat" });
  const dev = rooms.createRoom("dev", alice.id, { topic: "Development discussion" });
  const secret = rooms.createRoom("secret", alice.id, {
    topic: "Private room",
    visibility: RoomVisibility.Private,
  });
  console.log(`  Public rooms: ${rooms.listRooms().map((r) => r.name)}`);
  console.log(`  All rooms: ${rooms.listRooms(true).map((r) => r.name)}`);

  // -- Join rooms --
  console.log("\n-- Joining rooms --");
  rooms.joinRoom(general.id, bob.id);
  rooms.joinRoom(general.id, charlie.id);
  rooms.joinRoom(dev.id, bob.id);
  rooms.inviteUser(secret.id, alice.id, bob.id);
  console.log(`  #general members: ${Array.from(rooms.getMembers(general.id).keys())}`);

  // -- Send messages --
  console.log("\n-- Messaging --");
  const msg1 = messages.sendMessage(general.id, alice.id, "Hello everyone! Welcome to #general");
  const msg2 = messages.sendMessage(general.id, bob.id, "Hey Alice! How's it going?");
  const msg3 = messages.sendMessage(general.id, charlie.id, "Hi all! @alice great room");
  printMsg(msg1);
  printMsg(msg2);
  printMsg(msg3);

  // -- Mention notifications --
  console.log("\n-- Notifications --");
  notifications.notifyMentions(msg3.content, general.id, msg3.id, charlie.id);
  const aliceNotifs = notifications.getNotifications(alice.id, { unreadOnly: true });
  console.log(`  Alice has ${aliceNotifs.length} unread notification(s)`);
  for (const n of aliceNotifs) {
    console.log(`    [${n.notificationType}] ${n.content}`);
  }

  // -- Edit / delete --
  console.log("\n-- Edit & delete --");
  messages.editMessage(msg2.id, bob.id, "Hey Alice! How's it going? (updated)");
  printMsg(messages.getMessage(msg2.id)!);
  messages.deleteMessage(msg1.id, alice.id);
  console.log(`  Deleted message content: '${messages.getMessage(msg1.id)!.content}'`);

  // -- Reactions --
  console.log("\n-- Reactions --");
  messages.addReaction(msg3.id, alice.id, "👍");
  messages.addReaction(msg3.id, bob.id, "👍");
  messages.addReaction(msg3.id, alice.id, "❤️");
  printMsg(messages.getMessage(msg3.id)!);

  // -- Pin messages --
  console.log("\n-- Pinned messages --");
  messages.pinMessage(msg3.id, alice.id);
  const pinned = messages.getPinnedMessages(general.id);
  console.log(`  Pinned in #general: ${pinned.length} message(s)`);

  // -- Read receipts --
  console.log("\n-- Read receipts --");
  messages.markRead(msg3.id, alice.id);
  messages.markRead(msg3.id, bob.id);
  const msg3Obj = messages.getMessage(msg3.id)!;
  console.log(`  Message read by: ${Array.from(msg3Obj.readBy)}`);

  // -- History & search --
  console.log("\n-- History & search --");
  const history = messages.getRoomHistory(general.id, 1, 10);
  console.log(`  #general history (${history.total} total):`);
  for (const m of history.messages) printMsg(m);

  const searchResult = messages.searchMessages(general.id, "alice");
  console.log(`  Search 'alice': ${searchResult.total} result(s)`);

  // -- Slash commands --
  console.log("\n-- Slash commands --");
  let result = commands.execute("/nick Alice Wonderland", alice.id, general.id);
  console.log(`  /nick: ${result.message}`);

  result = commands.execute("/topic Welcome to the general channel!", alice.id, general.id);
  console.log(`  /topic: ${result.message}`);

  result = commands.execute("/whisper bob Hey, secret message!", alice.id, general.id);
  console.log(`  /whisper: ${result.message}`);

  result = commands.execute("/away", bob.id, general.id);
  console.log(`  /away: ${result.message}`);
  console.log(`    Bob's presence: ${users.getUser(bob.id)!.presence}`);

  result = commands.execute("/back", bob.id, general.id);
  console.log(`  /back: ${result.message}`);

  result = commands.execute("/help", alice.id, general.id);
  console.log(`  /help:\n${result.message}`);

  // -- Moderation --
  console.log("\n-- Moderation --");

  const filtered = moderation.filterContent("This is spam content with badword");
  console.log(`  Word filter: '${filtered.filtered}' (filtered=${filtered.wasFiltered})`);

  const isSpam = moderation.detectSpam(charlie.id, "AAAAAABBBBBBCCCCCC THIS IS ALL CAPS SPAM MESSAGE!!!!");
  console.log(`  Spam detection (caps): ${isSpam}`);

  result = commands.execute("/mute charlie 5", alice.id, general.id);
  console.log(`  /mute: ${result.message}`);

  try {
    messages.sendMessage(general.id, charlie.id, "I'm muted!");
  } catch (err: unknown) {
    console.log(`  Muted user tried to send: ${err instanceof Error ? err.message : err}`);
  }

  commands.execute("/unmute charlie", alice.id, general.id);

  commands.execute("/kick charlie Testing kick", alice.id, general.id);
  console.log(`  #general members after kick: ${Array.from(rooms.getMembers(general.id).keys())}`);

  rooms.joinRoom(general.id, charlie.id);
  commands.execute("/ban charlie Repeated violations", alice.id, general.id);
  console.log(`  #general banned: ${Array.from(getStore().rooms.get(general.id)!.bannedUsers)}`);

  try {
    rooms.joinRoom(general.id, charlie.id);
  } catch (err: unknown) {
    console.log(`  Banned user tried to join: ${err instanceof Error ? err.message : err}`);
  }

  // -- Typing indicators --
  console.log("\n-- Typing indicators --");
  presence.setTyping(general.id, alice.id);
  presence.setTyping(general.id, bob.id);
  console.log(`  Typing in #general: ${presence.getTypingUsers(general.id)}`);
  presence.clearTyping(general.id, alice.id);
  console.log(`  After clear: ${presence.getTypingUsers(general.id)}`);

  // -- Rate limiting --
  console.log("\n-- Rate limiting --");
  for (let i = 0; i < 5; i++) {
    presence.checkRateLimit("send_message", alice.id, { maxRequests: 5, windowSeconds: 60 });
  }
  try {
    presence.checkRateLimit("send_message", alice.id, { maxRequests: 5, windowSeconds: 60 });
  } catch (err: unknown) {
    console.log(`  Rate limited: ${err instanceof Error ? err.message : err}`);
  }
  console.log(`  Rate limit info: ${JSON.stringify(presence.getRateLimitInfo("send_message", alice.id))}`);

  // -- File sharing --
  console.log("\n-- File sharing --");
  const fileMsg = messages.sendMessage(dev.id, bob.id, "Check out this design doc", {
    messageType: MessageType.File,
    fileMetadata: {
      filename: "design.pdf",
      sizeBytes: 1_024_000,
      mimeType: "application/pdf",
      url: "https://files.example.com/design.pdf",
    },
  });
  printMsg(fileMsg);
  console.log(`  File metadata: ${JSON.stringify(fileMsg.fileMetadata, null, 2)}`);

  // -- Room presence --
  console.log("\n-- Room presence --");
  const roomPres = presence.getRoomPresence(general.id);
  const store = getStore();
  for (const [uid, status] of roomPres) {
    const u = store.users.get(uid)!;
    console.log(`  ${u.displayName}: ${status}`);
  }

  // -- Logout --
  console.log("\n-- Logging out --");
  users.logout(aliceSession.token);
  users.logout(bobSession.token);
  users.logout(charlieSession.token);
  console.log(`  Online after logout: ${users.listOnlineUsers().map((u) => u.displayName)}`);

  console.log("\n" + "=".repeat(60));
  console.log("  Demo complete!");
  console.log("=".repeat(60));
}

main();
