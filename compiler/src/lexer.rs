//! Tokenizer for Axion source files.
//!
//! Converts raw source text into a stream of tokens. Handles strings, numbers,
//! identifiers (including `O.x.y` ontology paths and `N.x` struct constructors),
//! `@ref` references, and all operators including `|>` and `->`.

/// The kind of a token, carrying its associated data.
#[derive(Debug, Clone, PartialEq)]
pub enum TokenKind {
    /// String literal (without quotes).
    Str(String),
    /// Numeric literal (as raw text, parsed later).
    Num(String),
    /// Identifier, including `O.io.print` style ontology paths.
    Id(String),
    /// `@ref` reference (without the `@` prefix).
    Ref(String),
    /// Operator or punctuation.
    Op(String),
    /// `N.ref` struct constructor (without the `N.` prefix).
    StructNew(String),
    /// End of file.
    Eof,
}

/// A token with its kind and source position.
#[derive(Debug, Clone)]
pub struct Token {
    pub kind: TokenKind,
    pub pos: usize,
}

/// Two-character operators recognized by the lexer.
const TWO_CHAR_OPS: &[&str] = &["==", "!=", "<=", ">=", "->", "|>"];

/// Single-character operators and punctuation.
const ONE_CHAR_OPS: &str = "+-*/%=<>(){},.;?:[]";

/// Tokenize an Axion source string into a vector of tokens.
///
/// Returns an error on unterminated strings or unexpected characters.
pub fn tokenize(source: &str) -> Result<Vec<Token>, String> {
    let bytes = source.as_bytes();
    let n = bytes.len();
    let mut tokens = Vec::new();
    let mut i = 0;

    while i < n {
        let c = bytes[i] as char;

        // Whitespace
        if c == ' ' || c == '\t' || c == '\r' || c == '\n' {
            i += 1;
            continue;
        }

        // Comment
        if c == '#' {
            while i < n && bytes[i] != b'\n' {
                i += 1;
            }
            continue;
        }

        // String literal
        if c == '"' {
            let start = i;
            i += 1;
            let mut s = String::new();
            while i < n && bytes[i] != b'"' {
                if bytes[i] == b'\\' && i + 1 < n {
                    i += 1;
                    match bytes[i] as char {
                        'n' => s.push('\n'),
                        't' => s.push('\t'),
                        '\\' => s.push('\\'),
                        '"' => s.push('"'),
                        other => { s.push('\\'); s.push(other); }
                    }
                } else {
                    s.push(bytes[i] as char);
                }
                i += 1;
            }
            if i >= n {
                return Err(format!("Unterminated string literal at position {}", start));
            }
            tokens.push(Token { kind: TokenKind::Str(s), pos: start });
            i += 1; // skip closing quote
            continue;
        }

        // Number (digits, or negative number after an operator)
        if c.is_ascii_digit()
            || (c == '-' && i + 1 < n && (bytes[i + 1] as char).is_ascii_digit()
                && (tokens.is_empty() || matches!(&tokens.last().unwrap().kind, TokenKind::Op(_))))
        {
            let start = i;
            if c == '-' { i += 1; }
            while i < n && (bytes[i].is_ascii_digit() || bytes[i] == b'.') {
                i += 1;
            }
            let num_str: String = source[start..i].to_string();
            tokens.push(Token { kind: TokenKind::Num(num_str), pos: start });
            continue;
        }

        // Backslash (lambda)
        if c == '\\' {
            tokens.push(Token { kind: TokenKind::Op("\\".to_string()), pos: i });
            i += 1;
            continue;
        }

        // Two-character operators
        if i + 1 < n {
            let two = &source[i..i + 2];
            if TWO_CHAR_OPS.contains(&two) {
                tokens.push(Token { kind: TokenKind::Op(two.to_string()), pos: i });
                i += 2;
                continue;
            }
        }

        // Single-character operators
        if ONE_CHAR_OPS.contains(c) {
            tokens.push(Token { kind: TokenKind::Op(c.to_string()), pos: i });
            i += 1;
            continue;
        }

        // @ref
        if c == '@' {
            let start = i;
            i += 1;
            while i < n && (bytes[i].is_ascii_alphanumeric() || bytes[i] == b'_') {
                i += 1;
            }
            tokens.push(Token { kind: TokenKind::Ref(source[start + 1..i].to_string()), pos: start });
            continue;
        }

        // Identifier (includes O.cat.entry, N.ref)
        if c.is_ascii_alphabetic() || c == '_' {
            let start = i;

            // N.ref (struct new)
            if c == 'N' && i + 1 < n && bytes[i + 1] == b'.' {
                i += 2;
                while i < n && (bytes[i].is_ascii_alphanumeric() || bytes[i] == b'_') {
                    i += 1;
                }
                tokens.push(Token {
                    kind: TokenKind::StructNew(source[start + 2..i].to_string()),
                    pos: start,
                });
                continue;
            }

            // O.category.entry (ontology path — consume dots)
            if c == 'O' && i + 1 < n && bytes[i + 1] == b'.' {
                while i < n && (bytes[i].is_ascii_alphanumeric() || bytes[i] == b'_' || bytes[i] == b'.') {
                    i += 1;
                }
                tokens.push(Token { kind: TokenKind::Id(source[start..i].to_string()), pos: start });
                continue;
            }

            // Regular identifier
            while i < n && (bytes[i].is_ascii_alphanumeric() || bytes[i] == b'_') {
                i += 1;
            }
            tokens.push(Token { kind: TokenKind::Id(source[start..i].to_string()), pos: start });
            continue;
        }

        return Err(format!("Unexpected character '{}' at position {}", c, i));
    }

    Ok(tokens)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_basic_tokenize() {
        let tokens = tokenize("a0+a1").unwrap();
        assert_eq!(tokens.len(), 3);
        assert!(matches!(&tokens[0].kind, TokenKind::Id(s) if s == "a0"));
        assert!(matches!(&tokens[1].kind, TokenKind::Op(s) if s == "+"));
        assert!(matches!(&tokens[2].kind, TokenKind::Id(s) if s == "a1"));
    }

    #[test]
    fn test_ontology_path() {
        let tokens = tokenize("O.io.print(a0)").unwrap();
        assert!(matches!(&tokens[0].kind, TokenKind::Id(s) if s == "O.io.print"));
    }
}
