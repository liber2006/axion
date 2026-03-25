@module commands

@parse
fn parse_command(input: str) -> J
  pre: input starts with "/"
  post: result.cmd != ""
  desc: "Parse a slash command string into {cmd, args} object."

@exec
fn execute_command(user_id: str, room_id: str, input: str) -> J
  pre: input starts with "/"
  desc: "Parse and execute a slash command in context of user and room."

@cmd_nick
fn cmd_nick(user_id: str, new_nick: str) -> J
  pre: new_nick != ""
  desc: "Change user's display nickname."

@cmd_join
fn cmd_join(user_id: str, room_name: str) -> J
  pre: room_name != ""
  desc: "Join a room by name."

@cmd_leave
fn cmd_leave(user_id: str, room_id: str) -> J
  pre: room_id != ""
  desc: "Leave the current room."

@cmd_whisper
fn cmd_whisper(from_id: str, to_name: str, content: str) -> J
  pre: to_name != "" && content != ""
  desc: "Send a private whisper to another user."

@cmd_mute
fn cmd_mute(mod_id: str, target_name: str, room_id: str) -> J
  pre: target_name != ""
  desc: "Mute a user in the current room. Requires mod+."

@cmd_kick
fn cmd_kick(mod_id: str, target_name: str, room_id: str) -> J
  pre: target_name != ""
  desc: "Kick a user from the current room. Requires mod+."

@cmd_ban
fn cmd_ban(mod_id: str, target_name: str, room_id: str) -> J
  pre: target_name != ""
  desc: "Ban a user from the current room. Requires admin."

@cmd_topic
fn cmd_topic(user_id: str, room_id: str, topic: str) -> J
  pre: topic != ""
  desc: "Set the room topic. Requires mod+."

@cmd_invite
fn cmd_invite(user_id: str, target_name: str, room_id: str) -> J
  pre: target_name != ""
  desc: "Invite a user to the current room."

@cmd_help
fn cmd_help() -> str
  desc: "Return help text listing all available commands."

@cmd_me
fn cmd_me(user_id: str, room_id: str, action: str) -> J
  desc: "Send an action message (/me does something)."

@cmd_clear
fn cmd_clear(user_id: str, room_id: str) -> J
  desc: "Clear notifications for the current room."

@is_command
fn is_command(input: str) -> bool
  desc: "Check if input string starts with /."

@validate_args
fn validate_args(cmd: str, args: L) -> bool
  desc: "Validate that a command has the required number of arguments."
