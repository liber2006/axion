//! Comment system module with nested replies.

use crate::store::Store;
use crate::types::{Comment, CommentTree, Post};
use chrono::Utc;
use rand::Rng;
use std::collections::HashMap;

fn generate_id() -> String {
    let bytes: Vec<u8> = (0..8).map(|_| rand::thread_rng().gen()).collect();
    hex::encode(bytes)
}

pub struct CommentService<'a> {
    store: &'a Store,
}

impl<'a> CommentService<'a> {
    pub fn new(store: &'a Store) -> Self {
        Self { store }
    }

    pub fn create(
        &self,
        post_id: &str,
        author_id: &str,
        body: &str,
        parent_id: Option<&str>,
    ) -> Result<Comment, String> {
        let _post: Post = self
            .store
            .get("posts", post_id)
            .ok_or_else(|| format!("Post '{post_id}' not found"))?;

        if let Some(pid) = parent_id {
            let parent: Comment = self
                .store
                .get("comments", pid)
                .ok_or_else(|| format!("Parent comment '{pid}' not found"))?;
            if parent.post_id != post_id {
                return Err("Parent comment belongs to a different post".into());
            }
        }

        let comment_id = generate_id();
        let now = Utc::now().format("%Y-%m-%dT%H:%M:%SZ").to_string();

        let comment = Comment {
            id: comment_id.clone(),
            post_id: post_id.to_string(),
            author_id: author_id.to_string(),
            body: body.to_string(),
            parent_id: parent_id.map(|s| s.to_string()),
            created_at: now.clone(),
            updated_at: now,
        };

        self.store.put("comments", &comment_id, &comment);
        Ok(comment)
    }

    pub fn get(&self, comment_id: &str) -> Option<Comment> {
        self.store.get("comments", comment_id)
    }

    pub fn update(&self, comment_id: &str, body: &str) -> Option<Comment> {
        let mut comment: Comment = self.store.get("comments", comment_id)?;
        comment.body = body.to_string();
        comment.updated_at = Utc::now().format("%Y-%m-%dT%H:%M:%SZ").to_string();
        self.store.put("comments", comment_id, &comment);
        Some(comment)
    }

    pub fn delete(&self, comment_id: &str) -> bool {
        let comment: Comment = match self.store.get("comments", comment_id) {
            Some(c) => c,
            None => return false,
        };

        // Recursively delete children
        let children: Vec<Comment> = self
            .store
            .query("comments", |c: &Comment| c.parent_id.as_deref() == Some(comment_id));
        for child in children {
            self.delete(&child.id);
        }

        self.store.delete("comments", &comment.id)
    }

    pub fn list_for_post(&self, post_id: &str) -> Vec<CommentTree> {
        let mut all_comments: Vec<Comment> = self
            .store
            .query("comments", |c: &Comment| c.post_id == post_id);
        all_comments.sort_by(|a, b| a.created_at.cmp(&b.created_at));

        let mut by_id: HashMap<String, CommentTree> = HashMap::new();
        let order: Vec<String> = all_comments.iter().map(|c| c.id.clone()).collect();

        for comment in all_comments {
            by_id.insert(
                comment.id.clone(),
                CommentTree {
                    comment,
                    replies: vec![],
                },
            );
        }

        let mut roots: Vec<CommentTree> = Vec::new();

        // Process in order; build tree bottom-up is tricky, so we iterate
        // and collect parent-child relationships.
        let mut children_map: HashMap<String, Vec<String>> = HashMap::new();
        let mut root_ids: Vec<String> = Vec::new();

        for id in &order {
            let node = by_id.get(id).unwrap();
            if let Some(ref parent_id) = node.comment.parent_id {
                if by_id.contains_key(parent_id) {
                    children_map.entry(parent_id.clone()).or_default().push(id.clone());
                } else {
                    root_ids.push(id.clone());
                }
            } else {
                root_ids.push(id.clone());
            }
        }

        fn build_tree(
            id: &str,
            by_id: &mut HashMap<String, CommentTree>,
            children_map: &HashMap<String, Vec<String>>,
        ) -> CommentTree {
            let mut node = by_id.remove(id).unwrap();
            if let Some(child_ids) = children_map.get(id) {
                for child_id in child_ids {
                    node.replies.push(build_tree(child_id, by_id, children_map));
                }
            }
            node
        }

        for root_id in &root_ids {
            roots.push(build_tree(root_id, &mut by_id, &children_map));
        }

        roots
    }

    pub fn count_for_post(&self, post_id: &str) -> usize {
        self.store
            .query::<Comment, _>("comments", |c: &Comment| c.post_id == post_id)
            .len()
    }
}
