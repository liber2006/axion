@module main

@main
fn main() -> void
  desc: "Entry point. Parses CLI args and dispatches to appropriate handler."

@repl
fn repl(user_id: str, room_id: str) -> void
  desc: "Main REPL loop: read input, dispatch commands or send messages."

@dispatch
fn dispatch(user_id: str, room_id: str, input: str) -> J
  desc: "Route input to command handler or message sender."

@handle_auth
fn handle_auth(args: L) -> J
  desc: "Handle register/login subcommands."

@handle_room
fn handle_room(user_id: str, args: L) -> J
  desc: "Handle room subcommands (create/list/join/leave/info)."

@handle_msg
fn handle_message(user_id: str, room_id: str, args: L) -> J
  desc: "Handle message subcommands (history/search/pin/react)."

@handle_user
fn handle_user(user_id: str, args: L) -> J
  desc: "Handle user subcommands (profile/block/status)."

@handle_mod
fn handle_mod(user_id: str, room_id: str, args: L) -> J
  desc: "Handle moderation subcommands (mute/ban/warn/filter)."

@handle_notif
fn handle_notification(user_id: str, args: L) -> J
  desc: "Handle notification subcommands (list/read/clear/prefs)."

@usage
fn print_usage() -> void
  desc: "Print help text with all available CLI commands."

@banner
fn print_banner() -> void
  desc: "Print the chat system welcome banner."

@prompt
fn show_prompt(user_id: str, room_id: str) -> str
  desc: "Display the input prompt with user and room context."

@init
fn initialize() -> void
  desc: "Initialize all subsystems (store, presence)."

@shutdown
fn shutdown(user_id: str) -> void
  desc: "Clean shutdown: set offline, flush data."
