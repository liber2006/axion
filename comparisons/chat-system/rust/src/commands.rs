//! Slash commands: /nick, /join, /leave, /whisper, /mute, /kick, /ban, and more.

use std::collections::HashMap;

use crate::store::Store;
use crate::types::*;
use crate::{messages, moderation, notifications, presence, rooms, users};

fn parse_command(raw: &str) -> Result<(String, Vec<String>), String> {
    if !raw.starts_with('/') {
        return Err("Not a command".into());
    }
    let parts: Vec<&str> = raw.trim().split_whitespace().collect();
    let command = parts[0][1..].to_lowercase();
    let args: Vec<String> = parts[1..].iter().map(|s| s.to_string()).collect();
    Ok((command, args))
}

pub fn execute(store: &mut Store, raw: &str, user_id: &str, current_room_id: &str) -> CommandResult {
    let (command, args) = match parse_command(raw) {
        Ok(r) => r,
        Err(_) => return CommandResult::err("Invalid command syntax"),
    };

    match command.as_str() {
        "nick" => cmd_nick(store, user_id, &args),
        "join" => cmd_join(store, user_id, &args),
        "leave" => cmd_leave(store, user_id, current_room_id),
        "whisper" | "w" => cmd_whisper(store, user_id, &args),
        "mute" => cmd_mute(store, user_id, current_room_id, &args),
        "unmute" => cmd_unmute(store, user_id, current_room_id, &args),
        "kick" => cmd_kick(store, user_id, current_room_id, &args),
        "ban" => cmd_ban(store, user_id, current_room_id, &args),
        "unban" => cmd_unban(store, user_id, current_room_id, &args),
        "topic" => cmd_topic(store, user_id, current_room_id, &args),
        "away" => cmd_away(store, user_id),
        "back" => cmd_back(store, user_id),
        "help" => cmd_help(),
        _ => CommandResult::err(format!("Unknown command: /{command}")),
    }
}

fn cmd_nick(store: &mut Store, user_id: &str, args: &[String]) -> CommandResult {
    if args.is_empty() {
        return CommandResult::err("Usage: /nick <new_name>");
    }
    let new_name = args.join(" ");
    if new_name.is_empty() || new_name.len() > 64 {
        return CommandResult::err("Display name must be 1-64 characters");
    }
    match users::update_profile(store, user_id, Some(&new_name), None, None) {
        Ok(_) => CommandResult::ok(format!("Display name changed to '{new_name}'")),
        Err(e) => CommandResult::err(e),
    }
}

fn cmd_join(store: &mut Store, user_id: &str, args: &[String]) -> CommandResult {
    if args.is_empty() {
        return CommandResult::err("Usage: /join <room_name>");
    }
    let room_name = &args[0];
    let room_id = match rooms::get_room_by_name(store, room_name) {
        Some(r) => r.id.clone(),
        None => return CommandResult::err(format!("Room '{room_name}' not found")),
    };
    match rooms::join_room(store, &room_id, user_id) {
        Ok(_) => {
            let mut data = HashMap::new();
            data.insert("room_id".to_string(), room_id);
            CommandResult::ok_with_data(format!("Joined #{room_name}"), data)
        }
        Err(e) => CommandResult::err(e),
    }
}

fn cmd_leave(store: &mut Store, user_id: &str, room_id: &str) -> CommandResult {
    match rooms::leave_room(store, room_id, user_id) {
        Ok(_) => CommandResult::ok("You left the room"),
        Err(e) => CommandResult::err(e),
    }
}

fn cmd_whisper(store: &mut Store, user_id: &str, args: &[String]) -> CommandResult {
    if args.len() < 2 {
        return CommandResult::err("Usage: /whisper <username> <message>");
    }
    let target_username = &args[0];
    let content = args[1..].join(" ");

    let target_id = match users::get_user_by_username(store, target_username) {
        Some(u) => u.id.clone(),
        None => return CommandResult::err(format!("User '{target_username}' not found")),
    };
    let target_display = store.users.get(&target_id).unwrap().display_name.clone();

    let dm_room_name = dm_room_name_for(user_id, &target_id);
    let dm_room_id = match rooms::get_room_by_name(store, &dm_room_name) {
        Some(r) => r.id.clone(),
        None => {
            let r = rooms::create_room(store, &dm_room_name, user_id, "", RoomVisibility::Private).unwrap();
            let rid = r.id.clone();
            // Add target directly (bypass invite requirement for DMs)
            store.rooms.get_mut(&rid).unwrap().members.insert(target_id.clone(), RoleLevel::Member);
            rid
        }
    };

    match messages::send_message(store, &dm_room_id, user_id, &content, MessageType::Text, None) {
        Ok(msg) => {
            notifications::notify_dm(store, &target_id, user_id, &dm_room_id, &msg.id);
            let mut data = HashMap::new();
            data.insert("message_id".to_string(), msg.id);
            CommandResult::ok_with_data(format!("Whisper sent to {target_display}"), data)
        }
        Err(e) => CommandResult::err(e),
    }
}

fn cmd_mute(store: &mut Store, user_id: &str, room_id: &str, args: &[String]) -> CommandResult {
    if args.is_empty() {
        return CommandResult::err("Usage: /mute <username> [minutes]");
    }
    let target_id = match users::get_user_by_username(store, &args[0]) {
        Some(u) => u.id.clone(),
        None => return CommandResult::err(format!("User '{}' not found", args[0])),
    };
    let target_name = store.users.get(&target_id).unwrap().display_name.clone();
    let duration: i64 = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(10);
    match moderation::mute_user(store, room_id, user_id, &target_id, duration) {
        Ok(until) => CommandResult::ok(format!("{target_name} muted until {until}")),
        Err(e) => CommandResult::err(e),
    }
}

fn cmd_unmute(store: &mut Store, user_id: &str, room_id: &str, args: &[String]) -> CommandResult {
    if args.is_empty() {
        return CommandResult::err("Usage: /unmute <username>");
    }
    let target_id = match users::get_user_by_username(store, &args[0]) {
        Some(u) => u.id.clone(),
        None => return CommandResult::err(format!("User '{}' not found", args[0])),
    };
    let target_name = store.users.get(&target_id).unwrap().display_name.clone();
    match moderation::unmute_user(store, room_id, user_id, &target_id) {
        Ok(_) => CommandResult::ok(format!("{target_name} unmuted")),
        Err(e) => CommandResult::err(e),
    }
}

fn cmd_kick(store: &mut Store, user_id: &str, room_id: &str, args: &[String]) -> CommandResult {
    if args.is_empty() {
        return CommandResult::err("Usage: /kick <username> [reason]");
    }
    let target_id = match users::get_user_by_username(store, &args[0]) {
        Some(u) => u.id.clone(),
        None => return CommandResult::err(format!("User '{}' not found", args[0])),
    };
    let target_name = store.users.get(&target_id).unwrap().display_name.clone();
    let reason = if args.len() > 1 { args[1..].join(" ") } else { String::new() };
    match moderation::kick_user(store, room_id, user_id, &target_id, &reason) {
        Ok(_) => CommandResult::ok(format!("{target_name} kicked")),
        Err(e) => CommandResult::err(e),
    }
}

fn cmd_ban(store: &mut Store, user_id: &str, room_id: &str, args: &[String]) -> CommandResult {
    if args.is_empty() {
        return CommandResult::err("Usage: /ban <username> [reason]");
    }
    let target_id = match users::get_user_by_username(store, &args[0]) {
        Some(u) => u.id.clone(),
        None => return CommandResult::err(format!("User '{}' not found", args[0])),
    };
    let target_name = store.users.get(&target_id).unwrap().display_name.clone();
    let reason = if args.len() > 1 { args[1..].join(" ") } else { String::new() };
    match moderation::ban_user(store, room_id, user_id, &target_id, &reason) {
        Ok(_) => CommandResult::ok(format!("{target_name} banned")),
        Err(e) => CommandResult::err(e),
    }
}

fn cmd_unban(store: &mut Store, user_id: &str, room_id: &str, args: &[String]) -> CommandResult {
    if args.is_empty() {
        return CommandResult::err("Usage: /unban <username>");
    }
    let target_id = match users::get_user_by_username(store, &args[0]) {
        Some(u) => u.id.clone(),
        None => return CommandResult::err(format!("User '{}' not found", args[0])),
    };
    let target_name = store.users.get(&target_id).unwrap().display_name.clone();
    match moderation::unban_user(store, room_id, user_id, &target_id) {
        Ok(_) => CommandResult::ok(format!("{target_name} unbanned")),
        Err(e) => CommandResult::err(e),
    }
}

fn cmd_topic(store: &mut Store, user_id: &str, room_id: &str, args: &[String]) -> CommandResult {
    if args.is_empty() {
        return CommandResult::err("Usage: /topic <text>");
    }
    let topic = args.join(" ");
    match rooms::set_topic(store, room_id, user_id, &topic) {
        Ok(_) => CommandResult::ok(format!("Topic set to: {topic}")),
        Err(e) => CommandResult::err(e),
    }
}

fn cmd_away(store: &mut Store, user_id: &str) -> CommandResult {
    match presence::set_presence(store, user_id, PresenceStatus::Away) {
        Ok(_) => CommandResult::ok("You are now away"),
        Err(e) => CommandResult::err(e),
    }
}

fn cmd_back(store: &mut Store, user_id: &str) -> CommandResult {
    match presence::set_presence(store, user_id, PresenceStatus::Online) {
        Ok(_) => CommandResult::ok("You are now online"),
        Err(e) => CommandResult::err(e),
    }
}

fn cmd_help() -> CommandResult {
    let help = [
        "Available commands:",
        "  /nick <name> - Change your display name",
        "  /join <room> - Join a room",
        "  /leave - Leave the current room",
        "  /whisper <user> <msg> - Send a private message",
        "  /mute <user> [min] - Mute a user",
        "  /unmute <user> - Unmute a user",
        "  /kick <user> [reason] - Kick a user",
        "  /ban <user> [reason] - Ban a user",
        "  /unban <user> - Unban a user",
        "  /topic <text> - Set room topic",
        "  /away - Set status to away",
        "  /back - Set status to online",
        "  /help - Show this help",
    ]
    .join("\n");
    CommandResult::ok(help)
}

fn dm_room_name_for(a: &str, b: &str) -> String {
    let mut pair = [a, b];
    pair.sort();
    format!("dm-{}-{}", pair[0], pair[1])
}
