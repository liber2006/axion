"""
Room management: create, join, leave, list, visibility, permissions.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from store import (
    Room, RoomVisibility, RoleLevel, MessageType,
    get_store,
)


class RoomError(Exception):
    """Domain error for room operations."""


def create_room(
    name: str,
    owner_id: str,
    *,
    topic: str = "",
    visibility: RoomVisibility = RoomVisibility.PUBLIC,
) -> Room:
    """Create a new chat room."""
    store = get_store()
    with store.lock():
        if not name or len(name) < 2 or len(name) > 64:
            raise RoomError("Room name must be 2-64 characters")

        normalized = name.lower().replace(" ", "-")
        if normalized in store.rooms_by_name:
            raise RoomError(f"Room '{name}' already exists")
        if owner_id not in store.users:
            raise RoomError("Owner user not found")

        room_id = store.gen_id()
        room = Room(
            id=room_id,
            name=normalized,
            topic=topic,
            visibility=visibility,
            owner_id=owner_id,
            members={owner_id: RoleLevel.ADMIN},
        )
        store.rooms[room_id] = room
        store.rooms_by_name[normalized] = room_id
        return room


def get_room(room_id: str) -> Optional[Room]:
    """Look up a room by ID."""
    return get_store().rooms.get(room_id)


def get_room_by_name(name: str) -> Optional[Room]:
    """Look up a room by name."""
    store = get_store()
    rid = store.rooms_by_name.get(name.lower().replace(" ", "-"))
    return store.rooms.get(rid) if rid else None


def list_rooms(*, include_private: bool = False) -> list[Room]:
    """Return all visible rooms."""
    store = get_store()
    return [
        r for r in store.rooms.values()
        if include_private or r.visibility == RoomVisibility.PUBLIC
    ]


def join_room(room_id: str, user_id: str) -> Room:
    """Add a user to a room."""
    store = get_store()
    with store.lock():
        room = store.rooms.get(room_id)
        if room is None:
            raise RoomError("Room not found")
        if user_id not in store.users:
            raise RoomError("User not found")
        if user_id in room.banned_users:
            raise RoomError("You are banned from this room")
        if room.visibility == RoomVisibility.PRIVATE and user_id not in room.members:
            raise RoomError("This is a private room; you need an invite")

        if user_id not in room.members:
            room.members[user_id] = RoleLevel.MEMBER

        # Post a system message
        _post_system_message(room_id, f"{store.users[user_id].display_name} joined the room")
        return room


def leave_room(room_id: str, user_id: str) -> None:
    """Remove a user from a room."""
    store = get_store()
    with store.lock():
        room = store.rooms.get(room_id)
        if room is None:
            raise RoomError("Room not found")
        if user_id not in room.members:
            raise RoomError("Not a member of this room")
        if user_id == room.owner_id:
            raise RoomError("Room owner cannot leave; transfer ownership first")

        del room.members[user_id]
        _post_system_message(room_id, f"{store.users[user_id].display_name} left the room")


def invite_user(room_id: str, inviter_id: str, invitee_id: str) -> Room:
    """Invite a user to a private room."""
    store = get_store()
    with store.lock():
        room = store.rooms.get(room_id)
        if room is None:
            raise RoomError("Room not found")
        if inviter_id not in room.members:
            raise RoomError("You are not a member of this room")
        role = room.members[inviter_id]
        if role not in (RoleLevel.ADMIN, RoleLevel.MODERATOR):
            raise RoomError("Only admins and moderators can invite users")
        if invitee_id not in store.users:
            raise RoomError("Invitee user not found")
        if invitee_id in room.banned_users:
            raise RoomError("That user is banned from this room")

        room.members[invitee_id] = RoleLevel.MEMBER
        _post_system_message(
            room_id,
            f"{store.users[invitee_id].display_name} was invited by {store.users[inviter_id].display_name}",
        )
        return room


def set_role(room_id: str, actor_id: str, target_id: str, role: RoleLevel) -> None:
    """Change a member's role. Only admins may promote/demote."""
    store = get_store()
    with store.lock():
        room = store.rooms.get(room_id)
        if room is None:
            raise RoomError("Room not found")
        if actor_id not in room.members or room.members[actor_id] != RoleLevel.ADMIN:
            raise RoomError("Only admins can change roles")
        if target_id not in room.members:
            raise RoomError("Target user is not a member")
        if target_id == room.owner_id and role != RoleLevel.ADMIN:
            raise RoomError("Cannot demote the room owner")
        room.members[target_id] = role


def set_topic(room_id: str, user_id: str, topic: str) -> Room:
    """Set the room topic. Admins and moderators only."""
    store = get_store()
    with store.lock():
        room = store.rooms.get(room_id)
        if room is None:
            raise RoomError("Room not found")
        role = room.members.get(user_id)
        if role not in (RoleLevel.ADMIN, RoleLevel.MODERATOR):
            raise RoomError("Insufficient permissions")
        room.topic = topic
        _post_system_message(room_id, f"Room topic changed to: {topic}")
        return room


def get_members(room_id: str) -> dict[str, RoleLevel]:
    """Return room members with their roles."""
    store = get_store()
    room = store.rooms.get(room_id)
    if room is None:
        raise RoomError("Room not found")
    return dict(room.members)


def transfer_ownership(room_id: str, current_owner_id: str, new_owner_id: str) -> None:
    """Transfer room ownership."""
    store = get_store()
    with store.lock():
        room = store.rooms.get(room_id)
        if room is None:
            raise RoomError("Room not found")
        if room.owner_id != current_owner_id:
            raise RoomError("Only the current owner can transfer ownership")
        if new_owner_id not in room.members:
            raise RoomError("New owner must be a room member")
        room.owner_id = new_owner_id
        room.members[new_owner_id] = RoleLevel.ADMIN
        _post_system_message(
            room_id,
            f"Ownership transferred to {store.users[new_owner_id].display_name}",
        )


def delete_room(room_id: str, user_id: str) -> None:
    """Delete a room. Only the owner may do this."""
    store = get_store()
    with store.lock():
        room = store.rooms.get(room_id)
        if room is None:
            raise RoomError("Room not found")
        if room.owner_id != user_id:
            raise RoomError("Only the room owner can delete the room")
        del store.rooms[room_id]
        store.rooms_by_name.pop(room.name, None)
        store.room_messages.pop(room_id, None)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _post_system_message(room_id: str, content: str) -> None:
    """Create a system message in a room (avoids circular import)."""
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
