@module notifications

@mention
fn notify_mention(room_id: str, sender_id: str, mentioned_id: str, message_id: str) -> J
  desc: "Create a mention notification for the mentioned user."

@dm_notify
fn notify_dm(sender_id: str, receiver_id: str, message_id: str) -> J
  desc: "Create a DM notification for the receiver."

@invite_notify
fn notify_invite(room_id: str, inviter_id: str, target_id: str) -> J
  desc: "Create a room invite notification."

@system_notify
fn notify_system(user_id: str, message: str) -> J
  desc: "Create a system notification for a user."

@get_notifs
fn get_notifications(user_id: str) -> L
  pre: user_id != ""
  desc: "Get all notifications for a user, newest first."

@get_unread
fn get_unread_notifications(user_id: str) -> L
  desc: "Get unread notifications for a user."

@mark_read
fn mark_read(notification_id: str) -> J
  pre: notification_id != ""
  desc: "Mark a notification as read."

@mark_all_read
fn mark_all_read(user_id: str) -> void
  pre: user_id != ""
  desc: "Mark all notifications as read for a user."

@clear
fn clear_notifications(user_id: str) -> void
  pre: user_id != ""
  desc: "Delete all notifications for a user."

@unread_count
fn unread_count(user_id: str) -> int
  desc: "Count unread notifications for a user."

@extract_mentions
fn extract_mentions(content: str) -> L
  desc: "Extract @username mentions from message content."

@process_mentions
fn process_mentions(room_id: str, sender_id: str, message_id: str, content: str) -> void
  desc: "Extract mentions from content and create notifications for each."

@get_prefs
fn get_notification_prefs(user_id: str) -> J
  desc: "Get notification preferences for a user."

@set_pref
fn set_notification_pref(user_id: str, pref_key: str, enabled: bool) -> J
  desc: "Set a notification preference (mentions, dms, invites, system)."

@should_notify
fn should_notify(user_id: str, notif_type: str) -> bool
  desc: "Check if user should receive this notification type based on prefs."

@badge_count
fn get_badge_count(user_id: str) -> J
  desc: "Get notification badge counts by type {mentions, dms, invites, system}."
