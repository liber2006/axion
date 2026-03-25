//! Room management: create, join, leave, list, visibility, permissions.

use chrono::Utc;
use std::collections::{HashMap, HashSet};

use crate::store::Store;
use crate::types::*;

pub fn create_room(
    store: &mut Store,
    name: &str,
    owner_id: &str,
    topic: &str,
    visibility: RoomVisibility,
) -> Result<Room, String> {
    if name.len() < 2 || name.len() > 64 {
        return Err("Room name must be 2-64 characters".into());
    }

    let normalized = name.to_lowercase().replace(' ', "-");
    if store.rooms_by_name.contains_key(&normalized) {
        return Err(format!("Room '{name}' already exists"));
    }
    if !store.users.contains_key(owner_id) {
        return Err("Owner user not found".into());
    }

    let room_id = store.gen_id();
    let mut members = HashMap::new();
    members.insert(owner_id.to_string(), RoleLevel::Admin);

    let room = Room {
        id: room_id.clone(),
        name: normalized.clone(),
        topic: topic.to_string(),
        visibility,
        owner_id: owner_id.to_string(),
        created_at: Utc::now(),
        members,
        banned_users: HashSet::new(),
        muted_users: HashMap::new(),
        pinned_message_ids: Vec::new(),
        max_pinned: 50,
    };

    store.rooms.insert(room_id.clone(), room.clone());
    store.rooms_by_name.insert(normalized, room_id);
    Ok(room)
}

pub fn get_room<'a>(store: &'a Store, room_id: &str) -> Option<&'a Room> {
    store.rooms.get(room_id)
}

pub fn get_room_by_name<'a>(store: &'a Store, name: &str) -> Option<&'a Room> {
    let normalized = name.to_lowercase().replace(' ', "-");
    let rid = store.rooms_by_name.get(&normalized)?;
    store.rooms.get(rid)
}

pub fn list_rooms(store: &Store, include_private: bool) -> Vec<&Room> {
    store
        .rooms
        .values()
        .filter(|r| include_private || r.visibility == RoomVisibility::Public)
        .collect()
}

pub fn join_room(store: &mut Store, room_id: &str, user_id: &str) -> Result<(), String> {
    // Validate first
    {
        let room = store.rooms.get(room_id).ok_or("Room not found")?;
        if !store.users.contains_key(user_id) {
            return Err("User not found".into());
        }
        if room.banned_users.contains(user_id) {
            return Err("You are banned from this room".into());
        }
        if room.visibility == RoomVisibility::Private && !room.members.contains_key(user_id) {
            return Err("This is a private room; you need an invite".into());
        }
    }

    let display_name = store.users.get(user_id).unwrap().display_name.clone();
    let room = store.rooms.get_mut(room_id).unwrap();
    room.members
        .entry(user_id.to_string())
        .or_insert(RoleLevel::Member);

    let msg = format!("{display_name} joined the room");
    store.post_system_message(room_id, &msg);
    Ok(())
}

pub fn leave_room(store: &mut Store, room_id: &str, user_id: &str) -> Result<(), String> {
    let (owner_id, has_member) = {
        let room = store.rooms.get(room_id).ok_or("Room not found")?;
        (room.owner_id.clone(), room.members.contains_key(user_id))
    };
    if !has_member {
        return Err("Not a member of this room".into());
    }
    if user_id == owner_id {
        return Err("Room owner cannot leave; transfer ownership first".into());
    }

    let display_name = store.users.get(user_id).unwrap().display_name.clone();
    store.rooms.get_mut(room_id).unwrap().members.remove(user_id);
    let msg = format!("{display_name} left the room");
    store.post_system_message(room_id, &msg);
    Ok(())
}

pub fn invite_user(
    store: &mut Store,
    room_id: &str,
    inviter_id: &str,
    invitee_id: &str,
) -> Result<(), String> {
    {
        let room = store.rooms.get(room_id).ok_or("Room not found")?;
        if !room.members.contains_key(inviter_id) {
            return Err("You are not a member of this room".into());
        }
        let role = room.members.get(inviter_id).unwrap();
        if *role != RoleLevel::Admin && *role != RoleLevel::Moderator {
            return Err("Only admins and moderators can invite users".into());
        }
        if !store.users.contains_key(invitee_id) {
            return Err("Invitee user not found".into());
        }
        if room.banned_users.contains(invitee_id) {
            return Err("That user is banned from this room".into());
        }
    }

    let invitee_name = store.users.get(invitee_id).unwrap().display_name.clone();
    let inviter_name = store.users.get(inviter_id).unwrap().display_name.clone();

    store
        .rooms
        .get_mut(room_id)
        .unwrap()
        .members
        .insert(invitee_id.to_string(), RoleLevel::Member);

    let msg = format!("{invitee_name} was invited by {inviter_name}");
    store.post_system_message(room_id, &msg);
    Ok(())
}

pub fn set_role(
    store: &mut Store,
    room_id: &str,
    actor_id: &str,
    target_id: &str,
    role: RoleLevel,
) -> Result<(), String> {
    let room = store.rooms.get_mut(room_id).ok_or("Room not found")?;
    if room.members.get(actor_id) != Some(&RoleLevel::Admin) {
        return Err("Only admins can change roles".into());
    }
    if !room.members.contains_key(target_id) {
        return Err("Target user is not a member".into());
    }
    if target_id == room.owner_id && role != RoleLevel::Admin {
        return Err("Cannot demote the room owner".into());
    }
    room.members.insert(target_id.to_string(), role);
    Ok(())
}

pub fn set_topic(
    store: &mut Store,
    room_id: &str,
    user_id: &str,
    topic: &str,
) -> Result<(), String> {
    {
        let room = store.rooms.get(room_id).ok_or("Room not found")?;
        let role = room.members.get(user_id);
        if role != Some(&RoleLevel::Admin) && role != Some(&RoleLevel::Moderator) {
            return Err("Insufficient permissions".into());
        }
    }
    store.rooms.get_mut(room_id).unwrap().topic = topic.to_string();
    let msg = format!("Room topic changed to: {topic}");
    store.post_system_message(room_id, &msg);
    Ok(())
}

pub fn get_members<'a>(store: &'a Store, room_id: &str) -> Result<&'a HashMap<String, RoleLevel>, String> {
    let room = store.rooms.get(room_id).ok_or("Room not found")?;
    Ok(&room.members)
}

pub fn transfer_ownership(
    store: &mut Store,
    room_id: &str,
    current_owner_id: &str,
    new_owner_id: &str,
) -> Result<(), String> {
    {
        let room = store.rooms.get(room_id).ok_or("Room not found")?;
        if room.owner_id != current_owner_id {
            return Err("Only the current owner can transfer ownership".into());
        }
        if !room.members.contains_key(new_owner_id) {
            return Err("New owner must be a room member".into());
        }
    }

    let new_owner_name = store.users.get(new_owner_id).unwrap().display_name.clone();
    let room = store.rooms.get_mut(room_id).unwrap();
    room.owner_id = new_owner_id.to_string();
    room.members.insert(new_owner_id.to_string(), RoleLevel::Admin);

    let msg = format!("Ownership transferred to {new_owner_name}");
    store.post_system_message(room_id, &msg);
    Ok(())
}

pub fn delete_room(store: &mut Store, room_id: &str, user_id: &str) -> Result<(), String> {
    let room = store.rooms.get(room_id).ok_or("Room not found")?;
    if room.owner_id != user_id {
        return Err("Only the room owner can delete the room".into());
    }
    let name = room.name.clone();
    store.rooms.remove(room_id);
    store.rooms_by_name.remove(&name);
    store.room_messages.remove(room_id);
    Ok(())
}
