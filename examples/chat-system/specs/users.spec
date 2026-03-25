@module users

@register
fn register_user(username: str, password: str) -> J
  pre: username != "" && password != ""
  post: result.id != ""
  desc: "Register a new user with username and hashed password. Returns user object."

@login
fn login_user(username: str, password: str) -> J
  pre: username != "" && password != ""
  desc: "Authenticate user, create session, return session token."

@logout
fn logout_user(user_id: str) -> void
  pre: user_id != ""
  desc: "End user session and set status to offline."

@profile
fn get_profile(user_id: str) -> J
  pre: user_id != ""
  desc: "Return user profile including nick, avatar, status, join date."

@update_profile
fn update_profile(user_id: str, updates: J) -> J
  pre: user_id != ""
  desc: "Update user profile fields (nick, avatar, bio)."

@set_nick
fn set_nickname(user_id: str, nickname: str) -> J
  pre: user_id != "" && nickname != ""
  desc: "Set user display nickname."

@set_avatar
fn set_avatar(user_id: str, avatar_url: str) -> J
  pre: user_id != ""
  desc: "Set user avatar URL."

@set_status_text
fn set_status_text(user_id: str, text: str) -> J
  desc: "Set custom status text (e.g. 'In a meeting')."

@get_by_name
fn get_user_by_name(username: str) -> J
  pre: username != ""
  desc: "Look up user by username."

@get_by_id
fn get_user_by_id(user_id: str) -> J
  pre: user_id != ""
  desc: "Look up user by ID."

@list_online
fn list_online_users() -> L
  desc: "Return list of currently online users."

@last_seen
fn get_last_seen(user_id: str) -> float
  pre: user_id != ""
  desc: "Return timestamp of user's last activity."

@block_user
fn block_user(user_id: str, target_id: str) -> J
  pre: user_id != "" && target_id != ""
  desc: "Block another user. Prevents DMs and notifications."

@unblock_user
fn unblock_user(user_id: str, target_id: str) -> J
  pre: user_id != "" && target_id != ""
  desc: "Unblock a previously blocked user."

@is_blocked
fn is_blocked(user_id: str, target_id: str) -> bool
  desc: "Check if target is blocked by user."

@get_blocked
fn get_blocked_users(user_id: str) -> L
  desc: "Get list of users blocked by user_id."

@validate_pass
fn validate_password(password: str) -> bool
  pre: password != ""
  desc: "Validate password meets minimum requirements (length >= 6)."

@hash_pass
fn hash_password(password: str) -> str
  pre: password != ""
  desc: "Hash a password using sha256."

@verify_session
fn verify_session(token: str) -> J
  pre: token != ""
  desc: "Verify a session token and return user data or null."

@active_sessions
fn get_active_sessions() -> L
  desc: "Return all active session tokens."

@user_rooms
fn get_user_rooms(user_id: str) -> L
  pre: user_id != ""
  desc: "Get list of rooms a user has joined."
