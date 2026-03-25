@module shortener

@gen_code
fn generate_short_code(length: int) -> str
  pre: length >= 4 && length <= 12
  post: result.length == length
  desc: "Generate a random alphanumeric short code of given length."

@gen_code_default
fn generate_default_code() -> str
  post: result.length == 6
  desc: "Generate a 6-character short code using default length."

@validate_url
fn validate_url(url: str) -> dict
  pre: url != ""
  desc: "Validate a URL. Returns {valid: bool, error: str|null, normalized: str}."

@validate_custom_code
fn validate_custom_code(code: str) -> dict
  pre: code != ""
  desc: "Validate a custom short code. Must be 3-20 alphanumeric/hyphen chars."

@normalize
fn normalize_url(url: str) -> str
  pre: url != ""
  desc: "Normalize URL: add scheme if missing, lowercase domain, strip trailing slash."

@has_scheme
fn has_scheme(url: str) -> bool
  desc: "Check if URL has http:// or https:// scheme."

@add_scheme
fn add_scheme(url: str) -> str
  desc: "Prepend https:// if no scheme present."

@strip_trailing
fn strip_trailing_slash(url: str) -> str
  desc: "Remove trailing slash from URL path."

@extract_domain
fn extract_domain(url: str) -> str
  pre: url != ""
  desc: "Extract domain from URL string."

@is_blacklisted
fn is_blacklisted_domain(domain: str) -> bool
  desc: "Check if domain is in the blacklist."

@charset
fn get_charset() -> str
  post: result.length == 62
  desc: "Return alphanumeric charset for code generation."

@code_entropy
fn calculate_entropy(length: int) -> float
  pre: length > 0
  desc: "Calculate bits of entropy for given code length."

@collision_prob
fn collision_probability(length: int, count: int) -> float
  desc: "Estimate collision probability given code length and existing URL count."
