@module search

@tokenize
fn tokenize(text: str) -> list
  desc: "Splits text into lowercase tokens >2 chars, removes duplicates"

@index_post
fn index_post(post: dict) -> void
  desc: "Tokenizes post title+body+tags and stores in search index"

@remove_idx
fn remove_index(post_id: str) -> void
  desc: "Removes post from search index"

@search
fn full_text_search(query: str) -> list
  desc: "Tokenizes query, scores index entries by matching token count, returns sorted results"

@search_paginated
fn search_paginated(query: str, page: int, page_size: int) -> dict
  desc: "Full-text search with pagination"

@search_by_tag
fn search_by_tag(tag: str) -> list
  desc: "Finds indexed posts containing tag token"

@search_by_title
fn search_by_title(title: str) -> list
  desc: "Finds posts with matching title substring"

@advanced_search
fn advanced_search(criteria: dict) -> list
  desc: "Multi-field search: optional query and title filters combined"

@reindex_all
fn reindex_all() -> void
  desc: "Clears index and re-indexes all posts"

@search_stats
fn search_stats() -> dict
  desc: "Returns index stats: indexed_posts count, total_tokens count"

@suggest
fn suggest(prefix: str) -> list
  desc: "Returns up to 5 post titles matching prefix"

@highlight
fn highlight(text: str, query: str) -> str
  desc: "Wraps matching tokens in <mark> tags"
