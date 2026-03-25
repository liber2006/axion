"""
Notifications: mentions, DMs, invites, system alerts.
"""

from __future__ import annotations

import re
from typing import Optional

from store import (
    Notification, NotificationType,
    get_store,
)


class NotificationError(Exception):
    """Domain error for notification operations."""


def create_notification(
    user_id: str,
    notification_type: NotificationType,
    content: str,
    *,
    room_id: str = "",
    message_id: str = "",
    from_user_id: str = "",
) -> Notification:
    """Create a notification for a user."""
    store = get_store()
    with store.lock():
        notif_id = store.gen_id()
        notif = Notification(
            id=notif_id,
            user_id=user_id,
            notification_type=notification_type,
            content=content,
            room_id=room_id,
            message_id=message_id,
            from_user_id=from_user_id,
        )
        store.notifications[user_id].append(notif)
        return notif


def get_notifications(
    user_id: str,
    *,
    unread_only: bool = False,
    limit: int = 50,
) -> list[Notification]:
    """Retrieve notifications for a user."""
    store = get_store()
    notifs = store.notifications.get(user_id, [])
    if unread_only:
        notifs = [n for n in notifs if not n.is_read]
    return notifs[-limit:]


def mark_notification_read(notification_id: str, user_id: str) -> None:
    """Mark a single notification as read."""
    store = get_store()
    with store.lock():
        for notif in store.notifications.get(user_id, []):
            if notif.id == notification_id:
                notif.is_read = True
                return
        raise NotificationError("Notification not found")


def mark_all_read(user_id: str) -> int:
    """Mark all notifications as read. Returns count marked."""
    store = get_store()
    with store.lock():
        count = 0
        for notif in store.notifications.get(user_id, []):
            if not notif.is_read:
                notif.is_read = True
                count += 1
        return count


def clear_notifications(user_id: str) -> int:
    """Remove all notifications for a user. Returns count removed."""
    store = get_store()
    with store.lock():
        count = len(store.notifications.get(user_id, []))
        store.notifications[user_id] = []
        return count


def get_unread_count(user_id: str) -> int:
    """Return the number of unread notifications."""
    store = get_store()
    return sum(1 for n in store.notifications.get(user_id, []) if not n.is_read)


# ---------------------------------------------------------------------------
# Mention detection
# ---------------------------------------------------------------------------

_MENTION_RE = re.compile(r"@(\w+)")


def extract_mentions(content: str) -> list[str]:
    """Extract @username mentions from message content."""
    return _MENTION_RE.findall(content)


def notify_mentions(
    content: str,
    room_id: str,
    message_id: str,
    sender_id: str,
) -> list[Notification]:
    """Parse mentions and create notifications for mentioned users."""
    store = get_store()
    mentions = extract_mentions(content)
    notifications: list[Notification] = []

    for username in mentions:
        uid = store.users_by_username.get(username.lower())
        if uid and uid != sender_id:
            sender = store.users.get(sender_id)
            sender_name = sender.display_name if sender else "Someone"
            notif = create_notification(
                uid,
                NotificationType.MENTION,
                f"{sender_name} mentioned you in a message",
                room_id=room_id,
                message_id=message_id,
                from_user_id=sender_id,
            )
            notifications.append(notif)

    return notifications


def notify_dm(
    recipient_id: str,
    sender_id: str,
    room_id: str,
    message_id: str,
) -> Notification:
    """Create a DM notification."""
    store = get_store()
    sender = store.users.get(sender_id)
    sender_name = sender.display_name if sender else "Someone"
    return create_notification(
        recipient_id,
        NotificationType.DM,
        f"New direct message from {sender_name}",
        room_id=room_id,
        message_id=message_id,
        from_user_id=sender_id,
    )


def notify_invite(
    invitee_id: str,
    inviter_id: str,
    room_id: str,
) -> Notification:
    """Create a room invite notification."""
    store = get_store()
    inviter = store.users.get(inviter_id)
    room = store.rooms.get(room_id)
    inviter_name = inviter.display_name if inviter else "Someone"
    room_name = room.name if room else "a room"
    return create_notification(
        invitee_id,
        NotificationType.INVITE,
        f"{inviter_name} invited you to #{room_name}",
        room_id=room_id,
        from_user_id=inviter_id,
    )
