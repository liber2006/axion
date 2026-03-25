"""
Slash commands: /nick, /join, /leave, /whisper, /mute, /kick, /ban, and more.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import users
import rooms
import messages
import moderation
import notifications
import store
from store import (
    MessageType, NotificationType, RoomVisibility, PresenceStatus,
    get_store,
)
from presence import set_presence


@dataclass
class CommandResult:
    """Result of executing a slash command."""
    success: bool
    message: str
    data: Optional[dict] = None


class CommandError(Exception):
    """Error during command execution."""


def parse_command(raw: str) -> tuple[str, list[str]]:
    """Parse a slash command string into (command_name, args)."""
    if not raw.startswith("/"):
        raise CommandError("Not a command")
    parts = raw.strip().split(maxsplit=-1)
    command = parts[0][1:].lower()  # strip leading '/'
    args = parts[1:] if len(parts) > 1 else []
    return command, args


def execute(raw: str, user_id: str, current_room_id: str) -> CommandResult:
    """
    Parse and execute a slash command.
    Returns a CommandResult with the outcome.
    """
    try:
        command, args = parse_command(raw)
    except CommandError:
        return CommandResult(False, "Invalid command syntax")

    handler = _COMMANDS.get(command)
    if handler is None:
        return CommandResult(False, f"Unknown command: /{command}")

    try:
        return handler(user_id, current_room_id, args)
    except Exception as exc:
        return CommandResult(False, str(exc))


# ---------------------------------------------------------------------------
# Command handlers
# ---------------------------------------------------------------------------

def _cmd_nick(user_id: str, room_id: str, args: list[str]) -> CommandResult:
    """/nick <new_name> - Change your display name."""
    if not args:
        return CommandResult(False, "Usage: /nick <new_name>")
    new_name = " ".join(args)
    if len(new_name) < 1 or len(new_name) > 64:
        return CommandResult(False, "Display name must be 1-64 characters")
    users.update_profile(user_id, display_name=new_name)
    return CommandResult(True, f"Display name changed to '{new_name}'")


def _cmd_join(user_id: str, room_id: str, args: list[str]) -> CommandResult:
    """/join <room_name> - Join a room."""
    if not args:
        return CommandResult(False, "Usage: /join <room_name>")
    room_name = args[0]
    room = rooms.get_room_by_name(room_name)
    if room is None:
        return CommandResult(False, f"Room '{room_name}' not found")
    rooms.join_room(room.id, user_id)
    return CommandResult(True, f"Joined #{room.name}", {"room_id": room.id})


def _cmd_leave(user_id: str, room_id: str, args: list[str]) -> CommandResult:
    """/leave - Leave the current room."""
    rooms.leave_room(room_id, user_id)
    return CommandResult(True, "You left the room")


def _cmd_whisper(user_id: str, room_id: str, args: list[str]) -> CommandResult:
    """/whisper <username> <message> - Send a private message."""
    if len(args) < 2:
        return CommandResult(False, "Usage: /whisper <username> <message>")
    target_username = args[0]
    content = " ".join(args[1:])

    target = users.get_user_by_username(target_username)
    if target is None:
        return CommandResult(False, f"User '{target_username}' not found")

    # Create or find DM room
    store = get_store()
    dm_room_name = _dm_room_name(user_id, target.id)
    dm_room = rooms.get_room_by_name(dm_room_name)
    if dm_room is None:
        dm_room = rooms.create_room(
            dm_room_name, user_id, visibility=RoomVisibility.PRIVATE,
        )
        # Add target directly (bypass invite requirement for DMs)
        dm_room.members[target.id] = store.RoleLevel.MEMBER

    msg = messages.send_message(dm_room.id, user_id, content)
    notifications.notify_dm(target.id, user_id, dm_room.id, msg.id)
    return CommandResult(True, f"Whisper sent to {target.display_name}", {"message_id": msg.id})


def _cmd_mute(user_id: str, room_id: str, args: list[str]) -> CommandResult:
    """/mute <username> [minutes] - Mute a user in the current room."""
    if not args:
        return CommandResult(False, "Usage: /mute <username> [minutes]")
    target = users.get_user_by_username(args[0])
    if target is None:
        return CommandResult(False, f"User '{args[0]}' not found")
    duration = int(args[1]) if len(args) > 1 else 10
    until = moderation.mute_user(room_id, user_id, target.id, duration)
    return CommandResult(True, f"{target.display_name} muted until {until.isoformat()}")


def _cmd_unmute(user_id: str, room_id: str, args: list[str]) -> CommandResult:
    """/unmute <username> - Unmute a user."""
    if not args:
        return CommandResult(False, "Usage: /unmute <username>")
    target = users.get_user_by_username(args[0])
    if target is None:
        return CommandResult(False, f"User '{args[0]}' not found")
    moderation.unmute_user(room_id, user_id, target.id)
    return CommandResult(True, f"{target.display_name} unmuted")


def _cmd_kick(user_id: str, room_id: str, args: list[str]) -> CommandResult:
    """/kick <username> [reason] - Kick a user from the room."""
    if not args:
        return CommandResult(False, "Usage: /kick <username> [reason]")
    target = users.get_user_by_username(args[0])
    if target is None:
        return CommandResult(False, f"User '{args[0]}' not found")
    reason = " ".join(args[1:]) if len(args) > 1 else ""
    moderation.kick_user(room_id, user_id, target.id, reason)
    return CommandResult(True, f"{target.display_name} kicked")


def _cmd_ban(user_id: str, room_id: str, args: list[str]) -> CommandResult:
    """/ban <username> [reason] - Ban a user from the room."""
    if not args:
        return CommandResult(False, "Usage: /ban <username> [reason]")
    target = users.get_user_by_username(args[0])
    if target is None:
        return CommandResult(False, f"User '{args[0]}' not found")
    reason = " ".join(args[1:]) if len(args) > 1 else ""
    moderation.ban_user(room_id, user_id, target.id, reason)
    return CommandResult(True, f"{target.display_name} banned")


def _cmd_unban(user_id: str, room_id: str, args: list[str]) -> CommandResult:
    """/unban <username> - Unban a user."""
    if not args:
        return CommandResult(False, "Usage: /unban <username>")
    target = users.get_user_by_username(args[0])
    if target is None:
        return CommandResult(False, f"User '{args[0]}' not found")
    moderation.unban_user(room_id, user_id, target.id)
    return CommandResult(True, f"{target.display_name} unbanned")


def _cmd_topic(user_id: str, room_id: str, args: list[str]) -> CommandResult:
    """/topic <text> - Set the room topic."""
    if not args:
        return CommandResult(False, "Usage: /topic <text>")
    topic = " ".join(args)
    rooms.set_topic(room_id, user_id, topic)
    return CommandResult(True, f"Topic set to: {topic}")


def _cmd_away(user_id: str, room_id: str, args: list[str]) -> CommandResult:
    """/away - Set your status to away."""
    set_presence(user_id, PresenceStatus.AWAY)
    return CommandResult(True, "You are now away")


def _cmd_back(user_id: str, room_id: str, args: list[str]) -> CommandResult:
    """/back - Set your status to online."""
    set_presence(user_id, PresenceStatus.ONLINE)
    return CommandResult(True, "You are now online")


def _cmd_help(user_id: str, room_id: str, args: list[str]) -> CommandResult:
    """/help - Show available commands."""
    lines = ["Available commands:"]
    for name, handler in sorted(_COMMANDS.items()):
        doc = (handler.__doc__ or "").strip()
        lines.append(f"  /{name} - {doc}")
    return CommandResult(True, "\n".join(lines))


# ---------------------------------------------------------------------------
# Command registry
# ---------------------------------------------------------------------------

_COMMANDS: dict[str, callable] = {
    "nick": _cmd_nick,
    "join": _cmd_join,
    "leave": _cmd_leave,
    "whisper": _cmd_whisper,
    "w": _cmd_whisper,
    "mute": _cmd_mute,
    "unmute": _cmd_unmute,
    "kick": _cmd_kick,
    "ban": _cmd_ban,
    "unban": _cmd_unban,
    "topic": _cmd_topic,
    "away": _cmd_away,
    "back": _cmd_back,
    "help": _cmd_help,
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _dm_room_name(user_id_a: str, user_id_b: str) -> str:
    """Generate a deterministic DM room name."""
    pair = sorted([user_id_a, user_id_b])
    return f"dm-{pair[0]}-{pair[1]}"
