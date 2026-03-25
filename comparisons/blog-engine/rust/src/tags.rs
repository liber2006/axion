//! Tag management module.

use crate::store::Store;
use crate::types::{Post, PostStatus, Tag, TagCloudEntry};
use chrono::Utc;
use rand::Rng;
use std::collections::HashMap;

fn generate_id() -> String {
    let bytes: Vec<u8> = (0..8).map(|_| rand::thread_rng().gen()).collect();
    hex::encode(bytes)
}

pub struct TagService<'a> {
    store: &'a Store,
}

impl<'a> TagService<'a> {
    pub fn new(store: &'a Store) -> Self {
        Self { store }
    }

    pub fn create(&self, name: &str, description: &str) -> Tag {
        let existing: Vec<Tag> = self
            .store
            .query("tags", |t: &Tag| t.name.to_lowercase() == name.to_lowercase());
        if let Some(tag) = existing.into_iter().next() {
            return tag;
        }

        let tag_id = generate_id();
        let tag = Tag {
            id: tag_id.clone(),
            name: name.to_string(),
            slug: name.to_lowercase().replace(' ', "-"),
            description: description.to_string(),
            created_at: Utc::now().format("%Y-%m-%dT%H:%M:%SZ").to_string(),
        };

        self.store.put("tags", &tag_id, &tag);
        tag
    }

    pub fn get(&self, tag_id: &str) -> Option<Tag> {
        self.store.get("tags", tag_id)
    }

    pub fn get_by_name(&self, name: &str) -> Option<Tag> {
        let results: Vec<Tag> = self
            .store
            .query("tags", |t: &Tag| t.name.to_lowercase() == name.to_lowercase());
        results.into_iter().next()
    }

    pub fn list_all(&self) -> Vec<Tag> {
        let mut tags: Vec<Tag> = self.store.get_all("tags");
        tags.sort_by(|a, b| a.name.to_lowercase().cmp(&b.name.to_lowercase()));
        tags
    }

    pub fn update(
        &self,
        tag_id: &str,
        name: Option<&str>,
        description: Option<&str>,
    ) -> Option<Tag> {
        let mut tag: Tag = self.store.get("tags", tag_id)?;

        if let Some(name) = name {
            tag.name = name.to_string();
            tag.slug = name.to_lowercase().replace(' ', "-");
        }
        if let Some(desc) = description {
            tag.description = desc.to_string();
        }

        self.store.put("tags", tag_id, &tag);
        Some(tag)
    }

    pub fn delete(&self, tag_id: &str) -> bool {
        let tag: Tag = match self.store.get("tags", tag_id) {
            Some(t) => t,
            None => return false,
        };

        let posts: Vec<Post> = self
            .store
            .query("posts", |p: &Post| p.tags.contains(&tag.name));
        for mut post in posts {
            post.tags.retain(|t| t != &tag.name);
            self.store.put("posts", &post.id, &post);
        }

        self.store.delete("tags", tag_id)
    }

    pub fn tag_cloud(&self) -> Vec<TagCloudEntry> {
        let published: Vec<Post> = self
            .store
            .query("posts", |p: &Post| p.status == PostStatus::Published);

        let mut counts: HashMap<String, usize> = HashMap::new();
        for post in &published {
            for tag_name in &post.tags {
                *counts.entry(tag_name.clone()).or_default() += 1;
            }
        }

        let all_tags: Vec<Tag> = self.store.get_all("tags");
        let mut cloud: Vec<TagCloudEntry> = all_tags
            .into_iter()
            .map(|tag| {
                let count = counts.get(&tag.name).copied().unwrap_or(0);
                TagCloudEntry { tag, count }
            })
            .collect();

        cloud.sort_by(|a, b| b.count.cmp(&a.count));
        cloud
    }
}
