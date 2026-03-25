//! Token-based authentication module.

use crate::store::Store;
use crate::types::{AuthToken, User, UserInfo};
use chrono::Utc;
use rand::Rng;
use sha2::{Digest, Sha256};
use std::collections::HashMap;
use std::fmt;
use std::sync::Mutex;

#[derive(Debug)]
pub struct AuthError(pub String);

impl fmt::Display for AuthError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.0)
    }
}

impl std::error::Error for AuthError {}

fn generate_hex(len: usize) -> String {
    let bytes: Vec<u8> = (0..len).map(|_| rand::thread_rng().gen()).collect();
    hex::encode(bytes)
}

fn generate_token() -> String {
    generate_hex(32)
}

fn hash_password(password: &str, salt: &str) -> String {
    let mut hasher = Sha256::new();
    hasher.update(format!("{password}{salt}"));
    hex::encode(hasher.finalize())
}

pub struct AuthService<'a> {
    store: &'a Store,
    tokens: Mutex<HashMap<String, AuthToken>>,
}

const TOKEN_TTL: i64 = 86400; // 24 hours

impl<'a> AuthService<'a> {
    pub fn new(store: &'a Store) -> Self {
        Self {
            store,
            tokens: Mutex::new(HashMap::new()),
        }
    }

    pub fn register(
        &self,
        username: &str,
        password: &str,
        display_name: &str,
    ) -> Result<UserInfo, AuthError> {
        let existing: Vec<User> = self
            .store
            .query("users", |u: &User| u.username == username);
        if !existing.is_empty() {
            return Err(AuthError(format!(
                "Username '{username}' is already taken"
            )));
        }

        let salt = generate_hex(16);
        let user_id = generate_hex(8);
        let user = User {
            id: user_id.clone(),
            username: username.to_string(),
            password_hash: hash_password(password, &salt),
            salt,
            display_name: display_name.to_string(),
            created_at: Utc::now().format("%Y-%m-%dT%H:%M:%SZ").to_string(),
        };

        self.store.put("users", &user_id, &user);
        Ok(UserInfo {
            id: user_id,
            username: username.to_string(),
            display_name: display_name.to_string(),
        })
    }

    pub fn login(&self, username: &str, password: &str) -> Result<String, AuthError> {
        let users: Vec<User> = self
            .store
            .query("users", |u: &User| u.username == username);
        let user = users
            .first()
            .ok_or_else(|| AuthError("Invalid username or password".into()))?;

        if hash_password(password, &user.salt) != user.password_hash {
            return Err(AuthError("Invalid username or password".into()));
        }

        let token = generate_token();
        let auth_token = AuthToken {
            token: token.clone(),
            user_id: user.id.clone(),
            expires_at: Utc::now().timestamp() + TOKEN_TTL,
        };

        self.tokens.lock().unwrap().insert(token.clone(), auth_token);
        Ok(token)
    }

    pub fn validate_token(&self, token: &str) -> Result<UserInfo, AuthError> {
        let tokens = self.tokens.lock().unwrap();
        let auth_token = tokens
            .get(token)
            .ok_or_else(|| AuthError("Invalid token".into()))?;

        if Utc::now().timestamp() > auth_token.expires_at {
            drop(tokens);
            self.tokens.lock().unwrap().remove(token);
            return Err(AuthError("Token expired".into()));
        }

        let user: User = self
            .store
            .get("users", &auth_token.user_id)
            .ok_or_else(|| AuthError("User not found".into()))?;

        Ok(UserInfo {
            id: user.id,
            username: user.username,
            display_name: user.display_name,
        })
    }

    pub fn logout(&self, token: &str) -> bool {
        self.tokens.lock().unwrap().remove(token).is_some()
    }
}
