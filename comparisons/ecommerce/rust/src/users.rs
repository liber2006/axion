//! User management: registration, authentication, profiles, addresses.

use chrono::Utc;
use hex;
use rand::Rng;
use sha2::{Digest, Sha256};
use uuid::Uuid;

use crate::store::Store;
use crate::types::*;

fn random_hex(bytes: usize) -> String {
    let mut rng = rand::thread_rng();
    let v: Vec<u8> = (0..bytes).map(|_| rng.gen()).collect();
    hex::encode(v)
}

fn hash_password(password: &str, salt: &str) -> String {
    let mut hasher = Sha256::new();
    hasher.update(format!("{password}{salt}"));
    hex::encode(hasher.finalize())
}

pub struct UserService;

impl UserService {
    pub fn register(
        store: &mut Store,
        email: &str,
        username: &str,
        password: &str,
        first_name: &str,
        last_name: &str,
    ) -> Result<String> {
        for u in store.users.values() {
            if u.email == email {
                return Err(EcommerceError::Conflict(format!("Email already registered: {email}")));
            }
            if u.username == username {
                return Err(EcommerceError::Conflict(format!("Username already taken: {username}")));
            }
        }
        let salt = random_hex(16);
        let user = User {
            id: Uuid::new_v4().to_string(),
            email: email.to_string(),
            username: username.to_string(),
            password_hash: hash_password(password, &salt),
            salt,
            first_name: first_name.to_string(),
            last_name: last_name.to_string(),
            addresses: Vec::new(),
            created_at: Utc::now(),
            updated_at: Utc::now(),
        };
        let id = user.id.clone();
        store.users.insert(id.clone(), user);
        Ok(id)
    }

    pub fn login(store: &mut Store, email: &str, password: &str) -> Result<String> {
        let user_id = store
            .users
            .values()
            .find(|u| u.email == email)
            .map(|u| u.id.clone());
        let user_id = user_id.ok_or_else(|| EcommerceError::Validation("Invalid email or password".into()))?;
        let user = store.users.get(&user_id).unwrap();
        if hash_password(password, &user.salt) != user.password_hash {
            return Err(EcommerceError::Validation("Invalid email or password".into()));
        }
        let token = random_hex(32);
        store.sessions.insert(token.clone(), user_id);
        Ok(token)
    }

    pub fn logout(store: &mut Store, token: &str) {
        store.sessions.remove(token);
    }

    pub fn get_current_user_id(store: &Store, token: &str) -> Option<String> {
        store.sessions.get(token).cloned()
    }

    pub fn get_user<'a>(store: &'a Store, user_id: &str) -> Result<&'a User> {
        store
            .users
            .get(user_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("User not found: {user_id}")))
    }

    pub fn update_profile(
        store: &mut Store,
        user_id: &str,
        first_name: Option<&str>,
        last_name: Option<&str>,
        email: Option<&str>,
    ) -> Result<()> {
        if let Some(new_email) = email {
            let current_email = store
                .users
                .get(user_id)
                .ok_or_else(|| EcommerceError::NotFound(format!("User not found: {user_id}")))?
                .email
                .clone();
            if new_email != current_email {
                for u in store.users.values() {
                    if u.email == new_email {
                        return Err(EcommerceError::Conflict(format!("Email already registered: {new_email}")));
                    }
                }
            }
        }
        let user = store
            .users
            .get_mut(user_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("User not found: {user_id}")))?;
        if let Some(e) = email {
            user.email = e.to_string();
        }
        if let Some(f) = first_name {
            user.first_name = f.to_string();
        }
        if let Some(l) = last_name {
            user.last_name = l.to_string();
        }
        user.updated_at = Utc::now();
        Ok(())
    }

    pub fn change_password(
        store: &mut Store,
        user_id: &str,
        old_password: &str,
        new_password: &str,
    ) -> Result<()> {
        let user = store
            .users
            .get(user_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("User not found: {user_id}")))?;
        if hash_password(old_password, &user.salt) != user.password_hash {
            return Err(EcommerceError::Validation("Incorrect current password".into()));
        }
        let new_salt = random_hex(16);
        let new_hash = hash_password(new_password, &new_salt);
        let user = store.users.get_mut(user_id).unwrap();
        user.salt = new_salt;
        user.password_hash = new_hash;
        user.updated_at = Utc::now();
        Ok(())
    }

    pub fn add_address(store: &mut Store, user_id: &str, mut address: Address) -> Result<()> {
        let user = store
            .users
            .get_mut(user_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("User not found: {user_id}")))?;
        if address.is_default {
            for a in &mut user.addresses {
                a.is_default = false;
            }
        }
        if user.addresses.is_empty() {
            address.is_default = true;
        }
        user.addresses.push(address);
        user.updated_at = Utc::now();
        Ok(())
    }

    pub fn remove_address(store: &mut Store, user_id: &str, address_id: &str) -> Result<()> {
        let user = store
            .users
            .get_mut(user_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("User not found: {user_id}")))?;
        user.addresses.retain(|a| a.id != address_id);
        if !user.addresses.is_empty() && !user.addresses.iter().any(|a| a.is_default) {
            user.addresses[0].is_default = true;
        }
        user.updated_at = Utc::now();
        Ok(())
    }

    pub fn set_default_address(store: &mut Store, user_id: &str, address_id: &str) -> Result<()> {
        let user = store
            .users
            .get_mut(user_id)
            .ok_or_else(|| EcommerceError::NotFound(format!("User not found: {user_id}")))?;
        let mut found = false;
        for a in &mut user.addresses {
            if a.id == address_id {
                a.is_default = true;
                found = true;
            } else {
                a.is_default = false;
            }
        }
        if !found {
            return Err(EcommerceError::NotFound(format!("Address not found: {address_id}")));
        }
        user.updated_at = Utc::now();
        Ok(())
    }
}
