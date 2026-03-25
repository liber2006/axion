//! Messaging: send, edit, delete, history, search, reactions, pins, read receipts.

use chrono::Utc;
use std::collections::{HashMap, HashSet};

use crate::store::Store;
use crate::types::*;

pub fn send_message(
    store: &mut Store,
    room_id: &str,
    sender_id: &str,
    content: &str,
    message_type: MessageType,
    file_metadata: Option<FileMetadata>,
) -> Result<Message, String> {
    {
        let room = store.rooms.get(room_id).ok_or("Room not found")?;
        if !room.members.contains_key(sender_id) {
            return Err("You are not a member of this room".into());
        }
        if let Some(mute_until) = room.muted_users.get(sender_id) {
            if Utc::now() < *mute_until {
                return Err("You are muted in this room".into());
            }
        }
    }

    if content.is_empty() && message_type == MessageType::Text {
        return Err("Message content cannot be empty".into());
    }

    let msg_id = store.gen_id();
    let mut read_by = HashSet::new();
    read_by.insert(sender_id.to_string());

    let msg = Message {
        id: msg_id.clone(),
        room_id: room_id.to_string(),
        sender_id: sender_id.to_string(),
        content: content.to_string(),
        message_type,
        created_at: Utc::now(),
        edited_at: None,
        is_deleted: false,
        file_metadata,
        reactions: HashMap::new(),
        read_by,
    };

    store.messages.insert(msg_id.clone(), msg.clone());
    store.get_room_messages(room_id).push(msg_id);
    Ok(msg)
}

pub fn edit_message(
    store: &mut Store,
    message_id: &str,
    user_id: &str,
    new_content: &str,
) -> Result<Message, String> {
    let msg = store.messages.get_mut(message_id).ok_or("Message not found")?;
    if msg.sender_id != user_id {
        return Err("You can only edit your own messages".into());
    }
    if msg.is_deleted {
        return Err("Cannot edit a deleted message".into());
    }
    if msg.message_type == MessageType::System {
        return Err("Cannot edit system messages".into());
    }
    if new_content.is_empty() {
        return Err("Message content cannot be empty".into());
    }

    msg.content = new_content.to_string();
    msg.edited_at = Some(Utc::now());
    Ok(msg.clone())
}

pub fn delete_message(
    store: &mut Store,
    message_id: &str,
    user_id: &str,
) -> Result<Message, String> {
    let (sender_id, room_id, is_deleted) = {
        let msg = store.messages.get(message_id).ok_or("Message not found")?;
        (msg.sender_id.clone(), msg.room_id.clone(), msg.is_deleted)
    };
    if is_deleted {
        return Err("Message is already deleted".into());
    }

    let is_sender = sender_id == user_id;
    let is_privileged = store.rooms.get(&room_id).map_or(false, |r| {
        matches!(
            r.members.get(user_id),
            Some(RoleLevel::Admin) | Some(RoleLevel::Moderator)
        )
    });

    if !is_sender && !is_privileged {
        return Err("Insufficient permissions to delete this message".into());
    }

    let msg = store.messages.get_mut(message_id).unwrap();
    msg.is_deleted = true;
    msg.content = "[deleted]".to_string();
    Ok(msg.clone())
}

pub fn get_message<'a>(store: &'a Store, message_id: &str) -> Option<&'a Message> {
    store.messages.get(message_id)
}

pub fn get_room_history<'a>(
    store: &'a Store,
    room_id: &str,
    page: usize,
    page_size: usize,
) -> (Vec<&'a Message>, usize) {
    let msg_ids = match store.room_messages.get(room_id) {
        Some(ids) => ids,
        None => return (Vec::new(), 0),
    };
    let total = msg_ids.len();
    let start = total.saturating_sub(page * page_size);
    let end = total.saturating_sub((page - 1) * page_size);

    let messages: Vec<&Message> = msg_ids[start..end]
        .iter()
        .filter_map(|id| store.messages.get(id))
        .collect();

    (messages, total)
}

pub fn search_messages<'a>(
    store: &'a Store,
    room_id: &str,
    query: &str,
    page: usize,
    page_size: usize,
) -> (Vec<&'a Message>, usize) {
    let msg_ids = match store.room_messages.get(room_id) {
        Some(ids) => ids,
        None => return (Vec::new(), 0),
    };

    let query_lower = query.to_lowercase();
    let matching: Vec<&Message> = msg_ids
        .iter()
        .filter_map(|id| store.messages.get(id))
        .filter(|m| !m.is_deleted && m.content.to_lowercase().contains(&query_lower))
        .collect();

    let total = matching.len();
    let start = (page - 1) * page_size;
    let end = (start + page_size).min(total);
    let page_results = if start < total {
        matching[start..end].to_vec()
    } else {
        Vec::new()
    };

    (page_results, total)
}

pub fn add_reaction(
    store: &mut Store,
    message_id: &str,
    user_id: &str,
    emoji: &str,
) -> Result<(), String> {
    let msg = store.messages.get_mut(message_id).ok_or("Message not found")?;
    if msg.is_deleted {
        return Err("Cannot react to a deleted message".into());
    }
    if emoji.is_empty() || emoji.len() > 32 {
        return Err("Invalid emoji".into());
    }
    msg.reactions
        .entry(emoji.to_string())
        .or_insert_with(HashSet::new)
        .insert(user_id.to_string());
    Ok(())
}

pub fn remove_reaction(
    store: &mut Store,
    message_id: &str,
    user_id: &str,
    emoji: &str,
) -> Result<(), String> {
    let msg = store.messages.get_mut(message_id).ok_or("Message not found")?;
    if let Some(users) = msg.reactions.get_mut(emoji) {
        users.remove(user_id);
        if users.is_empty() {
            msg.reactions.remove(emoji);
        }
    }
    Ok(())
}

pub fn pin_message(
    store: &mut Store,
    message_id: &str,
    user_id: &str,
) -> Result<(), String> {
    let room_id = {
        let msg = store.messages.get(message_id).ok_or("Message not found")?;
        msg.room_id.clone()
    };
    let room = store.rooms.get_mut(&room_id).ok_or("Room not found")?;
    let role = room.members.get(user_id);
    if role != Some(&RoleLevel::Admin) && role != Some(&RoleLevel::Moderator) {
        return Err("Only admins and moderators can pin messages".into());
    }
    if room.pinned_message_ids.contains(&message_id.to_string()) {
        return Err("Message is already pinned".into());
    }
    if room.pinned_message_ids.len() >= room.max_pinned {
        return Err("Maximum pinned messages reached".into());
    }
    room.pinned_message_ids.push(message_id.to_string());
    Ok(())
}

pub fn unpin_message(
    store: &mut Store,
    message_id: &str,
    user_id: &str,
) -> Result<(), String> {
    let room_id = {
        let msg = store.messages.get(message_id).ok_or("Message not found")?;
        msg.room_id.clone()
    };
    let room = store.rooms.get_mut(&room_id).ok_or("Room not found")?;
    let role = room.members.get(user_id);
    if role != Some(&RoleLevel::Admin) && role != Some(&RoleLevel::Moderator) {
        return Err("Only admins and moderators can unpin messages".into());
    }
    let pos = room
        .pinned_message_ids
        .iter()
        .position(|id| id == message_id)
        .ok_or("Message is not pinned")?;
    room.pinned_message_ids.remove(pos);
    Ok(())
}

pub fn get_pinned_messages<'a>(store: &'a Store, room_id: &str) -> Result<Vec<&'a Message>, String> {
    let room = store.rooms.get(room_id).ok_or("Room not found")?;
    Ok(room
        .pinned_message_ids
        .iter()
        .filter_map(|id| store.messages.get(id))
        .collect())
}

pub fn mark_read(store: &mut Store, message_id: &str, user_id: &str) -> Result<(), String> {
    let msg = store.messages.get_mut(message_id).ok_or("Message not found")?;
    msg.read_by.insert(user_id.to_string());
    Ok(())
}

pub fn mark_room_read(store: &mut Store, room_id: &str, user_id: &str) -> usize {
    let msg_ids: Vec<String> = store
        .room_messages
        .get(room_id)
        .cloned()
        .unwrap_or_default();
    let mut count = 0;
    for mid in &msg_ids {
        if let Some(msg) = store.messages.get_mut(mid) {
            if !msg.read_by.contains(user_id) {
                msg.read_by.insert(user_id.to_string());
                count += 1;
            }
        }
    }
    count
}
