@module feed

@generate_rss
fn generate_rss(limit: int) -> str
  pre: limit > 0
  desc: "Generates RSS 2.0 XML feed with N most recent published posts"

@generate_atom
fn generate_atom(limit: int) -> str
  pre: limit > 0
  desc: "Generates Atom XML feed with N most recent published posts"

@rss_item
fn format_rss_item(post: dict) -> str
  desc: "Formats single post as RSS <item> XML element"

@atom_entry
fn format_atom_entry(post: dict) -> str
  desc: "Formats single post as Atom <entry> XML element"

@xml_escape
fn xml_escape(text: str) -> str
  desc: "Escapes &, <, >, \" for safe XML inclusion"

@feed_etag
fn feed_etag(content: str) -> str
  desc: "Generates MD5 etag for conditional feed responses"

@conditional_feed
fn conditional_feed(format: str, etag: str) -> dict
  desc: "Returns feed with 304 if etag matches, 200 with new content otherwise"

@category_feed_rss
fn category_feed_rss(tag: str, limit: int) -> str
  desc: "Generates RSS feed filtered to posts with specific tag"
