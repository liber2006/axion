@module comments

@create_comment
fn create_comment(post_id: str, author: str, email: str, body: str) -> dict
  pre: post_id != ""
  pre: body != ""
  desc: "Creates top-level comment on a post"

@create_reply
fn create_reply(parent_id: str, author: str, email: str, body: str) -> dict
  pre: parent_id != ""
  desc: "Creates reply to existing comment, inherits post_id from parent"

@get_comment
fn get_comment(id: str) -> dict
  desc: "Retrieves comment by id"

@delete_comment
fn delete_comment(id: str) -> void
  desc: "Recursively deletes comment and all its replies"

@list_comments
fn list_comments(post_id: str) -> list
  desc: "Returns top-level comments for a post sorted by creation time"

@get_replies
fn get_replies(comment_id: str) -> list
  desc: "Returns direct replies to a comment"

@comment_tree
fn comment_tree(post_id: str) -> list
  desc: "Returns nested comment tree with 2 levels of replies"

@comment_count
fn comment_count(post_id: str) -> int
  post: result >= 0
  desc: "Total comments (including replies) on a post"

@recent_comments
fn recent_comments(limit: int) -> list
  desc: "Returns N most recent comments across all posts"

@comments_by_author
fn comments_by_author(author: str) -> list
  desc: "Returns all comments by a given author name"

@delete_by_post
fn delete_by_post(post_id: str) -> void
  desc: "Removes all comments associated with a post"

@update_comment
fn update_comment(id: str, body: str) -> dict
  desc: "Updates comment body text"

@comment_stats
fn comment_stats(post_id: str) -> dict
  desc: "Returns stats: total, top_level, replies counts"

@paginated_comments
fn paginated_comments(post_id: str, page: int, page_size: int) -> dict
  desc: "Returns paginated top-level comments"

@flag_comment
fn flag_comment(id: str) -> dict
  desc: "Flags comment for moderation review"
