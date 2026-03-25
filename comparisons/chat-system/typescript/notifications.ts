/**
 * Notifications: mentions, DMs, invites, system alerts.
 */

import { Notification, NotificationType } from "./types";
import { getStore } from "./store";

export class NotificationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "NotificationError";
  }
}

export function createNotification(
  userId: string,
  notificationType: NotificationType,
  content: string,
  options: { roomId?: string; messageId?: string; fromUserId?: string } = {}
): Notification {
  const store = getStore();
  const notif: Notification = {
    id: store.genId(),
    userId,
    notificationType,
    content,
    roomId: options.roomId || "",
    messageId: options.messageId || "",
    fromUserId: options.fromUserId || "",
    createdAt: new Date(),
    isRead: false,
  };
  store.getUserNotifications(userId).push(notif);
  return notif;
}

export function getNotifications(
  userId: string,
  options: { unreadOnly?: boolean; limit?: number } = {}
): Notification[] {
  const store = getStore();
  let notifs = store.notifications.get(userId) || [];
  if (options.unreadOnly) {
    notifs = notifs.filter((n) => !n.isRead);
  }
  const limit = options.limit || 50;
  return notifs.slice(-limit);
}

export function markNotificationRead(notificationId: string, userId: string): void {
  const store = getStore();
  const notifs = store.notifications.get(userId) || [];
  const notif = notifs.find((n) => n.id === notificationId);
  if (!notif) throw new NotificationError("Notification not found");
  notif.isRead = true;
}

export function markAllRead(userId: string): number {
  const store = getStore();
  const notifs = store.notifications.get(userId) || [];
  let count = 0;
  for (const n of notifs) {
    if (!n.isRead) {
      n.isRead = true;
      count++;
    }
  }
  return count;
}

export function clearNotifications(userId: string): number {
  const store = getStore();
  const count = (store.notifications.get(userId) || []).length;
  store.notifications.set(userId, []);
  return count;
}

export function getUnreadCount(userId: string): number {
  const store = getStore();
  return (store.notifications.get(userId) || []).filter((n) => !n.isRead).length;
}

// ---------------------------------------------------------------------------
// Mention detection
// ---------------------------------------------------------------------------

const MENTION_RE = /@(\w+)/g;

export function extractMentions(content: string): string[] {
  const mentions: string[] = [];
  let match: RegExpExecArray | null;
  const re = new RegExp(MENTION_RE.source, "g");
  while ((match = re.exec(content)) !== null) {
    mentions.push(match[1]);
  }
  return mentions;
}

export function notifyMentions(
  content: string,
  roomId: string,
  messageId: string,
  senderId: string
): Notification[] {
  const store = getStore();
  const mentions = extractMentions(content);
  const notifications: Notification[] = [];

  for (const username of mentions) {
    const uid = store.usersByUsername.get(username.toLowerCase());
    if (uid && uid !== senderId) {
      const sender = store.users.get(senderId);
      const senderName = sender?.displayName || "Someone";
      const notif = createNotification(uid, NotificationType.Mention, `${senderName} mentioned you in a message`, {
        roomId,
        messageId,
        fromUserId: senderId,
      });
      notifications.push(notif);
    }
  }

  return notifications;
}

export function notifyDM(
  recipientId: string,
  senderId: string,
  roomId: string,
  messageId: string
): Notification {
  const store = getStore();
  const sender = store.users.get(senderId);
  const senderName = sender?.displayName || "Someone";
  return createNotification(recipientId, NotificationType.DM, `New direct message from ${senderName}`, {
    roomId,
    messageId,
    fromUserId: senderId,
  });
}

export function notifyInvite(
  inviteeId: string,
  inviterId: string,
  roomId: string
): Notification {
  const store = getStore();
  const inviter = store.users.get(inviterId);
  const room = store.rooms.get(roomId);
  const inviterName = inviter?.displayName || "Someone";
  const roomName = room?.name || "a room";
  return createNotification(inviteeId, NotificationType.Invite, `${inviterName} invited you to #${roomName}`, {
    roomId,
    fromUserId: inviterId,
  });
}
