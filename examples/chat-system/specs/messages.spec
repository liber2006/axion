@module messages

@send
fn send_message(room_id: str, user_id: str, content: str, msg_type: str) -> J
  pre: room_id != "" && user_id != "" && content != ""
  post: result.id != ""
  desc: "Send a message to a room. Types: text, image, system, file."

@edit
fn edit_message(message_id: str, user_id: str, new_content: str) -> J
  pre: message_id != "" && new_content != ""
  desc: "Edit a message. Only author can edit."

@delete
fn delete_message(message_id: str, user_id: str) -> void
  pre: message_id != ""
  desc: "Delete a message. Author or mod+ can delete."

@get
fn get_message(message_id: str) -> J
  pre: message_id != ""
  desc: "Get a single message by ID."

@history
fn get_history(room_id: str, page: int, page_size: int) -> L
  pre: room_id != "" && page >= 0 && page_size > 0
  desc: "Get paginated message history for a room."

@search
fn search_messages(room_id: str, query: str) -> L
  pre: room_id != "" && query != ""
  desc: "Search messages in a room by content substring."

@add_reaction
fn add_reaction(message_id: str, user_id: str, emoji: str) -> J
  pre: message_id != "" && emoji != ""
  desc: "Add an emoji reaction to a message."

@rm_reaction
fn remove_reaction(message_id: str, user_id: str, emoji: str) -> J
  pre: message_id != "" && emoji != ""
  desc: "Remove an emoji reaction from a message."

@get_reactions
fn get_reactions(message_id: str) -> L
  pre: message_id != ""
  desc: "Get all reactions on a message."

@mark_read
fn mark_read(room_id: str, user_id: str, message_id: str) -> J
  pre: room_id != "" && user_id != ""
  desc: "Mark a message as last read for user in room."

@get_last_read
fn get_last_read(room_id: str, user_id: str) -> str
  desc: "Get the ID of the last message read by user in room."

@unread_count
fn get_unread_count(room_id: str, user_id: str) -> int
  desc: "Count unread messages for user in room."

@set_typing
fn set_typing(room_id: str, user_id: str, is_typing: bool) -> void
  desc: "Set typing indicator for user in room."

@get_typing
fn get_typing(room_id: str) -> L
  pre: room_id != ""
  desc: "Get list of users currently typing in room."

@attach_file
fn attach_file(message_id: str, file_meta: J) -> J
  pre: file_meta.name != "" && file_meta.size > 0
  desc: "Attach file metadata to a message. Enforces 10MB size limit."

@validate_file
fn validate_file(file_meta: J) -> bool
  desc: "Validate file metadata (size limit, allowed types)."

@system_msg
fn send_system_message(room_id: str, content: str) -> J
  pre: room_id != "" && content != ""
  desc: "Send a system message (join/leave/topic change notifications)."

@dm
fn send_direct_message(from_id: str, to_id: str, content: str) -> J
  pre: from_id != "" && to_id != "" && content != ""
  desc: "Send a direct message to another user."

@get_dms
fn get_direct_messages(user_id: str, other_id: str, page: int) -> L
  desc: "Get paginated DM history between two users."

@pin
fn pin_message(room_id: str, message_id: str, user_id: str) -> J
  desc: "Pin a message in a room. Requires mod+ permission."

@unpin
fn unpin_message(room_id: str, message_id: str, user_id: str) -> J
  desc: "Unpin a message from a room."
