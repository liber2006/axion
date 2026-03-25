@module presence

@set_online
fn set_online(user_id: str) -> void
  pre: user_id != ""
  desc: "Set user presence to online and update last_seen."

@set_away
fn set_away(user_id: str) -> void
  pre: user_id != ""
  desc: "Set user presence to away."

@set_offline
fn set_offline(user_id: str) -> void
  pre: user_id != ""
  desc: "Set user presence to offline and record last_seen."

@get
fn get_presence(user_id: str) -> str
  pre: user_id != ""
  post: result == "online" || result == "away" || result == "offline"
  desc: "Get current presence status for a user."

@get_all
fn get_all_presence() -> J
  desc: "Get presence map for all users {user_id: status}."

@heartbeat
fn heartbeat(user_id: str) -> void
  pre: user_id != ""
  desc: "Update heartbeat timestamp. Called periodically by connected clients."

@check_stale
fn check_stale_users(timeout_sec: float) -> L
  desc: "Find users whose heartbeat is older than timeout. Returns list of user_ids."

@cleanup
fn cleanup_stale(timeout_sec: float) -> int
  desc: "Set stale users to offline. Returns count of users cleaned up."

@get_last_seen
fn get_last_seen(user_id: str) -> float
  pre: user_id != ""
  desc: "Get the last seen timestamp for a user."

@online_count
fn online_count() -> int
  post: result >= 0
  desc: "Count currently online users."

@room_presence
fn get_room_presence(room_id: str, member_ids: L) -> J
  desc: "Get presence info for all members of a room."

@format_status
fn format_status(user_id: str) -> str
  desc: "Format presence for display: 'online', 'away (5m)', 'offline (last seen 2h ago)'."

@bulk_offline
fn set_bulk_offline(user_ids: L) -> void
  desc: "Set multiple users to offline at once."

@is_online
fn is_online(user_id: str) -> bool
  desc: "Check if a user is currently online."
