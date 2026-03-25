"""
Messaging: send, edit, delete, history, search, reactions, pins, read receipts.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from store import (
    Message, MessageType, RoleLevel,
    get_store,
)


class MessageError(Exception):
    """Domain error for message operations."""


def send_message(
    room_id: str,
    sender_id: str,
    content: str,
    *,
    message_type: MessageType = MessageType.TEXT,
    file_metadata: Optional[dict] = None,
) -> Message:
    """Send a message to a room."""
    store = get_store()
    with store.lock():
        room = store.rooms.get(room_id)
        if room is None:
            raise MessageError("Room not found")
        if sender_id not in room.members:
            raise MessageError("You are not a member of this room")

        # Check mute
        mute_until = room.muted_users.get(sender_id)
        if mute_until and datetime.utcnow() < mute_until:
            raise MessageError("You are muted in this room")

        if not content and message_type == MessageType.TEXT:
            raise MessageError("Message content cannot be empty")

        msg_id = store.gen_id()
        msg = Message(
            id=msg_id,
            room_id=room_id,
            sender_id=sender_id,
            content=content,
            message_type=message_type,
            file_metadata=file_metadata,
            read_by={sender_id},
        )
        store.messages[msg_id] = msg
        store.room_messages[room_id].append(msg_id)
        return msg


def edit_message(message_id: str, user_id: str, new_content: str) -> Message:
    """Edit an existing message. Only the sender can edit."""
    store = get_store()
    with store.lock():
        msg = store.messages.get(message_id)
        if msg is None:
            raise MessageError("Message not found")
        if msg.sender_id != user_id:
            raise MessageError("You can only edit your own messages")
        if msg.is_deleted:
            raise MessageError("Cannot edit a deleted message")
        if msg.message_type == MessageType.SYSTEM:
            raise MessageError("Cannot edit system messages")
        if not new_content:
            raise MessageError("Message content cannot be empty")

        msg.content = new_content
        msg.edited_at = datetime.utcnow()
        return msg


def delete_message(message_id: str, user_id: str) -> Message:
    """
    Soft-delete a message. The sender or room admins/mods can delete.
    """
    store = get_store()
    with store.lock():
        msg = store.messages.get(message_id)
        if msg is None:
            raise MessageError("Message not found")
        if msg.is_deleted:
            raise MessageError("Message is already deleted")

        room = store.rooms.get(msg.room_id)
        is_sender = msg.sender_id == user_id
        is_privileged = room and room.members.get(user_id) in (RoleLevel.ADMIN, RoleLevel.MODERATOR)
        if not is_sender and not is_privileged:
            raise MessageError("Insufficient permissions to delete this message")

        msg.is_deleted = True
        msg.content = "[deleted]"
        return msg


def get_message(message_id: str) -> Optional[Message]:
    """Look up a single message."""
    return get_store().messages.get(message_id)


def get_room_history(
    room_id: str,
    *,
    page: int = 1,
    page_size: int = 50,
) -> tuple[list[Message], int]:
    """
    Return paginated message history for a room.
    Returns (messages, total_count).
    """
    store = get_store()
    msg_ids = store.room_messages.get(room_id, [])
    total = len(msg_ids)

    start = max(0, total - page * page_size)
    end = max(0, total - (page - 1) * page_size)
    page_ids = msg_ids[start:end]

    messages = [store.messages[mid] for mid in page_ids if mid in store.messages]
    return messages, total


def search_messages(
    room_id: str,
    query: str,
    *,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Message], int]:
    """
    Search message content within a room.
    Returns (matching_messages, total_matches).
    """
    store = get_store()
    msg_ids = store.room_messages.get(room_id, [])
    query_lower = query.lower()

    matching = [
        store.messages[mid]
        for mid in msg_ids
        if mid in store.messages
        and not store.messages[mid].is_deleted
        and query_lower in store.messages[mid].content.lower()
    ]

    total = len(matching)
    start = (page - 1) * page_size
    end = start + page_size
    return matching[start:end], total


def add_reaction(message_id: str, user_id: str, emoji: str) -> Message:
    """Add a reaction to a message."""
    store = get_store()
    with store.lock():
        msg = store.messages.get(message_id)
        if msg is None:
            raise MessageError("Message not found")
        if msg.is_deleted:
            raise MessageError("Cannot react to a deleted message")
        if not emoji or len(emoji) > 32:
            raise MessageError("Invalid emoji")
        msg.reactions[emoji].add(user_id)
        return msg


def remove_reaction(message_id: str, user_id: str, emoji: str) -> Message:
    """Remove a reaction from a message."""
    store = get_store()
    with store.lock():
        msg = store.messages.get(message_id)
        if msg is None:
            raise MessageError("Message not found")
        msg.reactions[emoji].discard(user_id)
        if not msg.reactions[emoji]:
            del msg.reactions[emoji]
        return msg


def pin_message(message_id: str, user_id: str) -> Message:
    """Pin a message in its room. Admins/mods only."""
    store = get_store()
    with store.lock():
        msg = store.messages.get(message_id)
        if msg is None:
            raise MessageError("Message not found")
        room = store.rooms.get(msg.room_id)
        if room is None:
            raise MessageError("Room not found")
        role = room.members.get(user_id)
        if role not in (RoleLevel.ADMIN, RoleLevel.MODERATOR):
            raise MessageError("Only admins and moderators can pin messages")
        if message_id in room.pinned_message_ids:
            raise MessageError("Message is already pinned")
        if len(room.pinned_message_ids) >= room.max_pinned:
            raise MessageError("Maximum pinned messages reached")
        room.pinned_message_ids.append(message_id)
        return msg


def unpin_message(message_id: str, user_id: str) -> Message:
    """Unpin a message. Admins/mods only."""
    store = get_store()
    with store.lock():
        msg = store.messages.get(message_id)
        if msg is None:
            raise MessageError("Message not found")
        room = store.rooms.get(msg.room_id)
        if room is None:
            raise MessageError("Room not found")
        role = room.members.get(user_id)
        if role not in (RoleLevel.ADMIN, RoleLevel.MODERATOR):
            raise MessageError("Only admins and moderators can unpin messages")
        if message_id not in room.pinned_message_ids:
            raise MessageError("Message is not pinned")
        room.pinned_message_ids.remove(message_id)
        return msg


def get_pinned_messages(room_id: str) -> list[Message]:
    """Return all pinned messages in a room."""
    store = get_store()
    room = store.rooms.get(room_id)
    if room is None:
        raise MessageError("Room not found")
    return [store.messages[mid] for mid in room.pinned_message_ids if mid in store.messages]


def mark_read(message_id: str, user_id: str) -> None:
    """Mark a message as read by a user."""
    store = get_store()
    with store.lock():
        msg = store.messages.get(message_id)
        if msg is None:
            raise MessageError("Message not found")
        msg.read_by.add(user_id)


def mark_room_read(room_id: str, user_id: str) -> int:
    """Mark all messages in a room as read. Returns count of newly marked."""
    store = get_store()
    with store.lock():
        msg_ids = store.room_messages.get(room_id, [])
        count = 0
        for mid in msg_ids:
            msg = store.messages.get(mid)
            if msg and user_id not in msg.read_by:
                msg.read_by.add(user_id)
                count += 1
        return count
