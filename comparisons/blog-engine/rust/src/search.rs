//! Full-text search module.

use crate::store::Store;
use crate::types::{PaginatedResult, Post, PostStatus};
use regex::Regex;

pub struct SearchService<'a> {
    store: &'a Store,
}

impl<'a> SearchService<'a> {
    pub fn new(store: &'a Store) -> Self {
        Self { store }
    }

    pub fn search(
        &self,
        query: &str,
        page: usize,
        per_page: usize,
    ) -> PaginatedResult<Post> {
        let trimmed = query.trim();
        if trimmed.is_empty() {
            return PaginatedResult {
                items: vec![],
                page: 1,
                per_page,
                total: 0,
                total_pages: 0,
            };
        }

        let terms: Vec<String> = trimmed
            .to_lowercase()
            .split_whitespace()
            .map(|s| s.to_string())
            .collect();

        let published: Vec<Post> = self
            .store
            .query("posts", |p: &Post| p.status == PostStatus::Published);

        let mut scored: Vec<(f64, Post)> = published
            .into_iter()
            .filter_map(|post| {
                let score = self.score(&post, &terms);
                if score > 0.0 {
                    Some((score, post))
                } else {
                    None
                }
            })
            .collect();

        scored.sort_by(|a, b| b.0.partial_cmp(&a.0).unwrap_or(std::cmp::Ordering::Equal));
        let results: Vec<Post> = scored.into_iter().map(|(_, post)| post).collect();

        let total = results.len();
        let total_pages = if total == 0 {
            0
        } else {
            (total + per_page - 1) / per_page
        };
        let page = page.max(1).min(total_pages.max(1));
        let start = (page - 1) * per_page;
        let end = (start + per_page).min(total);

        PaginatedResult {
            items: results[start..end].to_vec(),
            page,
            per_page,
            total,
            total_pages,
        }
    }

    fn score(&self, post: &Post, terms: &[String]) -> f64 {
        let title = post.title.to_lowercase();
        let body = post.body.to_lowercase();
        let tags = post.tags.join(" ").to_lowercase();

        let mut score = 0.0;
        for term in terms {
            let escaped = regex::escape(term);
            if let Ok(re) = Regex::new(&escaped) {
                score += re.find_iter(&title).count() as f64 * 3.0;
                score += re.find_iter(&tags).count() as f64 * 2.0;
                score += re.find_iter(&body).count() as f64 * 1.0;
            }
        }
        score
    }
}
