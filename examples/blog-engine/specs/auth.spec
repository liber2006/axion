@module auth

@register
fn register_user(username: str, email: str, password: str) -> dict
  pre: username != ""
  pre: password != ""
  desc: "Creates new user with hashed password, returns user without pw_hash"

@authenticate
fn authenticate(username: str, password: str) -> dict
  desc: "Validates credentials, creates session token, returns token+user+expiry"

@verify_token
fn verify_token(token: str) -> dict
  desc: "Returns user dict if token valid and not expired, false otherwise"

@invalidate
fn invalidate_token(token: str) -> void
  desc: "Removes token from active sessions"

@require_auth
fn require_auth(token: str) -> dict
  desc: "Returns user if authenticated, 401 response otherwise"

@change_pw
fn change_password(username: str, old_pw: str, new_pw: str) -> dict
  desc: "Changes password after verifying old password"

@cleanup_tokens
fn cleanup_expired_tokens() -> void
  desc: "Removes all expired tokens from store"

@list_users
fn list_users() -> list
  desc: "Returns all users with pw_hash omitted"

@delete_user
fn delete_user(username: str) -> void
  desc: "Removes user account"

@is_admin
fn is_admin(token: str) -> bool
  desc: "Checks if token belongs to an admin user"

@update_role
fn update_role(username: str, role: str) -> dict
  desc: "Updates user role (author, admin, etc)"

@token_info
fn token_info(token: str) -> dict
  desc: "Returns token metadata: user_id, expiry, remaining seconds"
