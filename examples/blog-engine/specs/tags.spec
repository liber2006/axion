@module tags

@create_tag
fn create_tag(name: str, description: str) -> dict
  pre: name != ""
  desc: "Creates tag with auto-generated id and slug, errors if name exists"

@get_tag
fn get_tag(id: str) -> dict
  desc: "Retrieves tag by id"

@get_by_name
fn get_by_name(name: str) -> dict
  desc: "Retrieves tag by name"

@get_by_slug
fn get_by_slug(slug: str) -> dict
  desc: "Retrieves tag by URL slug"

@update_tag
fn update_tag(id: str, updates: dict) -> dict
  desc: "Updates tag fields"

@delete_tag
fn delete_tag(id: str) -> void
  desc: "Removes tag and unlinks from all posts"

@list_tags
fn list_tags() -> list
  desc: "Returns all tags"

@tag_cloud
fn tag_cloud() -> list
  desc: "Returns tags with live post_count and weight (1-5) for cloud rendering"

@link_post_tag
fn link_post_tag(post_id: str, tag_name: str) -> void
  desc: "Associates tag with post, auto-creates tag if needed"

@unlink_post_tag
fn unlink_post_tag(post_id: str, tag_name: str) -> void
  desc: "Removes tag association from post"

@posts_by_tag
fn posts_by_tag(tag_name: str) -> list
  desc: "Returns all published posts with given tag"

@popular_tags
fn popular_tags(limit: int) -> list
  desc: "Returns top N tags by post count"

@merge_tags
fn merge_tags(source: str, target: str) -> void
  desc: "Moves all posts from source tag to target, deletes source"

@rename_tag
fn rename_tag(old_name: str, new_name: str) -> dict
  desc: "Renames tag and updates all post references"

@tag_stats
fn tag_stats() -> dict
  desc: "Returns aggregate stats: total_tags, total_posts, avg_tags_per_post"
