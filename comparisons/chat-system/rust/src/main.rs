//! Real-time Chat System - Rust Implementation
//!
//! Demonstrates a complete chat system with rooms, users, messaging,
//! moderation, slash commands, notifications, and presence tracking.

mod commands;
mod messages;
mod moderation;
mod notifications;
mod presence;
mod rooms;
mod store;
mod types;
mod users;

use store::Store;
use types::*;

fn print_msg(store: &Store, msg: &Message) {
    let name = store
        .users
        .get(&msg.sender_id)
        .map(|u| u.display_name.as_str())
        .unwrap_or(&msg.sender_id);
    let tag = if msg.message_type != MessageType::Text {
        format!("[{}]", msg.message_type)
    } else {
        String::new()
    };
    let edited = if msg.edited_at.is_some() { " (edited)" } else { "" };
    let ts = msg.created_at.format("%H:%M:%S");
    println!("  [{ts}] {name}{tag}: {}{edited}", msg.content);
    if !msg.reactions.is_empty() {
        let rxns: Vec<String> = msg
            .reactions
            .iter()
            .map(|(e, uids)| format!("{e}({})", uids.len()))
            .collect();
        println!("           reactions: {}", rxns.join(" "));
    }
}

fn main() {
    let mut s = Store::new();
    println!("{}", "=".repeat(60));
    println!("  Real-time Chat System - Rust Demo");
    println!("{}", "=".repeat(60));

    // -- Register users --
    println!("\n-- Registering users --");
    let alice = users::register(&mut s, "alice", "password123", Some("Alice")).unwrap();
    let bob = users::register(&mut s, "bob", "password123", Some("Bob")).unwrap();
    let charlie = users::register(&mut s, "charlie", "password123", Some("Charlie")).unwrap();
    println!("  Registered: {}, {}, {}", alice.display_name, bob.display_name, charlie.display_name);

    // -- Login --
    println!("\n-- Logging in --");
    let (_, alice_token) = users::login(&mut s, "alice", "password123").unwrap();
    let (_, bob_token) = users::login(&mut s, "bob", "password123").unwrap();
    let (_, charlie_token) = users::login(&mut s, "charlie", "password123").unwrap();
    let online: Vec<&str> = users::list_online_users(&s).iter().map(|u| u.display_name.as_str()).collect();
    println!("  Online: {:?}", online);

    // -- Create rooms --
    println!("\n-- Creating rooms --");
    let general = rooms::create_room(&mut s, "general", &alice.id, "General chat", RoomVisibility::Public).unwrap();
    let dev = rooms::create_room(&mut s, "dev", &alice.id, "Development discussion", RoomVisibility::Public).unwrap();
    let _secret = rooms::create_room(&mut s, "secret", &alice.id, "Private room", RoomVisibility::Private).unwrap();
    let public_names: Vec<&str> = rooms::list_rooms(&s, false).iter().map(|r| r.name.as_str()).collect();
    let all_names: Vec<&str> = rooms::list_rooms(&s, true).iter().map(|r| r.name.as_str()).collect();
    println!("  Public rooms: {:?}", public_names);
    println!("  All rooms: {:?}", all_names);

    // -- Join rooms --
    println!("\n-- Joining rooms --");
    rooms::join_room(&mut s, &general.id, &bob.id).unwrap();
    rooms::join_room(&mut s, &general.id, &charlie.id).unwrap();
    rooms::join_room(&mut s, &dev.id, &bob.id).unwrap();
    rooms::invite_user(&mut s, &_secret.id, &alice.id, &bob.id).unwrap();
    let members: Vec<&String> = rooms::get_members(&s, &general.id).unwrap().keys().collect();
    println!("  #general members: {:?}", members);

    // -- Send messages --
    println!("\n-- Messaging --");
    let msg1 = messages::send_message(&mut s, &general.id, &alice.id, "Hello everyone! Welcome to #general", MessageType::Text, None).unwrap();
    let msg2 = messages::send_message(&mut s, &general.id, &bob.id, "Hey Alice! How's it going?", MessageType::Text, None).unwrap();
    let msg3 = messages::send_message(&mut s, &general.id, &charlie.id, "Hi all! @alice great room", MessageType::Text, None).unwrap();
    print_msg(&s, &msg1);
    print_msg(&s, &msg2);
    print_msg(&s, &msg3);

    // -- Mention notifications --
    println!("\n-- Notifications --");
    notifications::notify_mentions(&mut s, &msg3.content, &general.id, &msg3.id, &charlie.id);
    let alice_notifs = notifications::get_notifications(&s, &alice.id, true, 50);
    println!("  Alice has {} unread notification(s)", alice_notifs.len());
    for n in &alice_notifs {
        println!("    [{}] {}", n.notification_type, n.content);
    }

    // -- Edit / delete --
    println!("\n-- Edit & delete --");
    let edited = messages::edit_message(&mut s, &msg2.id, &bob.id, "Hey Alice! How's it going? (updated)").unwrap();
    print_msg(&s, &edited);
    messages::delete_message(&mut s, &msg1.id, &alice.id).unwrap();
    println!("  Deleted message content: '{}'", messages::get_message(&s, &msg1.id).unwrap().content);

    // -- Reactions --
    println!("\n-- Reactions --");
    messages::add_reaction(&mut s, &msg3.id, &alice.id, "👍").unwrap();
    messages::add_reaction(&mut s, &msg3.id, &bob.id, "👍").unwrap();
    messages::add_reaction(&mut s, &msg3.id, &alice.id, "❤️").unwrap();
    print_msg(&s, messages::get_message(&s, &msg3.id).unwrap());

    // -- Pin messages --
    println!("\n-- Pinned messages --");
    messages::pin_message(&mut s, &msg3.id, &alice.id).unwrap();
    let pinned = messages::get_pinned_messages(&s, &general.id).unwrap();
    println!("  Pinned in #general: {} message(s)", pinned.len());

    // -- Read receipts --
    println!("\n-- Read receipts --");
    messages::mark_read(&mut s, &msg3.id, &alice.id).unwrap();
    messages::mark_read(&mut s, &msg3.id, &bob.id).unwrap();
    let msg3_obj = messages::get_message(&s, &msg3.id).unwrap();
    println!("  Message read by: {:?}", msg3_obj.read_by);

    // -- History & search --
    println!("\n-- History & search --");
    let (history, total) = messages::get_room_history(&s, &general.id, 1, 10);
    println!("  #general history ({total} total):");
    for m in &history {
        print_msg(&s, m);
    }
    let (results, count) = messages::search_messages(&s, &general.id, "alice", 1, 20);
    println!("  Search 'alice': {count} result(s)");

    // -- Slash commands --
    println!("\n-- Slash commands --");
    let result = commands::execute(&mut s, "/nick Alice Wonderland", &alice.id, &general.id);
    println!("  /nick: {}", result.message);

    let result = commands::execute(&mut s, "/topic Welcome to the general channel!", &alice.id, &general.id);
    println!("  /topic: {}", result.message);

    let result = commands::execute(&mut s, "/whisper bob Hey, secret message!", &alice.id, &general.id);
    println!("  /whisper: {}", result.message);

    let result = commands::execute(&mut s, "/away", &bob.id, &general.id);
    println!("  /away: {}", result.message);
    println!("    Bob's presence: {}", s.users.get(&bob.id).unwrap().presence);

    let result = commands::execute(&mut s, "/back", &bob.id, &general.id);
    println!("  /back: {}", result.message);

    let result = commands::execute(&mut s, "/help", &alice.id, &general.id);
    println!("  /help:\n{}", result.message);

    // -- Moderation --
    println!("\n-- Moderation --");

    let (filtered, was_filtered) = moderation::filter_content(&s, "This is spam content with badword");
    println!("  Word filter: '{filtered}' (filtered={was_filtered})");

    let is_spam = moderation::detect_spam(&charlie.id, "AAAAAABBBBBBCCCCCC THIS IS ALL CAPS SPAM MESSAGE!!!!");
    println!("  Spam detection (caps): {is_spam}");

    let result = commands::execute(&mut s, "/mute charlie 5", &alice.id, &general.id);
    println!("  /mute: {}", result.message);

    match messages::send_message(&mut s, &general.id, &charlie.id, "I'm muted!", MessageType::Text, None) {
        Err(e) => println!("  Muted user tried to send: {e}"),
        Ok(_) => {}
    }

    commands::execute(&mut s, "/unmute charlie", &alice.id, &general.id);

    commands::execute(&mut s, "/kick charlie Testing kick", &alice.id, &general.id);
    let members_after: Vec<&String> = rooms::get_members(&s, &general.id).unwrap().keys().collect();
    println!("  #general members after kick: {:?}", members_after);

    rooms::join_room(&mut s, &general.id, &charlie.id).unwrap();
    commands::execute(&mut s, "/ban charlie Repeated violations", &alice.id, &general.id);
    let banned: Vec<&String> = s.rooms.get(&general.id).unwrap().banned_users.iter().collect();
    println!("  #general banned: {:?}", banned);

    match rooms::join_room(&mut s, &general.id, &charlie.id) {
        Err(e) => println!("  Banned user tried to join: {e}"),
        Ok(_) => {}
    }

    // -- Typing indicators --
    println!("\n-- Typing indicators --");
    presence::set_typing(&mut s, &general.id, &alice.id);
    presence::set_typing(&mut s, &general.id, &bob.id);
    let typing = presence::get_typing_users(&mut s, &general.id, 5);
    println!("  Typing in #general: {:?}", typing);
    presence::clear_typing(&mut s, &general.id, &alice.id);
    let typing = presence::get_typing_users(&mut s, &general.id, 5);
    println!("  After clear: {:?}", typing);

    // -- Rate limiting --
    println!("\n-- Rate limiting --");
    for _ in 0..5 {
        presence::check_rate_limit(&mut s, "send_message", &alice.id, 5, 60).unwrap();
    }
    match presence::check_rate_limit(&mut s, "send_message", &alice.id, 5, 60) {
        Err(e) => println!("  Rate limited: {e}"),
        Ok(_) => {}
    }
    let (count, remaining) = presence::get_rate_limit_info(&s, "send_message", &alice.id, 60);
    println!("  Rate limit info: count={count}, remaining_seconds={remaining}");

    // -- File sharing --
    println!("\n-- File sharing --");
    let file_msg = messages::send_message(
        &mut s, &dev.id, &bob.id, "Check out this design doc",
        MessageType::File,
        Some(FileMetadata {
            filename: "design.pdf".to_string(),
            size_bytes: 1_024_000,
            mime_type: "application/pdf".to_string(),
            url: "https://files.example.com/design.pdf".to_string(),
        }),
    ).unwrap();
    print_msg(&s, &file_msg);
    if let Some(ref fm) = file_msg.file_metadata {
        println!("  File metadata: filename={}, size={}, mime={}", fm.filename, fm.size_bytes, fm.mime_type);
    }

    // -- Room presence --
    println!("\n-- Room presence --");
    let room_pres = presence::get_room_presence(&s, &general.id).unwrap();
    for (uid, status) in &room_pres {
        let name = s.users.get(uid).map(|u| u.display_name.as_str()).unwrap_or("?");
        println!("  {name}: {status}");
    }

    // -- Logout --
    println!("\n-- Logging out --");
    users::logout(&mut s, &alice_token);
    users::logout(&mut s, &bob_token);
    users::logout(&mut s, &charlie_token);
    let online: Vec<&str> = users::list_online_users(&s).iter().map(|u| u.display_name.as_str()).collect();
    println!("  Online after logout: {:?}", online);

    println!("\n{}", "=".repeat(60));
    println!("  Demo complete!");
    println!("{}", "=".repeat(60));
}
