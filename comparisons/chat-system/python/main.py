"""
Real-time Chat System - Python Implementation

Demonstrates a complete chat system with rooms, users, messaging,
moderation, slash commands, notifications, and presence tracking.

All state is held in-memory (see store.py). In production this would
be backed by PostgreSQL + Redis with WebSocket transport.
"""

from __future__ import annotations

import json
from datetime import datetime

import users
import rooms
import messages
import commands
import moderation
import notifications
import presence
from store import (
    MessageType, RoomVisibility, PresenceStatus, NotificationType,
    get_store, reset_store,
)


def _ts(dt: datetime) -> str:
    return dt.strftime("%H:%M:%S")


def _print_msg(msg):
    sender = get_store().users.get(msg.sender_id)
    name = sender.display_name if sender else msg.sender_id
    tag = f"[{msg.message_type.value}]" if msg.message_type != MessageType.TEXT else ""
    edited = " (edited)" if msg.edited_at else ""
    print(f"  [{_ts(msg.created_at)}] {name}{tag}: {msg.content}{edited}")
    if msg.reactions:
        rxns = " ".join(f"{e}({len(uids)})" for e, uids in msg.reactions.items())
        print(f"           reactions: {rxns}")


def main() -> None:
    """Run a full demo of the chat system."""
    reset_store()
    print("=" * 60)
    print("  Real-time Chat System - Python Demo")
    print("=" * 60)

    # ── Register users ────────────────────────────────────────
    print("\n── Registering users ──")
    alice = users.register("alice", "password123", "Alice")
    bob = users.register("bob", "password123", "Bob")
    charlie = users.register("charlie", "password123", "Charlie")
    print(f"  Registered: {alice.display_name}, {bob.display_name}, {charlie.display_name}")

    # ── Login ─────────────────────────────────────────────────
    print("\n── Logging in ──")
    alice, alice_token = users.login("alice", "password123")
    bob, bob_token = users.login("bob", "password123")
    charlie, charlie_token = users.login("charlie", "password123")
    print(f"  Online: {[u.display_name for u in users.list_online_users()]}")

    # ── Create rooms ──────────────────────────────────────────
    print("\n── Creating rooms ──")
    general = rooms.create_room("general", alice.id, topic="General chat")
    dev = rooms.create_room("dev", alice.id, topic="Development discussion")
    secret = rooms.create_room(
        "secret", alice.id,
        topic="Private room", visibility=RoomVisibility.PRIVATE,
    )
    print(f"  Public rooms: {[r.name for r in rooms.list_rooms()]}")
    print(f"  All rooms: {[r.name for r in rooms.list_rooms(include_private=True)]}")

    # ── Join rooms ────────────────────────────────────────────
    print("\n── Joining rooms ──")
    rooms.join_room(general.id, bob.id)
    rooms.join_room(general.id, charlie.id)
    rooms.join_room(dev.id, bob.id)
    rooms.invite_user(secret.id, alice.id, bob.id)
    print(f"  #general members: {list(rooms.get_members(general.id).keys())}")

    # ── Send messages ─────────────────────────────────────────
    print("\n── Messaging ──")
    msg1 = messages.send_message(general.id, alice.id, "Hello everyone! Welcome to #general")
    msg2 = messages.send_message(general.id, bob.id, "Hey Alice! How's it going?")
    msg3 = messages.send_message(general.id, charlie.id, "Hi all! @alice great room")
    _print_msg(msg1)
    _print_msg(msg2)
    _print_msg(msg3)

    # ── Mention notifications ─────────────────────────────────
    print("\n── Notifications ──")
    notifications.notify_mentions(msg3.content, general.id, msg3.id, charlie.id)
    alice_notifs = notifications.get_notifications(alice.id, unread_only=True)
    print(f"  Alice has {len(alice_notifs)} unread notification(s)")
    for n in alice_notifs:
        print(f"    [{n.notification_type.value}] {n.content}")

    # ── Edit / delete messages ────────────────────────────────
    print("\n── Edit & delete ──")
    messages.edit_message(msg2.id, bob.id, "Hey Alice! How's it going? (updated)")
    _print_msg(messages.get_message(msg2.id))
    messages.delete_message(msg1.id, alice.id)
    print(f"  Deleted message content: '{messages.get_message(msg1.id).content}'")

    # ── Reactions ─────────────────────────────────────────────
    print("\n── Reactions ──")
    messages.add_reaction(msg3.id, alice.id, "👍")
    messages.add_reaction(msg3.id, bob.id, "👍")
    messages.add_reaction(msg3.id, alice.id, "❤️")
    _print_msg(messages.get_message(msg3.id))

    # ── Pin messages ──────────────────────────────────────────
    print("\n── Pinned messages ──")
    messages.pin_message(msg3.id, alice.id)
    pinned = messages.get_pinned_messages(general.id)
    print(f"  Pinned in #general: {len(pinned)} message(s)")

    # ── Read receipts ─────────────────────────────────────────
    print("\n── Read receipts ──")
    messages.mark_read(msg3.id, alice.id)
    messages.mark_read(msg3.id, bob.id)
    msg3_obj = messages.get_message(msg3.id)
    print(f"  Message read by: {msg3_obj.read_by}")

    # ── Message history & search ──────────────────────────────
    print("\n── History & search ──")
    history, total = messages.get_room_history(general.id, page=1, page_size=10)
    print(f"  #general history ({total} total):")
    for m in history:
        _print_msg(m)

    results, count = messages.search_messages(general.id, "alice")
    print(f"  Search 'alice': {count} result(s)")

    # ── Slash commands ────────────────────────────────────────
    print("\n── Slash commands ──")
    result = commands.execute("/nick Alice Wonderland", alice.id, general.id)
    print(f"  /nick: {result.message}")

    result = commands.execute("/topic Welcome to the general channel!", alice.id, general.id)
    print(f"  /topic: {result.message}")

    result = commands.execute("/whisper bob Hey, secret message!", alice.id, general.id)
    print(f"  /whisper: {result.message}")

    result = commands.execute("/away", bob.id, general.id)
    print(f"  /away: {result.message}")
    print(f"    Bob's presence: {users.get_user(bob.id).presence.value}")

    result = commands.execute("/back", bob.id, general.id)
    print(f"  /back: {result.message}")

    result = commands.execute("/help", alice.id, general.id)
    print(f"  /help:\n{result.message}")

    # ── Moderation ────────────────────────────────────────────
    print("\n── Moderation ──")

    # Word filter
    filtered, was_filtered = moderation.filter_content("This is spam content with badword")
    print(f"  Word filter: '{filtered}' (filtered={was_filtered})")

    # Spam detection
    is_spam = moderation.detect_spam(charlie.id, "AAAAAABBBBBBCCCCCC THIS IS ALL CAPS SPAM MESSAGE!!!!")
    print(f"  Spam detection (caps): {is_spam}")

    # Mute
    result = commands.execute("/mute charlie 5", alice.id, general.id)
    print(f"  /mute: {result.message}")

    try:
        messages.send_message(general.id, charlie.id, "I'm muted!")
    except Exception as exc:
        print(f"  Muted user tried to send: {exc}")

    commands.execute("/unmute charlie", alice.id, general.id)

    # Kick
    commands.execute("/kick charlie Testing kick", alice.id, general.id)
    print(f"  #general members after kick: {list(rooms.get_members(general.id).keys())}")

    # Ban
    rooms.join_room(general.id, charlie.id)
    commands.execute("/ban charlie Repeated violations", alice.id, general.id)
    print(f"  #general banned: {get_store().rooms[general.id].banned_users}")

    try:
        rooms.join_room(general.id, charlie.id)
    except Exception as exc:
        print(f"  Banned user tried to join: {exc}")

    # ── Typing indicators ─────────────────────────────────────
    print("\n── Typing indicators ──")
    presence.set_typing(general.id, alice.id)
    presence.set_typing(general.id, bob.id)
    typing = presence.get_typing_users(general.id)
    print(f"  Typing in #general: {typing}")
    presence.clear_typing(general.id, alice.id)
    typing = presence.get_typing_users(general.id)
    print(f"  After clear: {typing}")

    # ── Rate limiting ─────────────────────────────────────────
    print("\n── Rate limiting ──")
    for i in range(5):
        presence.check_rate_limit("send_message", alice.id, max_requests=5, window_seconds=60)
    try:
        presence.check_rate_limit("send_message", alice.id, max_requests=5, window_seconds=60)
    except presence.RateLimitError as exc:
        print(f"  Rate limited: {exc}")

    info = presence.get_rate_limit_info("send_message", alice.id)
    print(f"  Rate limit info: {info}")

    # ── File sharing metadata ─────────────────────────────────
    print("\n── File sharing ──")
    file_msg = messages.send_message(
        dev.id, bob.id, "Check out this design doc",
        message_type=MessageType.FILE,
        file_metadata={
            "filename": "design.pdf",
            "size_bytes": 1_024_000,
            "mime_type": "application/pdf",
            "url": "https://files.example.com/design.pdf",
        },
    )
    _print_msg(file_msg)
    print(f"  File metadata: {json.dumps(file_msg.file_metadata, indent=2)}")

    # ── Room presence ─────────────────────────────────────────
    print("\n── Room presence ──")
    room_pres = presence.get_room_presence(general.id)
    store = get_store()
    for uid, status in room_pres.items():
        u = store.users[uid]
        print(f"  {u.display_name}: {status.value}")

    # ── Logout ────────────────────────────────────────────────
    print("\n── Logging out ──")
    users.logout(alice_token)
    users.logout(bob_token)
    users.logout(charlie_token)
    print(f"  Online after logout: {[u.display_name for u in users.list_online_users()]}")

    print("\n" + "=" * 60)
    print("  Demo complete!")
    print("=" * 60)


if __name__ == "__main__":
    main()
