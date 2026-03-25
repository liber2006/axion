"""
User management: registration, authentication, profiles, and online status.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime
from typing import Optional

from store import (
    User, PresenceStatus, get_store,
)


class UserError(Exception):
    """Domain error for user operations."""


def _hash_password(password: str) -> str:
    """Simple SHA-256 hash. In production use bcrypt/argon2."""
    return hashlib.sha256(password.encode()).hexdigest()


def register(username: str, password: str, display_name: str = "") -> User:
    """Register a new user account."""
    store = get_store()
    with store.lock():
        if not username or not password:
            raise UserError("Username and password are required")
        if len(username) < 3 or len(username) > 32:
            raise UserError("Username must be 3-32 characters")
        if len(password) < 6:
            raise UserError("Password must be at least 6 characters")

        normalized = username.lower()
        if normalized in store.users_by_username:
            raise UserError(f"Username '{username}' is already taken")

        user_id = store.gen_id()
        user = User(
            id=user_id,
            username=normalized,
            password_hash=_hash_password(password),
            display_name=display_name or username,
        )
        store.users[user_id] = user
        store.users_by_username[normalized] = user_id
        return user


def login(username: str, password: str) -> tuple[User, str]:
    """Authenticate and return (user, session_token)."""
    store = get_store()
    with store.lock():
        normalized = username.lower()
        user_id = store.users_by_username.get(normalized)
        if user_id is None:
            raise UserError("Invalid username or password")

        user = store.users[user_id]
        if user.password_hash != _hash_password(password):
            raise UserError("Invalid username or password")
        if not user.is_active:
            raise UserError("Account is deactivated")

        token = secrets.token_hex(32)
        store.sessions[token] = user_id
        user.presence = PresenceStatus.ONLINE
        user.last_seen = datetime.utcnow()
        return user, token


def logout(token: str) -> None:
    """End a session."""
    store = get_store()
    with store.lock():
        user_id = store.sessions.pop(token, None)
        if user_id and user_id in store.users:
            store.users[user_id].presence = PresenceStatus.OFFLINE
            store.users[user_id].last_seen = datetime.utcnow()


def authenticate(token: str) -> User:
    """Validate a session token and return the associated user."""
    store = get_store()
    with store.lock():
        user_id = store.sessions.get(token)
        if user_id is None:
            raise UserError("Invalid or expired session")
        user = store.users.get(user_id)
        if user is None or not user.is_active:
            raise UserError("Invalid or expired session")
        return user


def get_user(user_id: str) -> Optional[User]:
    """Look up a user by ID."""
    store = get_store()
    return store.users.get(user_id)


def get_user_by_username(username: str) -> Optional[User]:
    """Look up a user by username."""
    store = get_store()
    uid = store.users_by_username.get(username.lower())
    return store.users.get(uid) if uid else None


def update_profile(
    user_id: str,
    *,
    display_name: Optional[str] = None,
    avatar_url: Optional[str] = None,
    bio: Optional[str] = None,
) -> User:
    """Update user profile fields."""
    store = get_store()
    with store.lock():
        user = store.users.get(user_id)
        if user is None:
            raise UserError("User not found")
        if display_name is not None:
            user.display_name = display_name
        if avatar_url is not None:
            user.avatar_url = avatar_url
        if bio is not None:
            user.bio = bio
        return user


def set_presence(user_id: str, status: PresenceStatus) -> None:
    """Update a user's presence status."""
    store = get_store()
    with store.lock():
        user = store.users.get(user_id)
        if user is None:
            raise UserError("User not found")
        user.presence = status
        user.last_seen = datetime.utcnow()


def list_online_users() -> list[User]:
    """Return all users with ONLINE or AWAY presence."""
    store = get_store()
    return [
        u for u in store.users.values()
        if u.presence in (PresenceStatus.ONLINE, PresenceStatus.AWAY)
    ]


def change_password(user_id: str, old_password: str, new_password: str) -> None:
    """Change a user's password."""
    store = get_store()
    with store.lock():
        user = store.users.get(user_id)
        if user is None:
            raise UserError("User not found")
        if user.password_hash != _hash_password(old_password):
            raise UserError("Current password is incorrect")
        if len(new_password) < 6:
            raise UserError("New password must be at least 6 characters")
        user.password_hash = _hash_password(new_password)


def deactivate(user_id: str) -> None:
    """Deactivate a user account."""
    store = get_store()
    with store.lock():
        user = store.users.get(user_id)
        if user is None:
            raise UserError("User not found")
        user.is_active = False
        user.presence = PresenceStatus.OFFLINE
        # Invalidate all sessions for this user
        to_remove = [t for t, uid in store.sessions.items() if uid == user_id]
        for t in to_remove:
            del store.sessions[t]
