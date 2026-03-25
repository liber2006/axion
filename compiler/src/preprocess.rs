//! Dictionary preprocessor for Axion `#D` directives.
//!
//! Expands `#D alias=expansion` lines at the top of `.ax` files. Aliases are
//! replaced with word-boundary awareness, longest-first, and only outside
//! string literals.

/// Expand all `#D` dictionary headers in the source.
///
/// Lines beginning with `#D ` at the top of the file define alias=expansion
/// pairs. These are applied to the remaining source with longest-first priority
/// and word-boundary matching, preserving string literal contents.
pub fn expand_dictionaries(source: &str) -> Result<String, String> {
    let lines: Vec<&str> = source.split('\n').collect();
    let mut aliases: Vec<(String, String)> = Vec::new();
    let mut first_non_d = 0;

    for (i, line) in lines.iter().enumerate() {
        let stripped = line.trim();
        if stripped.starts_with("#D ") {
            let rest = &stripped[3..];
            for pair in split_d_pairs(rest) {
                if let Some(eq_idx) = pair.find('=') {
                    let alias = &pair[..eq_idx];
                    let expansion = &pair[eq_idx + 1..];
                    // Validate: 1-2 chars, first uppercase, optional second alpha
                    if !is_valid_alias(alias) {
                        return Err(format!("Invalid alias '{}': must be 1-2 characters, first uppercase", alias));
                    }
                    if is_reserved(alias) {
                        return Err(format!("Alias '{}' is a reserved Axion keyword", alias));
                    }
                    aliases.push((alias.to_string(), expansion.to_string()));
                }
            }
            first_non_d = i + 1;
        } else if stripped.is_empty() || (stripped.starts_with('#') && !aliases.is_empty()) {
            first_non_d = i + 1;
        } else {
            break;
        }
    }

    if aliases.is_empty() {
        return Ok(source.to_string());
    }

    let remaining = lines[first_non_d..].join("\n");

    // Sort longest-first for correct replacement ordering
    aliases.sort_by(|a, b| b.0.len().cmp(&a.0.len()));

    let mut result = remaining;
    for (alias, expansion) in &aliases {
        result = replace_outside_strings(&result, alias, expansion);
    }

    Ok(result)
}

/// Check if an alias name is valid (1-2 chars, first uppercase).
fn is_valid_alias(s: &str) -> bool {
    let chars: Vec<char> = s.chars().collect();
    match chars.len() {
        1 => chars[0].is_ascii_uppercase(),
        2 => chars[0].is_ascii_uppercase() && chars[1].is_ascii_alphabetic(),
        _ => false,
    }
}

/// Reserved single-character keywords that cannot be used as aliases.
fn is_reserved(s: &str) -> bool {
    const RESERVED: &str = "FISLWCMERNOJB";
    s.len() == 1 && RESERVED.contains(s)
}

/// Replace an alias with its expansion only outside string literals,
/// using word-boundary awareness.
fn replace_outside_strings(source: &str, alias: &str, expansion: &str) -> String {
    let bytes = source.as_bytes();
    let n = bytes.len();
    let mut segments = Vec::new();
    let mut i = 0;

    while i < n {
        if bytes[i] == b'"' {
            // Consume string literal unchanged
            let start = i;
            i += 1;
            while i < n && bytes[i] != b'"' {
                if bytes[i] == b'\\' { i += 1; }
                i += 1;
            }
            if i < n { i += 1; } // closing quote
            segments.push(&source[start..i]);
        } else {
            // Collect non-string content and do replacement
            let start = i;
            while i < n && bytes[i] != b'"' {
                i += 1;
            }
            let chunk = &source[start..i];
            segments.push(""); // placeholder
            let replaced = replace_word_boundary(chunk, alias, expansion);
            // We need to own this, so use a different approach
            segments.pop();
            // Accumulate into final string directly
            let prev: String = segments.drain(..).collect();
            let mut combined = prev;
            combined.push_str(&replaced);
            segments.push(""); // dummy
            // This approach is inefficient; let's rebuild
            segments.clear();
            segments.push(""); // force owned approach below
            segments.clear();
            // Simpler: just build the whole result
            return replace_outside_strings_owned(source, alias, expansion);
        }
    }
    segments.concat()
}

/// Owned version of replace_outside_strings for correct lifetime handling.
fn replace_outside_strings_owned(source: &str, alias: &str, expansion: &str) -> String {
    let bytes = source.as_bytes();
    let n = bytes.len();
    let mut result = String::with_capacity(n);
    let mut i = 0;

    while i < n {
        if bytes[i] == b'"' {
            // Copy string literal unchanged
            result.push('"');
            i += 1;
            while i < n && bytes[i] != b'"' {
                if bytes[i] == b'\\' {
                    result.push(bytes[i] as char);
                    i += 1;
                    if i < n {
                        result.push(bytes[i] as char);
                        i += 1;
                    }
                } else {
                    result.push(bytes[i] as char);
                    i += 1;
                }
            }
            if i < n {
                result.push('"');
                i += 1;
            }
        } else {
            // Collect non-string content
            let start = i;
            while i < n && bytes[i] != b'"' {
                i += 1;
            }
            let chunk = &source[start..i];
            result.push_str(&replace_word_boundary(chunk, alias, expansion));
        }
    }
    result
}

/// Replace alias with expansion using word-boundary matching.
fn replace_word_boundary(text: &str, alias: &str, expansion: &str) -> String {
    let alias_bytes = alias.as_bytes();
    let alias_len = alias_bytes.len();
    let text_bytes = text.as_bytes();
    let n = text_bytes.len();
    let mut result = String::with_capacity(n);
    let mut i = 0;

    while i < n {
        if i + alias_len <= n && &text[i..i + alias_len] == alias {
            // Check word boundaries
            let before_ok = i == 0 || !is_word_char(text_bytes[i - 1]);
            let after_ok = i + alias_len >= n || !is_word_char(text_bytes[i + alias_len]);
            if before_ok && after_ok {
                result.push_str(expansion);
                i += alias_len;
                continue;
            }
        }
        result.push(text_bytes[i] as char);
        i += 1;
    }
    result
}

fn is_word_char(b: u8) -> bool {
    b.is_ascii_alphanumeric() || b == b'_' || b == b'.'
}

/// Split a `#D` line into alias=expansion pairs, respecting balanced brackets.
fn split_d_pairs(rest: &str) -> Vec<String> {
    let mut pairs = Vec::new();
    let mut current = String::new();
    let mut depth = 0;

    for ch in rest.chars() {
        match ch {
            '(' | '{' | '[' => { depth += 1; current.push(ch); }
            ')' | '}' | ']' => { depth = depth.max(1) - 1; current.push(ch); }
            ' ' if depth == 0 => {
                if !current.is_empty() {
                    pairs.push(std::mem::take(&mut current));
                }
            }
            _ => current.push(ch),
        }
    }
    if !current.is_empty() {
        pairs.push(current);
    }
    pairs
}
