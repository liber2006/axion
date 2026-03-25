//! Markdown Blog Engine - Rust Implementation
//!
//! A complete blog engine with markdown rendering, tag management,
//! full-text search, comments, RSS feeds, and token-based auth.

mod auth;
mod comments;
mod feed;
mod posts;
mod search;
mod store;
mod tags;
mod types;

use auth::AuthService;
use comments::CommentService;
use feed::FeedService;
use posts::PostService;
use search::SearchService;
use store::Store;
use tags::TagService;
use types::PostStatus;

/// Main entry point composing all services with a shared store.
struct BlogEngine {
    store: Store,
}

struct BlogServices<'a> {
    auth: AuthService<'a>,
    posts: PostService<'a>,
    tags: TagService<'a>,
    search: SearchService<'a>,
    comments: CommentService<'a>,
    feed: FeedService<'a>,
}

impl BlogEngine {
    fn new(data_dir: Option<&str>) -> Self {
        Self {
            store: Store::new(data_dir),
        }
    }

    fn services(
        &self,
        site_title: &str,
        site_url: &str,
        site_description: &str,
    ) -> BlogServices<'_> {
        BlogServices {
            auth: AuthService::new(&self.store),
            posts: PostService::new(&self.store),
            tags: TagService::new(&self.store),
            search: SearchService::new(&self.store),
            comments: CommentService::new(&self.store),
            feed: FeedService::new(&self.store, site_title, site_url, site_description),
        }
    }
}

fn main() {
    let engine = BlogEngine::new(None);
    let svc = engine.services("My Blog", "https://example.com", "A markdown blog");

    // Register and login
    let user = svc
        .auth
        .register("alice", "secret123", "Alice Johnson")
        .expect("Failed to register");
    let token = svc
        .auth
        .login("alice", "secret123")
        .expect("Failed to login");
    let current_user = svc
        .auth
        .validate_token(&token)
        .expect("Failed to validate token");
    println!("Logged in as: {}", current_user.display_name);

    // Create tags
    svc.tags.create("rust", "Rust programming language");
    svc.tags.create("tutorial", "Step-by-step guides");
    svc.tags.create("web", "Web development");

    // Create posts
    let post1 = svc.posts.create(
        "Getting Started with Rust",
        "# Getting Started\n\nRust is a **great** language.\n\n## Features\n\n- Memory safety\n- Zero-cost abstractions\n- Great community\n\n```rust\nfn main() {\n    println!(\"Hello, World!\");\n}\n```\n\nVisit [rust-lang.org](https://rust-lang.org) for more.",
        &user.id,
        vec!["rust".into(), "tutorial".into()],
        PostStatus::Published,
    );

    let post2 = svc.posts.create(
        "Web Development Basics",
        "# Web Dev\n\nLearn the *fundamentals* of web development.\n\n1. HTML\n2. CSS\n3. JavaScript",
        &user.id,
        vec!["web".into(), "tutorial".into()],
        PostStatus::Published,
    );

    let _post3 = svc.posts.create(
        "My Draft Post",
        "This is not ready yet.",
        &user.id,
        vec![],
        PostStatus::Draft,
    );

    println!("\nCreated post: {} (slug: {})", post1.title, post1.slug);
    println!(
        "HTML preview: {}...",
        &post1.html[..post1.html.len().min(100)]
    );

    // Comments
    let comment = svc
        .comments
        .create(&post1.id, &user.id, "Great article!", None)
        .expect("Failed to create comment");
    let _reply = svc
        .comments
        .create(&post1.id, &user.id, "Thanks!", Some(&comment.id))
        .expect("Failed to create reply");
    let tree = svc.comments.list_for_post(&post1.id);
    println!(
        "\nComments on post: {} top-level, {} replies",
        tree.len(),
        tree.first().map(|t| t.replies.len()).unwrap_or(0)
    );

    // Search
    let results = svc.search.search("rust", 1, 10);
    println!("\nSearch 'rust': {} result(s)", results.total);

    // Tag cloud
    let cloud = svc.tags.tag_cloud();
    println!(
        "\nTag cloud: {:?}",
        cloud
            .iter()
            .map(|t| format!("{}({})", t.tag.name, t.count))
            .collect::<Vec<_>>()
    );

    // Pagination
    let page = svc.posts.list_published(1, 2);
    println!(
        "\nPublished: {} posts, page {}/{}",
        page.total, page.page, page.total_pages
    );

    // Related posts
    let related = svc.posts.related(&post1.id, 5);
    println!(
        "Related to '{}': {:?}",
        post1.title,
        related.iter().map(|p| &p.title).collect::<Vec<_>>()
    );

    // Archive
    let archive = svc.posts.archive();
    println!("\nArchive: {:?}", archive.keys().collect::<Vec<_>>());

    // RSS
    let rss = svc.feed.generate(10, None);
    println!("\nRSS feed length: {} chars", rss.len());
    println!("{}...", &rss[..rss.len().min(200)]);

    // Drafts
    let drafts = svc.posts.list_drafts(&user.id, 1, 10);
    println!(
        "\nDrafts: {:?}",
        drafts.items.iter().map(|d| &d.title).collect::<Vec<_>>()
    );

    // Logout
    svc.auth.logout(&token);
    println!("\nLogged out successfully.");
}
