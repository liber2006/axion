//! Presence: online/away/offline tracking, typing indicators, rate limiting.

use chrono::{Duration, Utc};

use crate::store::Store;
use crate::types::*;

// ---------------------------------------------------------------------------
// Presence
// ---------------------------------------------------------------------------

pub fn set_presence(store: &mut Store, user_id: &str, status: PresenceStatus) -> Result<(), String> {
    let user = store.users.get_mut(user_id).ok_or("User not found")?;
    user.presence = status;
    user.last_seen = Utc::now();
    Ok(())
}

pub fn get_presence(store: &Store, user_id: &str) -> Result<PresenceStatus, String> {
    let user = store.users.get(user_id).ok_or("User not found")?;
    Ok(user.presence)
}

pub fn get_room_presence(store: &Store, room_id: &str) -> Result<Vec<(String, PresenceStatus)>, String> {
    let room = store.rooms.get(room_id).ok_or("Room not found")?;
    let mut result = Vec::new();
    for uid in room.members.keys() {
        if let Some(user) = store.users.get(uid) {
            result.push((uid.clone(), user.presence));
        }
    }
    Ok(result)
}

pub fn auto_away(store: &mut Store, timeout_minutes: i64) -> Vec<String> {
    let cutoff = Utc::now() - Duration::minutes(timeout_minutes);
    let mut transitioned = Vec::new();
    for user in store.users.values_mut() {
        if user.presence == PresenceStatus::Online && user.last_seen < cutoff {
            user.presence = PresenceStatus::Away;
            transitioned.push(user.id.clone());
        }
    }
    transitioned
}

// ---------------------------------------------------------------------------
// Typing indicators
// ---------------------------------------------------------------------------

pub fn set_typing(store: &mut Store, room_id: &str, user_id: &str) {
    store
        .get_typing_room(room_id)
        .insert(user_id.to_string(), Utc::now());
}

pub fn clear_typing(store: &mut Store, room_id: &str, user_id: &str) {
    store.get_typing_room(room_id).remove(user_id);
}

pub fn get_typing_users(store: &mut Store, room_id: &str, timeout_seconds: i64) -> Vec<String> {
    let cutoff = Utc::now() - Duration::seconds(timeout_seconds);
    let typing = store.get_typing_room(room_id);

    let mut active = Vec::new();
    let mut stale = Vec::new();
    for (uid, ts) in typing.iter() {
        if *ts >= cutoff {
            active.push(uid.clone());
        } else {
            stale.push(uid.clone());
        }
    }
    for uid in stale {
        typing.remove(&uid);
    }
    active
}

// ---------------------------------------------------------------------------
// Rate limiting
// ---------------------------------------------------------------------------

pub fn check_rate_limit(
    store: &mut Store,
    action: &str,
    user_id: &str,
    max_requests: u32,
    window_seconds: i64,
) -> Result<bool, String> {
    let key = format!("{action}:{user_id}");
    let now = Utc::now();

    let entry = store.rate_limits.entry(key).or_insert(RateLimitEntry {
        count: 0,
        window_start: now,
    });

    let elapsed = (now - entry.window_start).num_seconds();
    if elapsed > window_seconds {
        entry.count = 1;
        entry.window_start = now;
        return Ok(true);
    }

    if entry.count >= max_requests {
        let remaining = window_seconds - elapsed;
        return Err(format!(
            "Rate limit exceeded for '{action}'. Try again in {remaining}s"
        ));
    }

    entry.count += 1;
    Ok(true)
}

pub fn get_rate_limit_info(
    store: &Store,
    action: &str,
    user_id: &str,
    window_seconds: i64,
) -> (u32, i64) {
    let key = format!("{action}:{user_id}");
    match store.rate_limits.get(&key) {
        None => (0, 0),
        Some(entry) => {
            let elapsed = (Utc::now() - entry.window_start).num_seconds();
            (entry.count, (window_seconds - elapsed).max(0))
        }
    }
}
