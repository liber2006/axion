//! Notifications: mentions, DMs, invites, system alerts.

use chrono::Utc;

use crate::store::Store;
use crate::types::*;

pub fn create_notification(
    store: &mut Store,
    user_id: &str,
    notification_type: NotificationType,
    content: &str,
    room_id: &str,
    message_id: &str,
    from_user_id: &str,
) -> Notification {
    let notif_id = store.gen_id();
    let notif = Notification {
        id: notif_id,
        user_id: user_id.to_string(),
        notification_type,
        content: content.to_string(),
        room_id: room_id.to_string(),
        message_id: message_id.to_string(),
        from_user_id: from_user_id.to_string(),
        created_at: Utc::now(),
        is_read: false,
    };
    store.get_user_notifications(user_id).push(notif.clone());
    notif
}

pub fn get_notifications<'a>(store: &'a Store, user_id: &str, unread_only: bool, limit: usize) -> Vec<&'a Notification> {
    let notifs = match store.notifications.get(user_id) {
        Some(n) => n,
        None => return Vec::new(),
    };
    let filtered: Vec<&Notification> = if unread_only {
        notifs.iter().filter(|n| !n.is_read).collect()
    } else {
        notifs.iter().collect()
    };
    let len = filtered.len();
    let start = len.saturating_sub(limit);
    filtered[start..].to_vec()
}

pub fn mark_notification_read(store: &mut Store, notification_id: &str, user_id: &str) -> Result<(), String> {
    let notifs = store.get_user_notifications(user_id);
    for n in notifs.iter_mut() {
        if n.id == notification_id {
            n.is_read = true;
            return Ok(());
        }
    }
    Err("Notification not found".into())
}

pub fn mark_all_read(store: &mut Store, user_id: &str) -> usize {
    let notifs = store.get_user_notifications(user_id);
    let mut count = 0;
    for n in notifs.iter_mut() {
        if !n.is_read {
            n.is_read = true;
            count += 1;
        }
    }
    count
}

pub fn clear_notifications(store: &mut Store, user_id: &str) -> usize {
    let count = store.notifications.get(user_id).map_or(0, |n| n.len());
    store.notifications.insert(user_id.to_string(), Vec::new());
    count
}

pub fn get_unread_count(store: &Store, user_id: &str) -> usize {
    store
        .notifications
        .get(user_id)
        .map_or(0, |n| n.iter().filter(|notif| !notif.is_read).count())
}

// ---------------------------------------------------------------------------
// Mention detection
// ---------------------------------------------------------------------------

pub fn extract_mentions(content: &str) -> Vec<String> {
    let mut mentions = Vec::new();
    let mut chars = content.chars().peekable();
    while let Some(ch) = chars.next() {
        if ch == '@' {
            let mut username = String::new();
            while let Some(&c) = chars.peek() {
                if c.is_alphanumeric() || c == '_' {
                    username.push(c);
                    chars.next();
                } else {
                    break;
                }
            }
            if !username.is_empty() {
                mentions.push(username);
            }
        }
    }
    mentions
}

pub fn notify_mentions(
    store: &mut Store,
    content: &str,
    room_id: &str,
    message_id: &str,
    sender_id: &str,
) -> Vec<Notification> {
    let mentions = extract_mentions(content);
    let mut notifications = Vec::new();

    for username in &mentions {
        let uid = store.users_by_username.get(&username.to_lowercase()).cloned();
        if let Some(uid) = uid {
            if uid != sender_id {
                let sender_name = store
                    .users
                    .get(sender_id)
                    .map(|u| u.display_name.clone())
                    .unwrap_or_else(|| "Someone".to_string());
                let content = format!("{sender_name} mentioned you in a message");
                let notif = create_notification(
                    store, &uid, NotificationType::Mention, &content,
                    room_id, message_id, sender_id,
                );
                notifications.push(notif);
            }
        }
    }

    notifications
}

pub fn notify_dm(
    store: &mut Store,
    recipient_id: &str,
    sender_id: &str,
    room_id: &str,
    message_id: &str,
) -> Notification {
    let sender_name = store
        .users
        .get(sender_id)
        .map(|u| u.display_name.clone())
        .unwrap_or_else(|| "Someone".to_string());
    let content = format!("New direct message from {sender_name}");
    create_notification(
        store, recipient_id, NotificationType::DM, &content,
        room_id, message_id, sender_id,
    )
}

pub fn notify_invite(
    store: &mut Store,
    invitee_id: &str,
    inviter_id: &str,
    room_id: &str,
) -> Notification {
    let inviter_name = store
        .users
        .get(inviter_id)
        .map(|u| u.display_name.clone())
        .unwrap_or_else(|| "Someone".to_string());
    let room_name = store
        .rooms
        .get(room_id)
        .map(|r| r.name.clone())
        .unwrap_or_else(|| "a room".to_string());
    let content = format!("{inviter_name} invited you to #{room_name}");
    create_notification(
        store, invitee_id, NotificationType::Invite, &content,
        room_id, "", inviter_id,
    )
}
