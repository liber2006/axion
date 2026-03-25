//! In-memory data store for the chat system.

use chrono::{DateTime, Utc};
use rand::Rng;
use std::collections::HashMap;

use crate::types::*;

/// Thread-safe in-memory data store.
pub struct Store {
    pub users: HashMap<String, User>,
    pub users_by_username: HashMap<String, String>,
    pub sessions: HashMap<String, String>,

    pub rooms: HashMap<String, Room>,
    pub rooms_by_name: HashMap<String, String>,

    pub messages: HashMap<String, Message>,
    pub room_messages: HashMap<String, Vec<String>>,

    pub notifications: HashMap<String, Vec<Notification>>,

    pub typing_indicators: HashMap<String, HashMap<String, DateTime<Utc>>>,

    pub rate_limits: HashMap<String, RateLimitEntry>,

    pub word_filter: Vec<String>,
}

impl Store {
    pub fn new() -> Self {
        Self {
            users: HashMap::new(),
            users_by_username: HashMap::new(),
            sessions: HashMap::new(),
            rooms: HashMap::new(),
            rooms_by_name: HashMap::new(),
            messages: HashMap::new(),
            room_messages: HashMap::new(),
            notifications: HashMap::new(),
            typing_indicators: HashMap::new(),
            rate_limits: HashMap::new(),
            word_filter: vec![
                "spam".to_string(),
                "badword".to_string(),
                "slur".to_string(),
            ],
        }
    }

    pub fn gen_id(&self) -> String {
        let mut rng = rand::thread_rng();
        let bytes: [u8; 8] = rng.gen();
        hex::encode(bytes)
    }

    pub fn get_room_messages(&mut self, room_id: &str) -> &mut Vec<String> {
        self.room_messages
            .entry(room_id.to_string())
            .or_insert_with(Vec::new)
    }

    pub fn get_user_notifications(&mut self, user_id: &str) -> &mut Vec<Notification> {
        self.notifications
            .entry(user_id.to_string())
            .or_insert_with(Vec::new)
    }

    pub fn get_typing_room(&mut self, room_id: &str) -> &mut HashMap<String, DateTime<Utc>> {
        self.typing_indicators
            .entry(room_id.to_string())
            .or_insert_with(HashMap::new)
    }

    /// Post a system message into a room.
    pub fn post_system_message(&mut self, room_id: &str, content: &str) {
        let msg_id = self.gen_id();
        let msg = Message {
            id: msg_id.clone(),
            room_id: room_id.to_string(),
            sender_id: "system".to_string(),
            content: content.to_string(),
            message_type: MessageType::System,
            created_at: Utc::now(),
            edited_at: None,
            is_deleted: false,
            file_metadata: None,
            reactions: HashMap::new(),
            read_by: std::collections::HashSet::new(),
        };
        self.messages.insert(msg_id.clone(), msg);
        self.get_room_messages(room_id).push(msg_id);
    }
}

impl Default for Store {
    fn default() -> Self {
        Self::new()
    }
}
