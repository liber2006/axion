//! Moderation: mute, ban, kick, word filtering, spam detection.

use chrono::{Duration, Utc, DateTime};

use crate::store::Store;
use crate::types::*;

fn require_privileged(store: &Store, room_id: &str, actor_id: &str) -> Result<(), String> {
    let room = store.rooms.get(room_id).ok_or("Room not found")?;
    let role = room.members.get(actor_id);
    if role != Some(&RoleLevel::Admin) && role != Some(&RoleLevel::Moderator) {
        return Err("Insufficient permissions".into());
    }
    Ok(())
}

fn cannot_target_higher(store: &Store, room_id: &str, actor_id: &str, target_id: &str) -> Result<(), String> {
    let room = match store.rooms.get(room_id) {
        Some(r) => r,
        None => return Ok(()),
    };
    let actor_level = room.members.get(actor_id).copied().unwrap_or(RoleLevel::Member);
    let target_level = room.members.get(target_id).copied().unwrap_or(RoleLevel::Member);
    if target_level >= actor_level {
        return Err("Cannot moderate a user of equal or higher rank".into());
    }
    Ok(())
}

// ---------------------------------------------------------------------------
// Mute / Unmute
// ---------------------------------------------------------------------------

pub fn mute_user(
    store: &mut Store,
    room_id: &str,
    actor_id: &str,
    target_id: &str,
    duration_minutes: i64,
) -> Result<DateTime<Utc>, String> {
    require_privileged(store, room_id, actor_id)?;
    cannot_target_higher(store, room_id, actor_id, target_id)?;

    let room = store.rooms.get(room_id).ok_or("Room not found")?;
    if !room.members.contains_key(target_id) {
        return Err("Target user is not in this room".into());
    }

    let target_name = store.users.get(target_id).map(|u| u.display_name.clone()).unwrap_or_default();
    let mute_until = Utc::now() + Duration::minutes(duration_minutes.max(1));

    store.rooms.get_mut(room_id).unwrap().muted_users.insert(target_id.to_string(), mute_until);

    let msg = format!("{target_name} has been muted for {duration_minutes} minutes");
    store.post_system_message(room_id, &msg);
    Ok(mute_until)
}

pub fn unmute_user(
    store: &mut Store,
    room_id: &str,
    actor_id: &str,
    target_id: &str,
) -> Result<(), String> {
    require_privileged(store, room_id, actor_id)?;
    let target_name = store.users.get(target_id).map(|u| u.display_name.clone()).unwrap_or_default();
    let room = store.rooms.get_mut(room_id).ok_or("Room not found")?;
    room.muted_users.remove(target_id);
    let msg = format!("{target_name} has been unmuted");
    store.post_system_message(room_id, &msg);
    Ok(())
}

// ---------------------------------------------------------------------------
// Kick
// ---------------------------------------------------------------------------

pub fn kick_user(
    store: &mut Store,
    room_id: &str,
    actor_id: &str,
    target_id: &str,
    reason: &str,
) -> Result<(), String> {
    require_privileged(store, room_id, actor_id)?;
    cannot_target_higher(store, room_id, actor_id, target_id)?;

    {
        let room = store.rooms.get(room_id).ok_or("Room not found")?;
        if !room.members.contains_key(target_id) {
            return Err("Target user is not in this room".into());
        }
        if target_id == room.owner_id {
            return Err("Cannot kick the room owner".into());
        }
    }

    let target_name = store.users.get(target_id).map(|u| u.display_name.clone()).unwrap_or_default();
    store.rooms.get_mut(room_id).unwrap().members.remove(target_id);

    let reason_str = if reason.is_empty() {
        String::new()
    } else {
        format!(" (reason: {reason})")
    };
    let msg = format!("{target_name} was kicked{reason_str}");
    store.post_system_message(room_id, &msg);
    Ok(())
}

// ---------------------------------------------------------------------------
// Ban / Unban
// ---------------------------------------------------------------------------

pub fn ban_user(
    store: &mut Store,
    room_id: &str,
    actor_id: &str,
    target_id: &str,
    reason: &str,
) -> Result<(), String> {
    require_privileged(store, room_id, actor_id)?;
    cannot_target_higher(store, room_id, actor_id, target_id)?;

    {
        let room = store.rooms.get(room_id).ok_or("Room not found")?;
        if target_id == room.owner_id {
            return Err("Cannot ban the room owner".into());
        }
    }

    let target_name = store.users.get(target_id).map(|u| u.display_name.clone()).unwrap_or_default();
    let room = store.rooms.get_mut(room_id).unwrap();
    room.members.remove(target_id);
    room.banned_users.insert(target_id.to_string());

    let reason_str = if reason.is_empty() {
        String::new()
    } else {
        format!(" (reason: {reason})")
    };
    let msg = format!("{target_name} was banned{reason_str}");
    store.post_system_message(room_id, &msg);
    Ok(())
}

pub fn unban_user(
    store: &mut Store,
    room_id: &str,
    actor_id: &str,
    target_id: &str,
) -> Result<(), String> {
    require_privileged(store, room_id, actor_id)?;
    let room = store.rooms.get_mut(room_id).ok_or("Room not found")?;
    room.banned_users.remove(target_id);
    let msg = format!("Ban lifted for user {target_id}");
    store.post_system_message(room_id, &msg);
    Ok(())
}

// ---------------------------------------------------------------------------
// Word filter
// ---------------------------------------------------------------------------

pub fn filter_content(store: &Store, content: &str) -> (String, bool) {
    let mut filtered = content.to_string();
    let mut was_filtered = false;
    for word in &store.word_filter {
        if filtered.to_lowercase().contains(&word.to_lowercase()) {
            let replacement = "*".repeat(word.len());
            // Case-insensitive replace
            let lower = filtered.to_lowercase();
            let word_lower = word.to_lowercase();
            let mut result = String::new();
            let mut start = 0;
            while let Some(pos) = lower[start..].find(&word_lower) {
                result.push_str(&filtered[start..start + pos]);
                result.push_str(&replacement);
                start += pos + word.len();
            }
            result.push_str(&filtered[start..]);
            filtered = result;
            was_filtered = true;
        }
    }
    (filtered, was_filtered)
}

pub fn add_filter_word(store: &mut Store, word: &str) {
    let lower = word.to_lowercase();
    if !store.word_filter.contains(&lower) {
        store.word_filter.push(lower);
    }
}

pub fn remove_filter_word(store: &mut Store, word: &str) {
    let lower = word.to_lowercase();
    store.word_filter.retain(|w| w != &lower);
}

pub fn get_filter_words(store: &Store) -> Vec<String> {
    store.word_filter.clone()
}

// ---------------------------------------------------------------------------
// Spam detection
// ---------------------------------------------------------------------------

pub fn detect_spam(_user_id: &str, content: &str) -> bool {
    // Excessive caps
    if content.len() > 20 {
        let upper_count = content.chars().filter(|c| c.is_uppercase()).count();
        if upper_count as f64 / content.len() as f64 > 0.7 {
            return true;
        }
    }

    // Repeated characters
    if content.len() > 10 {
        let chars: Vec<char> = content.chars().collect();
        for i in 0..chars.len().saturating_sub(5) {
            let segment: std::collections::HashSet<char> = chars[i..i + 6].iter().copied().collect();
            if segment.len() == 1 {
                return true;
            }
        }
    }

    // Long message without spaces
    if content.len() > 200 && !content.contains(' ') {
        return true;
    }

    false
}
