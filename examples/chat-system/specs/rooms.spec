@module rooms

@create
fn create_room(name: str, owner_id: str, is_private: bool) -> J
  pre: name != "" && owner_id != ""
  post: result.id != ""
  desc: "Create a new room with owner as admin. Returns room object."

@delete
fn delete_room(room_id: str, user_id: str) -> void
  pre: room_id != ""
  desc: "Delete a room. Only owner can delete."

@get
fn get_room(room_id: str) -> J
  pre: room_id != ""
  desc: "Get room details by ID."

@get_by_name
fn get_room_by_name(name: str) -> J
  pre: name != ""
  desc: "Find room by name."

@list_all
fn list_all_rooms() -> L
  desc: "List all public rooms."

@list_user_rooms
fn list_user_rooms(user_id: str) -> L
  pre: user_id != ""
  desc: "List rooms a user belongs to."

@join
fn join_room(room_id: str, user_id: str) -> J
  pre: room_id != "" && user_id != ""
  desc: "Add user to room as member. Fails if private and not invited."

@leave
fn leave_room(room_id: str, user_id: str) -> J
  pre: room_id != "" && user_id != ""
  desc: "Remove user from room membership."

@members
fn get_members(room_id: str) -> L
  pre: room_id != ""
  desc: "Get list of all members in a room."

@is_member
fn is_member(room_id: str, user_id: str) -> bool
  desc: "Check if user is a member of room."

@set_topic
fn set_topic(room_id: str, topic: str) -> J
  pre: room_id != ""
  desc: "Set room topic/description."

@set_private
fn set_private(room_id: str, is_private: bool) -> J
  pre: room_id != ""
  desc: "Toggle room private/public status."

@set_role
fn set_member_role(room_id: str, user_id: str, role: str) -> J
  pre: role == "admin" || role == "mod" || role == "member"
  desc: "Set a member's role in a room (admin/mod/member)."

@get_role
fn get_member_role(room_id: str, user_id: str) -> str
  desc: "Get a member's role in a room."

@has_perm
fn has_permission(room_id: str, user_id: str, permission: str) -> bool
  desc: "Check if user has a specific permission in room."

@invite
fn invite_user(room_id: str, inviter_id: str, target_id: str) -> J
  pre: room_id != "" && target_id != ""
  desc: "Invite a user to a private room."

@pin_msg
fn pin_message(room_id: str, message_id: str) -> J
  pre: room_id != "" && message_id != ""
  desc: "Pin a message to the room."

@unpin_msg
fn unpin_message(room_id: str, message_id: str) -> J
  pre: room_id != "" && message_id != ""
  desc: "Unpin a message from the room."

@get_pins
fn get_pinned_messages(room_id: str) -> L
  pre: room_id != ""
  desc: "Get all pinned messages in a room."

@transfer
fn transfer_ownership(room_id: str, new_owner_id: str) -> J
  pre: room_id != "" && new_owner_id != ""
  desc: "Transfer room ownership to another member."

@member_count
fn get_member_count(room_id: str) -> int
  desc: "Get the number of members in a room."
