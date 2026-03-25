//! User management: registration, authentication, profiles, and online status.

use chrono::Utc;
use sha2::{Digest, Sha256};

use crate::store::Store;
use crate::types::*;

#[derive(Debug)]
pub enum UserError {
    Validation(String),
}

impl std::fmt::Display for UserError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Validation(msg) => write!(f, "{msg}"),
        }
    }
}

impl std::error::Error for UserError {}

fn hash_password(password: &str) -> String {
    let mut hasher = Sha256::new();
    hasher.update(password.as_bytes());
    hex::encode(hasher.finalize())
}

fn gen_token() -> String {
    use rand::Rng;
    let bytes: [u8; 32] = rand::thread_rng().gen();
    hex::encode(bytes)
}

pub fn register(
    store: &mut Store,
    username: &str,
    password: &str,
    display_name: Option<&str>,
) -> Result<User, String> {
    if username.is_empty() || password.is_empty() {
        return Err("Username and password are required".into());
    }
    if username.len() < 3 || username.len() > 32 {
        return Err("Username must be 3-32 characters".into());
    }
    if password.len() < 6 {
        return Err("Password must be at least 6 characters".into());
    }

    let normalized = username.to_lowercase();
    if store.users_by_username.contains_key(&normalized) {
        return Err(format!("Username '{username}' is already taken"));
    }

    let user_id = store.gen_id();
    let user = User {
        id: user_id.clone(),
        username: normalized.clone(),
        password_hash: hash_password(password),
        display_name: display_name.unwrap_or(username).to_string(),
        avatar_url: String::new(),
        bio: String::new(),
        created_at: Utc::now(),
        last_seen: Utc::now(),
        presence: PresenceStatus::Offline,
        is_active: true,
    };

    store.users.insert(user_id.clone(), user.clone());
    store.users_by_username.insert(normalized, user_id);
    Ok(user)
}

pub fn login(store: &mut Store, username: &str, password: &str) -> Result<(User, String), String> {
    let normalized = username.to_lowercase();
    let user_id = store
        .users_by_username
        .get(&normalized)
        .cloned()
        .ok_or("Invalid username or password")?;

    let user = store.users.get_mut(&user_id).ok_or("Invalid username or password")?;
    if user.password_hash != hash_password(password) {
        return Err("Invalid username or password".into());
    }
    if !user.is_active {
        return Err("Account is deactivated".into());
    }

    let token = gen_token();
    store.sessions.insert(token.clone(), user_id);
    user.presence = PresenceStatus::Online;
    user.last_seen = Utc::now();
    let user_clone = user.clone();
    Ok((user_clone, token))
}

pub fn logout(store: &mut Store, token: &str) {
    if let Some(user_id) = store.sessions.remove(token) {
        if let Some(user) = store.users.get_mut(&user_id) {
            user.presence = PresenceStatus::Offline;
            user.last_seen = Utc::now();
        }
    }
}

pub fn authenticate(store: &Store, token: &str) -> Result<User, String> {
    let user_id = store.sessions.get(token).ok_or("Invalid or expired session")?;
    let user = store.users.get(user_id).ok_or("Invalid or expired session")?;
    if !user.is_active {
        return Err("Invalid or expired session".into());
    }
    Ok(user.clone())
}

pub fn get_user<'a>(store: &'a Store, user_id: &str) -> Option<&'a User> {
    store.users.get(user_id)
}

pub fn get_user_by_username<'a>(store: &'a Store, username: &str) -> Option<&'a User> {
    let uid = store.users_by_username.get(&username.to_lowercase())?;
    store.users.get(uid)
}

pub fn update_profile(
    store: &mut Store,
    user_id: &str,
    display_name: Option<&str>,
    avatar_url: Option<&str>,
    bio: Option<&str>,
) -> Result<User, String> {
    let user = store.users.get_mut(user_id).ok_or("User not found")?;
    if let Some(dn) = display_name {
        user.display_name = dn.to_string();
    }
    if let Some(url) = avatar_url {
        user.avatar_url = url.to_string();
    }
    if let Some(b) = bio {
        user.bio = b.to_string();
    }
    Ok(user.clone())
}

pub fn set_presence(store: &mut Store, user_id: &str, status: PresenceStatus) -> Result<(), String> {
    let user = store.users.get_mut(user_id).ok_or("User not found")?;
    user.presence = status;
    user.last_seen = Utc::now();
    Ok(())
}

pub fn list_online_users(store: &Store) -> Vec<&User> {
    store
        .users
        .values()
        .filter(|u| matches!(u.presence, PresenceStatus::Online | PresenceStatus::Away))
        .collect()
}

pub fn change_password(
    store: &mut Store,
    user_id: &str,
    old_password: &str,
    new_password: &str,
) -> Result<(), String> {
    let user = store.users.get_mut(user_id).ok_or("User not found")?;
    if user.password_hash != hash_password(old_password) {
        return Err("Current password is incorrect".into());
    }
    if new_password.len() < 6 {
        return Err("New password must be at least 6 characters".into());
    }
    user.password_hash = hash_password(new_password);
    Ok(())
}

pub fn deactivate(store: &mut Store, user_id: &str) -> Result<(), String> {
    let user = store.users.get_mut(user_id).ok_or("User not found")?;
    user.is_active = false;
    user.presence = PresenceStatus::Offline;

    let tokens_to_remove: Vec<String> = store
        .sessions
        .iter()
        .filter(|(_, uid)| *uid == user_id)
        .map(|(t, _)| t.clone())
        .collect();
    for t in tokens_to_remove {
        store.sessions.remove(&t);
    }
    Ok(())
}
