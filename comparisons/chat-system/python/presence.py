"""
Presence: online/away/offline tracking, typing indicators, rate limiting.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from store import (
    PresenceStatus, RateLimitEntry,
    get_store,
)


class PresenceError(Exception):
    """Domain error for presence operations."""


class RateLimitError(Exception):
    """Raised when a rate limit is exceeded."""


# ---------------------------------------------------------------------------
# Presence
# ---------------------------------------------------------------------------

def set_presence(user_id: str, status: PresenceStatus) -> None:
    """Update a user's presence status."""
    store = get_store()
    with store.lock():
        user = store.users.get(user_id)
        if user is None:
            raise PresenceError("User not found")
        user.presence = status
        user.last_seen = datetime.utcnow()


def get_presence(user_id: str) -> PresenceStatus:
    """Return a user's current presence status."""
    store = get_store()
    user = store.users.get(user_id)
    if user is None:
        raise PresenceError("User not found")
    return user.presence


def get_room_presence(room_id: str) -> dict[str, PresenceStatus]:
    """Return presence for all members of a room."""
    store = get_store()
    room = store.rooms.get(room_id)
    if room is None:
        raise PresenceError("Room not found")
    result = {}
    for uid in room.members:
        user = store.users.get(uid)
        if user:
            result[uid] = user.presence
    return result


def auto_away(timeout_minutes: int = 15) -> list[str]:
    """
    Mark users as AWAY if they haven't been seen recently.
    Returns list of user IDs that were transitioned to AWAY.
    """
    store = get_store()
    cutoff = datetime.utcnow() - timedelta(minutes=timeout_minutes)
    transitioned = []
    with store.lock():
        for user in store.users.values():
            if user.presence == PresenceStatus.ONLINE and user.last_seen < cutoff:
                user.presence = PresenceStatus.AWAY
                transitioned.append(user.id)
    return transitioned


# ---------------------------------------------------------------------------
# Typing indicators
# ---------------------------------------------------------------------------

def set_typing(room_id: str, user_id: str) -> None:
    """Mark a user as currently typing in a room."""
    store = get_store()
    with store.lock():
        store.typing_indicators[room_id][user_id] = datetime.utcnow()


def clear_typing(room_id: str, user_id: str) -> None:
    """Clear a user's typing indicator."""
    store = get_store()
    with store.lock():
        store.typing_indicators[room_id].pop(user_id, None)


def get_typing_users(room_id: str, timeout_seconds: int = 5) -> list[str]:
    """
    Return user IDs currently typing in a room.
    Automatically cleans up stale indicators.
    """
    store = get_store()
    cutoff = datetime.utcnow() - timedelta(seconds=timeout_seconds)
    typing = store.typing_indicators.get(room_id, {})
    active = []
    stale = []
    for uid, timestamp in typing.items():
        if timestamp >= cutoff:
            active.append(uid)
        else:
            stale.append(uid)
    # Clean up stale
    for uid in stale:
        typing.pop(uid, None)
    return active


# ---------------------------------------------------------------------------
# Rate limiting
# ---------------------------------------------------------------------------

def check_rate_limit(
    action: str,
    user_id: str,
    *,
    max_requests: int = 30,
    window_seconds: int = 60,
) -> bool:
    """
    Check whether an action is within the rate limit.
    Returns True if allowed, raises RateLimitError if exceeded.
    """
    store = get_store()
    key = f"{action}:{user_id}"
    now = datetime.utcnow()

    with store.lock():
        entry = store.rate_limits.get(key)
        if entry is None:
            store.rate_limits[key] = RateLimitEntry(count=1, window_start=now)
            return True

        elapsed = (now - entry.window_start).total_seconds()
        if elapsed > window_seconds:
            # Reset window
            entry.count = 1
            entry.window_start = now
            return True

        if entry.count >= max_requests:
            remaining = window_seconds - elapsed
            raise RateLimitError(
                f"Rate limit exceeded for '{action}'. Try again in {remaining:.0f}s"
            )

        entry.count += 1
        return True


def get_rate_limit_info(action: str, user_id: str, window_seconds: int = 60) -> dict:
    """Return current rate limit state for an action/user pair."""
    store = get_store()
    key = f"{action}:{user_id}"
    entry = store.rate_limits.get(key)
    if entry is None:
        return {"count": 0, "remaining_seconds": 0}
    elapsed = (datetime.utcnow() - entry.window_start).total_seconds()
    return {
        "count": entry.count,
        "remaining_seconds": max(0, window_seconds - elapsed),
    }
