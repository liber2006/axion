"""
In-memory data store for the chat system.

Provides thread-safe storage for users, rooms, messages, and related data.
In production, this would be backed by a database (e.g., PostgreSQL + Redis).
"""

from __future__ import annotations

import threading
from collections import defaultdict
from typing import Optional

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from uuid import uuid4


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class MessageType(Enum):
    TEXT = "text"
    IMAGE = "image"
    SYSTEM = "system"
    FILE = "file"


class RoomVisibility(Enum):
    PUBLIC = "public"
    PRIVATE = "private"


class RoleLevel(Enum):
    MEMBER = "member"
    MODERATOR = "moderator"
    ADMIN = "admin"


class PresenceStatus(Enum):
    ONLINE = "online"
    AWAY = "away"
    OFFLINE = "offline"


class NotificationType(Enum):
    MENTION = "mention"
    DM = "dm"
    INVITE = "invite"
    SYSTEM = "system"


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class User:
    id: str
    username: str
    password_hash: str
    display_name: str
    avatar_url: str = ""
    bio: str = ""
    created_at: datetime = field(default_factory=datetime.utcnow)
    last_seen: datetime = field(default_factory=datetime.utcnow)
    presence: PresenceStatus = PresenceStatus.OFFLINE
    is_active: bool = True


@dataclass
class Room:
    id: str
    name: str
    topic: str = ""
    visibility: RoomVisibility = RoomVisibility.PUBLIC
    owner_id: str = ""
    created_at: datetime = field(default_factory=datetime.utcnow)
    members: dict[str, RoleLevel] = field(default_factory=dict)
    banned_users: set[str] = field(default_factory=set)
    muted_users: dict[str, datetime] = field(default_factory=dict)  # user_id -> mute_until
    pinned_message_ids: list[str] = field(default_factory=list)
    max_pinned: int = 50


@dataclass
class Message:
    id: str
    room_id: str
    sender_id: str
    content: str
    message_type: MessageType = MessageType.TEXT
    created_at: datetime = field(default_factory=datetime.utcnow)
    edited_at: Optional[datetime] = None
    is_deleted: bool = False
    file_metadata: Optional[dict] = None
    reactions: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    read_by: set[str] = field(default_factory=set)


@dataclass
class Notification:
    id: str
    user_id: str
    notification_type: NotificationType
    content: str
    room_id: str = ""
    message_id: str = ""
    from_user_id: str = ""
    created_at: datetime = field(default_factory=datetime.utcnow)
    is_read: bool = False


@dataclass
class RateLimitEntry:
    count: int = 0
    window_start: datetime = field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------

class Store:
    """Thread-safe in-memory data store."""

    def __init__(self) -> None:
        self._lock = threading.RLock()

        self.users: dict[str, User] = {}
        self.users_by_username: dict[str, str] = {}  # username -> user_id
        self.sessions: dict[str, str] = {}  # token -> user_id

        self.rooms: dict[str, Room] = {}
        self.rooms_by_name: dict[str, str] = {}  # room_name -> room_id

        self.messages: dict[str, Message] = {}
        self.room_messages: dict[str, list[str]] = defaultdict(list)  # room_id -> [msg_ids]

        self.notifications: dict[str, list[Notification]] = defaultdict(list)  # user_id -> [notifs]

        self.typing_indicators: dict[str, dict[str, datetime]] = defaultdict(dict)  # room_id -> {user_id: timestamp}

        self.rate_limits: dict[str, RateLimitEntry] = {}  # "action:user_id" -> entry

        self.word_filter: list[str] = ["spam", "badword", "slur"]

    def lock(self) -> threading.RLock:
        return self._lock

    def gen_id(self) -> str:
        return uuid4().hex[:16]


# Singleton store instance
_store = Store()


def get_store() -> Store:
    """Return the global store instance."""
    return _store


def reset_store() -> None:
    """Reset the global store (useful for testing)."""
    global _store
    _store = Store()
