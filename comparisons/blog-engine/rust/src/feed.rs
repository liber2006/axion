//! RSS feed generation module.

use crate::store::Store;
use crate::types::{Post, PostStatus};
use chrono::NaiveDateTime;

fn escape_xml(text: &str) -> String {
    text.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
        .replace('\'', "&apos;")
}

fn format_rss_date(iso_date: &str) -> String {
    NaiveDateTime::parse_from_str(iso_date, "%Y-%m-%dT%H:%M:%SZ")
        .map(|dt| dt.format("%a, %d %b %Y %H:%M:%S +0000").to_string())
        .unwrap_or_else(|_| iso_date.to_string())
}

pub struct FeedService<'a> {
    store: &'a Store,
    pub site_title: String,
    pub site_url: String,
    pub site_description: String,
}

impl<'a> FeedService<'a> {
    pub fn new(
        store: &'a Store,
        site_title: &str,
        site_url: &str,
        site_description: &str,
    ) -> Self {
        Self {
            store,
            site_title: site_title.to_string(),
            site_url: site_url.to_string(),
            site_description: site_description.to_string(),
        }
    }

    pub fn generate(&self, limit: usize, tag: Option<&str>) -> String {
        let mut posts: Vec<Post> = if let Some(tag) = tag {
            self.store.query("posts", |p: &Post| {
                p.status == PostStatus::Published && p.tags.contains(&tag.to_string())
            })
        } else {
            self.store
                .query("posts", |p: &Post| p.status == PostStatus::Published)
        };

        posts.sort_by(|a, b| b.created_at.cmp(&a.created_at));
        posts.truncate(limit);

        let items: String = posts.iter().map(|p| self.render_item(p)).collect::<Vec<_>>().join("\n");
        let build_date = chrono::Utc::now()
            .format("%a, %d %b %Y %H:%M:%S +0000")
            .to_string();

        format!(
            r#"<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{}</title>
    <link>{}</link>
    <description>{}</description>
    <lastBuildDate>{}</lastBuildDate>
    <atom:link href="{}/feed.xml" rel="self" type="application/rss+xml"/>
{}
  </channel>
</rss>"#,
            escape_xml(&self.site_title),
            escape_xml(&self.site_url),
            escape_xml(&self.site_description),
            build_date,
            escape_xml(&self.site_url),
            items
        )
    }

    fn render_item(&self, post: &Post) -> String {
        let url = format!("{}/posts/{}", self.site_url, post.slug);
        let categories: String = post
            .tags
            .iter()
            .map(|tag| format!("      <category>{}</category>", escape_xml(tag)))
            .collect::<Vec<_>>()
            .join("\n");

        format!(
            r#"    <item>
      <title>{}</title>
      <link>{}</link>
      <guid isPermaLink="true">{}</guid>
      <pubDate>{}</pubDate>
      <description>{}</description>
{}
    </item>"#,
            escape_xml(&post.title),
            escape_xml(&url),
            escape_xml(&url),
            format_rss_date(&post.created_at),
            escape_xml(&post.html),
            categories
        )
    }
}
