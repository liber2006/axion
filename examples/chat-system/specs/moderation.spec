@module moderation

@mute
fn mute_user(room_id: str, user_id: str, duration_min: int) -> J
  pre: room_id != "" && user_id != ""
  desc: "Mute a user in a room for duration minutes. 0 = indefinite."

@unmute
fn unmute_user(room_id: str, user_id: str) -> J
  pre: room_id != "" && user_id != ""
  desc: "Unmute a user in a room."

@is_muted
fn is_muted(room_id: str, user_id: str) -> bool
  desc: "Check if user is currently muted in room."

@ban
fn ban_user(room_id: str, user_id: str, reason: str) -> J
  pre: room_id != "" && user_id != ""
  desc: "Ban a user from a room with reason."

@unban
fn unban_user(room_id: str, user_id: str) -> J
  pre: room_id != "" && user_id != ""
  desc: "Remove a ban for a user in a room."

@is_banned
fn is_banned(room_id: str, user_id: str) -> bool
  desc: "Check if user is banned from room."

@word_filter
fn apply_word_filter(content: str) -> str
  desc: "Replace filtered words with asterisks in content."

@add_filter
fn add_filter_word(word: str) -> void
  pre: word != ""
  desc: "Add a word to the filter list."

@rm_filter
fn remove_filter_word(word: str) -> void
  pre: word != ""
  desc: "Remove a word from the filter list."

@get_filters
fn get_filter_words() -> L
  desc: "Get all words in the filter list."

@check_spam
fn check_spam(user_id: str, room_id: str) -> bool
  desc: "Check if user is sending messages too quickly (spam detection)."

@check_rate
fn check_rate_limit(user_id: str) -> bool
  desc: "Check if user has exceeded global rate limit (5 msgs/10s)."

@record_msg
fn record_message_time(user_id: str, room_id: str) -> void
  desc: "Record that user sent a message (for rate limiting)."

@warn
fn warn_user(room_id: str, user_id: str, reason: str) -> J
  pre: reason != ""
  desc: "Issue a warning to a user."

@get_warns
fn get_warnings(user_id: str) -> L
  desc: "Get all warnings for a user."

@clear_warns
fn clear_warnings(user_id: str) -> void
  desc: "Clear all warnings for a user."

@audit_log
fn add_audit_entry(room_id: str, action: str, actor_id: str, target_id: str) -> void
  desc: "Add an entry to the moderation audit log."

@get_audit
fn get_audit_log(room_id: str) -> L
  pre: room_id != ""
  desc: "Get the moderation audit log for a room."

@auto_mod
fn auto_moderate(room_id: str, user_id: str, content: str) -> J
  desc: "Run auto-moderation: filter words, check spam, check rate. Returns {allowed, filtered_content, reason}."

@escalate
fn escalate_action(user_id: str, room_id: str) -> str
  desc: "Based on warning count, escalate: warn->mute->kick->ban."
