"""
Moderation: mute, ban, kick, word filtering, spam detection.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from store import RoleLevel, MessageType, get_store


class ModerationError(Exception):
    """Domain error for moderation operations."""


# ---------------------------------------------------------------------------
# Permission checks
# ---------------------------------------------------------------------------

def _require_privileged(room_id: str, actor_id: str) -> None:
    """Ensure the actor is an admin or moderator in the room."""
    store = get_store()
    room = store.rooms.get(room_id)
    if room is None:
        raise ModerationError("Room not found")
    role = room.members.get(actor_id)
    if role not in (RoleLevel.ADMIN, RoleLevel.MODERATOR):
        raise ModerationError("Insufficient permissions")


def _cannot_target_higher(room_id: str, actor_id: str, target_id: str) -> None:
    """Ensure actor does not target someone of equal or higher rank."""
    store = get_store()
    room = store.rooms.get(room_id)
    if room is None:
        return
    hierarchy = {RoleLevel.MEMBER: 0, RoleLevel.MODERATOR: 1, RoleLevel.ADMIN: 2}
    actor_level = hierarchy.get(room.members.get(actor_id, RoleLevel.MEMBER), 0)
    target_level = hierarchy.get(room.members.get(target_id, RoleLevel.MEMBER), 0)
    if target_level >= actor_level:
        raise ModerationError("Cannot moderate a user of equal or higher rank")


# ---------------------------------------------------------------------------
# Mute / Unmute
# ---------------------------------------------------------------------------

def mute_user(
    room_id: str,
    actor_id: str,
    target_id: str,
    duration_minutes: int = 10,
) -> datetime:
    """
    Mute a user in a room for a given duration.
    Returns the mute expiry time.
    """
    store = get_store()
    with store.lock():
        _require_privileged(room_id, actor_id)
        _cannot_target_higher(room_id, actor_id, target_id)

        room = store.rooms.get(room_id)
        if room is None:
            raise ModerationError("Room not found")
        if target_id not in room.members:
            raise ModerationError("Target user is not in this room")

        mute_until = datetime.utcnow() + timedelta(minutes=max(1, duration_minutes))
        room.muted_users[target_id] = mute_until

        _system_msg(room_id, f"{store.users[target_id].display_name} has been muted for {duration_minutes} minutes")
        return mute_until


def unmute_user(room_id: str, actor_id: str, target_id: str) -> None:
    """Unmute a user."""
    store = get_store()
    with store.lock():
        _require_privileged(room_id, actor_id)
        room = store.rooms.get(room_id)
        if room is None:
            raise ModerationError("Room not found")
        room.muted_users.pop(target_id, None)
        _system_msg(room_id, f"{store.users[target_id].display_name} has been unmuted")


# ---------------------------------------------------------------------------
# Kick
# ---------------------------------------------------------------------------

def kick_user(room_id: str, actor_id: str, target_id: str, reason: str = "") -> None:
    """Remove a user from a room without banning."""
    store = get_store()
    with store.lock():
        _require_privileged(room_id, actor_id)
        _cannot_target_higher(room_id, actor_id, target_id)

        room = store.rooms.get(room_id)
        if room is None:
            raise ModerationError("Room not found")
        if target_id not in room.members:
            raise ModerationError("Target user is not in this room")
        if target_id == room.owner_id:
            raise ModerationError("Cannot kick the room owner")

        del room.members[target_id]
        reason_str = f" (reason: {reason})" if reason else ""
        _system_msg(room_id, f"{store.users[target_id].display_name} was kicked{reason_str}")


# ---------------------------------------------------------------------------
# Ban / Unban
# ---------------------------------------------------------------------------

def ban_user(room_id: str, actor_id: str, target_id: str, reason: str = "") -> None:
    """Ban a user from a room."""
    store = get_store()
    with store.lock():
        _require_privileged(room_id, actor_id)
        _cannot_target_higher(room_id, actor_id, target_id)

        room = store.rooms.get(room_id)
        if room is None:
            raise ModerationError("Room not found")
        if target_id == room.owner_id:
            raise ModerationError("Cannot ban the room owner")

        room.members.pop(target_id, None)
        room.banned_users.add(target_id)

        reason_str = f" (reason: {reason})" if reason else ""
        _system_msg(room_id, f"{store.users[target_id].display_name} was banned{reason_str}")


def unban_user(room_id: str, actor_id: str, target_id: str) -> None:
    """Remove a ban."""
    store = get_store()
    with store.lock():
        _require_privileged(room_id, actor_id)
        room = store.rooms.get(room_id)
        if room is None:
            raise ModerationError("Room not found")
        room.banned_users.discard(target_id)
        _system_msg(room_id, f"Ban lifted for user {target_id}")


# ---------------------------------------------------------------------------
# Word filter
# ---------------------------------------------------------------------------

def filter_content(content: str) -> tuple[str, bool]:
    """
    Apply the word filter to message content.
    Returns (filtered_content, was_filtered).
    """
    store = get_store()
    filtered = content
    was_filtered = False
    for word in store.word_filter:
        if word.lower() in filtered.lower():
            filtered = filtered.replace(word, "*" * len(word))
            was_filtered = True
    return filtered, was_filtered


def add_filter_word(word: str) -> None:
    """Add a word to the global filter list."""
    store = get_store()
    with store.lock():
        lower = word.lower()
        if lower not in store.word_filter:
            store.word_filter.append(lower)


def remove_filter_word(word: str) -> None:
    """Remove a word from the global filter list."""
    store = get_store()
    with store.lock():
        try:
            store.word_filter.remove(word.lower())
        except ValueError:
            pass


def get_filter_words() -> list[str]:
    """Return the current word filter list."""
    return list(get_store().word_filter)


# ---------------------------------------------------------------------------
# Spam detection
# ---------------------------------------------------------------------------

def detect_spam(user_id: str, content: str) -> bool:
    """
    Basic spam detection heuristics:
    - Excessive caps (>70% uppercase in long messages)
    - Repeated characters
    - Very long messages without spaces
    """
    if len(content) > 20:
        upper_ratio = sum(1 for c in content if c.isupper()) / len(content)
        if upper_ratio > 0.7:
            return True

    # Repeated character sequences (e.g., "aaaaaa")
    if len(content) > 10:
        for i in range(len(content) - 5):
            if len(set(content[i:i + 6])) == 1:
                return True

    # Long message without spaces
    if len(content) > 200 and " " not in content:
        return True

    return False


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _system_msg(room_id: str, content: str) -> None:
    """Post a system message."""
    from store import Message
    store = get_store()
    msg_id = store.gen_id()
    msg = Message(
        id=msg_id,
        room_id=room_id,
        sender_id="system",
        content=content,
        message_type=MessageType.SYSTEM,
    )
    store.messages[msg_id] = msg
    store.room_messages[room_id].append(msg_id)
