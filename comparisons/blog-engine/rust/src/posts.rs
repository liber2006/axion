//! Blog post management module.

use crate::store::Store;
use crate::types::{PaginatedResult, Post, PostStatus, PostUpdate};
use chrono::Utc;
use rand::Rng;
use regex::Regex;
use std::collections::HashMap;

fn generate_id() -> String {
    let bytes: Vec<u8> = (0..8).map(|_| rand::thread_rng().gen()).collect();
    hex::encode(bytes)
}

/// Convert a title to a URL-friendly slug.
pub fn slugify(title: &str) -> String {
    let lower = title.to_lowercase();
    let re_non_word = Regex::new(r"[^\w\s-]").unwrap();
    let re_spaces = Regex::new(r"[\s_]+").unwrap();
    let re_dashes = Regex::new(r"-+").unwrap();

    let s = re_non_word.replace_all(&lower, "");
    let s = re_spaces.replace_all(&s, "-");
    let s = re_dashes.replace_all(&s, "-");
    s.trim_matches('-').to_string()
}

/// Convert markdown to HTML.
pub fn render_markdown(text: &str) -> String {
    let lines: Vec<&str> = text.split('\n').collect();
    let mut html_parts: Vec<String> = Vec::new();
    let mut in_code_block = false;
    let mut code_lang = String::new();
    let mut code_lines: Vec<String> = Vec::new();
    let mut in_list: Option<&str> = None; // "ul" or "ol"
    let mut list_items: Vec<String> = Vec::new();

    let header_re = Regex::new(r"^(#{1,6})\s+(.+)$").unwrap();
    let ul_re = Regex::new(r"^[-*+]\s+(.+)$").unwrap();
    let ol_re = Regex::new(r"^\d+\.\s+(.+)$").unwrap();

    let flush_list = |in_list: &mut Option<&str>,
                      list_items: &mut Vec<String>,
                      html_parts: &mut Vec<String>| {
        if let Some(tag) = *in_list {
            if !list_items.is_empty() {
                let items: String = list_items
                    .iter()
                    .map(|item| format!("<li>{}</li>", process_inline(item)))
                    .collect::<Vec<_>>()
                    .join("");
                html_parts.push(format!("<{tag}>{items}</{tag}>"));
                list_items.clear();
            }
            *in_list = None;
        }
    };

    for line in &lines {
        // Fenced code blocks
        if line.trim().starts_with("```") {
            if in_code_block {
                let lang_attr = if code_lang.is_empty() {
                    String::new()
                } else {
                    format!(" class=\"language-{code_lang}\"")
                };
                let content = code_lines.join("\n");
                html_parts.push(format!("<pre><code{lang_attr}>{content}</code></pre>"));
                code_lines.clear();
                in_code_block = false;
                code_lang.clear();
            } else {
                flush_list(&mut in_list, &mut list_items, &mut html_parts);
                in_code_block = true;
                code_lang = line.trim().trim_start_matches('`').trim().to_string();
            }
            continue;
        }

        if in_code_block {
            code_lines.push(line.to_string());
            continue;
        }

        let stripped = line.trim();

        if stripped.is_empty() {
            flush_list(&mut in_list, &mut list_items, &mut html_parts);
            continue;
        }

        // Headers
        if let Some(caps) = header_re.captures(stripped) {
            flush_list(&mut in_list, &mut list_items, &mut html_parts);
            let level = caps[1].len();
            let content = process_inline(&caps[2]);
            html_parts.push(format!("<h{level}>{content}</h{level}>"));
            continue;
        }

        // Unordered list
        if let Some(caps) = ul_re.captures(stripped) {
            if in_list != Some("ul") {
                flush_list(&mut in_list, &mut list_items, &mut html_parts);
                in_list = Some("ul");
            }
            list_items.push(caps[1].to_string());
            continue;
        }

        // Ordered list
        if let Some(caps) = ol_re.captures(stripped) {
            if in_list != Some("ol") {
                flush_list(&mut in_list, &mut list_items, &mut html_parts);
                in_list = Some("ol");
            }
            list_items.push(caps[1].to_string());
            continue;
        }

        // Paragraph
        flush_list(&mut in_list, &mut list_items, &mut html_parts);
        html_parts.push(format!("<p>{}</p>", process_inline(stripped)));
    }

    flush_list(&mut in_list, &mut list_items, &mut html_parts);
    html_parts.join("\n")
}

fn process_inline(text: &str) -> String {
    let mut result = text.to_string();

    // Inline code
    let re = Regex::new(r"`([^`]+)`").unwrap();
    result = re.replace_all(&result, "<code>$1</code>").to_string();

    // Bold
    let re = Regex::new(r"\*\*(.+?)\*\*").unwrap();
    result = re.replace_all(&result, "<strong>$1</strong>").to_string();
    let re = Regex::new(r"__(.+?)__").unwrap();
    result = re.replace_all(&result, "<strong>$1</strong>").to_string();

    // Italic
    let re = Regex::new(r"\*(.+?)\*").unwrap();
    result = re.replace_all(&result, "<em>$1</em>").to_string();
    let re = Regex::new(r"_(.+?)_").unwrap();
    result = re.replace_all(&result, "<em>$1</em>").to_string();

    // Links
    let re = Regex::new(r"\[([^\]]+)\]\(([^)]+)\)").unwrap();
    result = re
        .replace_all(&result, r#"<a href="$2">$1</a>"#)
        .to_string();

    result
}

fn paginate<T: Clone>(items: &[T], page: usize, per_page: usize) -> PaginatedResult<T> {
    let total = items.len();
    let total_pages = if total == 0 {
        1
    } else {
        (total + per_page - 1) / per_page
    };
    let page = page.max(1).min(total_pages);
    let start = (page - 1) * per_page;
    let end = (start + per_page).min(total);

    PaginatedResult {
        items: items[start..end].to_vec(),
        page,
        per_page,
        total,
        total_pages,
    }
}

pub struct PostService<'a> {
    store: &'a Store,
}

impl<'a> PostService<'a> {
    pub fn new(store: &'a Store) -> Self {
        Self { store }
    }

    pub fn create(
        &self,
        title: &str,
        body: &str,
        author_id: &str,
        tags: Vec<String>,
        status: PostStatus,
    ) -> Post {
        let post_id = generate_id();
        let now = Utc::now().format("%Y-%m-%dT%H:%M:%SZ").to_string();
        let mut slug = slugify(title);

        let existing: Vec<Post> = self.store.query("posts", |p: &Post| p.slug == slug);
        if !existing.is_empty() {
            slug = format!("{}-{}", slug, &post_id[..6]);
        }

        let post = Post {
            id: post_id.clone(),
            title: title.to_string(),
            slug,
            body: body.to_string(),
            html: render_markdown(body),
            author_id: author_id.to_string(),
            tags,
            status,
            created_at: now.clone(),
            updated_at: now,
        };

        self.store.put("posts", &post_id, &post);
        post
    }

    pub fn get_by_id(&self, post_id: &str) -> Option<Post> {
        self.store.get("posts", post_id)
    }

    pub fn get_by_slug(&self, slug: &str) -> Option<Post> {
        let results: Vec<Post> = self.store.query("posts", |p: &Post| p.slug == slug);
        results.into_iter().next()
    }

    pub fn update(&self, post_id: &str, fields: PostUpdate) -> Option<Post> {
        let mut post: Post = self.store.get("posts", post_id)?;

        if let Some(title) = fields.title {
            post.slug = slugify(&title);
            post.title = title;
        }
        if let Some(body) = fields.body {
            post.html = render_markdown(&body);
            post.body = body;
        }
        if let Some(tags) = fields.tags {
            post.tags = tags;
        }
        if let Some(status) = fields.status {
            post.status = status;
        }

        post.updated_at = Utc::now().format("%Y-%m-%dT%H:%M:%SZ").to_string();
        self.store.put("posts", post_id, &post);
        Some(post)
    }

    pub fn delete(&self, post_id: &str) -> bool {
        self.store.delete("posts", post_id)
    }

    pub fn list_published(&self, page: usize, per_page: usize) -> PaginatedResult<Post> {
        let mut posts: Vec<Post> = self
            .store
            .query("posts", |p: &Post| p.status == PostStatus::Published);
        posts.sort_by(|a, b| b.created_at.cmp(&a.created_at));
        paginate(&posts, page, per_page)
    }

    pub fn list_drafts(
        &self,
        author_id: &str,
        page: usize,
        per_page: usize,
    ) -> PaginatedResult<Post> {
        let mut posts: Vec<Post> = self.store.query("posts", |p: &Post| {
            p.status == PostStatus::Draft && p.author_id == author_id
        });
        posts.sort_by(|a, b| b.created_at.cmp(&a.created_at));
        paginate(&posts, page, per_page)
    }

    pub fn list_by_tag(&self, tag: &str, page: usize, per_page: usize) -> PaginatedResult<Post> {
        let mut posts: Vec<Post> = self.store.query("posts", |p: &Post| {
            p.status == PostStatus::Published && p.tags.contains(&tag.to_string())
        });
        posts.sort_by(|a, b| b.created_at.cmp(&a.created_at));
        paginate(&posts, page, per_page)
    }

    pub fn archive(&self) -> HashMap<String, HashMap<String, Vec<Post>>> {
        let posts: Vec<Post> = self
            .store
            .query("posts", |p: &Post| p.status == PostStatus::Published);
        let mut archive: HashMap<String, HashMap<String, Vec<Post>>> = HashMap::new();

        for post in posts {
            let date = &post.created_at[..10];
            let parts: Vec<&str> = date.split('-').collect();
            if parts.len() >= 2 {
                archive
                    .entry(parts[0].to_string())
                    .or_default()
                    .entry(parts[1].to_string())
                    .or_default()
                    .push(post);
            }
        }

        for year in archive.values_mut() {
            for month in year.values_mut() {
                month.sort_by(|a, b| b.created_at.cmp(&a.created_at));
            }
        }

        archive
    }

    pub fn related(&self, post_id: &str, limit: usize) -> Vec<Post> {
        let post: Post = match self.store.get("posts", post_id) {
            Some(p) => p,
            None => return vec![],
        };

        if post.tags.is_empty() {
            return vec![];
        }

        let post_tags: std::collections::HashSet<&String> = post.tags.iter().collect();

        let mut candidates: Vec<Post> = self.store.query("posts", |p: &Post| {
            p.id != post_id
                && p.status == PostStatus::Published
                && p.tags.iter().any(|t| post_tags.contains(t))
        });

        candidates.sort_by(|a, b| {
            let a_shared = a.tags.iter().filter(|t| post_tags.contains(t)).count();
            let b_shared = b.tags.iter().filter(|t| post_tags.contains(t)).count();
            b_shared.cmp(&a_shared)
        });

        candidates.truncate(limit);
        candidates
    }
}
