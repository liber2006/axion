@module posts

@slugify
fn slugify(title: str) -> str
  pre: title != ""
  post: result != ""
  desc: "Converts title to URL-safe slug: lowercase, spaces to hyphens, strip special chars"

@create_post
fn create_post(title: str, body: str, tags: list, author: str) -> dict
  pre: title != ""
  pre: body != ""
  desc: "Creates new post as draft with auto-generated id, slug, timestamps"

@get_post
fn get_post(id: str) -> dict
  desc: "Retrieves post by id, returns false if not found"

@get_by_slug
fn get_by_slug(slug: str) -> dict
  desc: "Retrieves post by URL slug"

@update_post
fn update_post(id: str, updates: dict) -> dict
  desc: "Merges updates into post, re-slugifies if title changed, reindexes search"

@delete_post
fn delete_post(id: str) -> void
  desc: "Removes post, unlinks tags, removes search index"

@publish
fn publish_post(id: str) -> dict
  desc: "Sets post status to published with current timestamp"

@unpublish
fn unpublish_post(id: str) -> dict
  desc: "Reverts post to draft status"

@schedule
fn schedule_post(id: str, publish_at: float) -> dict
  pre: publish_at > 0.0
  desc: "Schedules post for future publication at given timestamp"

@process_scheduled
fn process_scheduled_posts() -> list
  desc: "Publishes all posts whose scheduled time has passed"

@list_published
fn list_published(page: int, page_size: int) -> dict
  desc: "Returns paginated published posts sorted by publish date descending"

@list_drafts
fn list_drafts() -> list
  desc: "Returns all draft posts"

@list_by_author
fn list_by_author(author: str, page: int, page_size: int) -> dict
  desc: "Returns paginated posts by a specific author"

@archive_by_month
fn archive_by_month(year: int, month: int) -> list
  pre: year > 2000
  pre: month >= 1
  pre: month <= 12
  desc: "Returns published posts from a specific year/month"

@archive_months
fn archive_months() -> list
  desc: "Returns sorted unique YYYY-MM strings of all published post months"

@related_posts
fn related_posts(id: str, limit: int) -> list
  desc: "Finds posts sharing the most tags with given post, sorted by relevance"

@markdown_to_html
fn markdown_to_html(markdown: str) -> str
  desc: "Converts markdown to HTML: headers, bold, italic, links, code blocks, lists"

@render_post
fn render_post(post: dict) -> dict
  desc: "Adds 'html' key with rendered markdown body to post dict"

@increment_views
fn increment_views(id: str) -> dict
  desc: "Increments post view counter by 1"

@post_summary
fn post_summary(post: dict, length: int) -> str
  desc: "Returns truncated body text with ellipsis if exceeding length"
