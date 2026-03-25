//! Parser for Axion `.ont` ontology files.
//!
//! Ontology files define the standard library of operations available through
//! `O.category.entry(args)` syntax. This parser reads `.ont` files into a
//! lookup table used during code generation.

use std::collections::HashMap;

/// An entry in the ontology (one callable operation).
#[derive(Debug, Clone)]
pub struct OntEntry {
    pub short: String,
    pub expansion: String,
    pub signature: String,
}

/// A category of ontology entries (e.g., "io", "str", "math").
#[derive(Debug, Clone)]
pub struct OntCategory {
    pub name: String,
    pub entries: HashMap<String, OntEntry>,
}

/// The complete ontology — a map of category names to their entries.
#[derive(Debug, Clone)]
pub struct Ontology {
    pub categories: HashMap<String, OntCategory>,
}

impl Ontology {
    /// Resolve an `O.category.entry` path to its entry.
    pub fn resolve(&self, path: &str) -> Option<&OntEntry> {
        let parts: Vec<&str> = path.split('.').collect();
        if parts.len() == 2 {
            self.categories.get(parts[0])
                .and_then(|cat| cat.entries.get(parts[1]))
        } else {
            None
        }
    }
}

/// Parse a `.ont` file into an `Ontology`.
///
/// Format:
/// ```text
/// [category]
/// short = expansion | signature
/// ```
pub fn parse_ont(source: &str) -> Result<Ontology, String> {
    let mut categories = HashMap::new();
    let mut current_cat: Option<String> = None;

    for line in source.lines() {
        let line = line.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }

        if line.starts_with('[') && line.ends_with(']') {
            let name = line[1..line.len() - 1].to_string();
            categories.insert(name.clone(), OntCategory {
                name: name.clone(),
                entries: HashMap::new(),
            });
            current_cat = Some(name);
            continue;
        }

        if let Some(ref cat_name) = current_cat {
            if let Some(eq_idx) = line.find('=') {
                let short = line[..eq_idx].trim().to_string();
                let rest = line[eq_idx + 1..].trim();
                let (expansion, signature) = if let Some(pipe_idx) = rest.find('|') {
                    (rest[..pipe_idx].trim().to_string(), rest[pipe_idx + 1..].trim().to_string())
                } else {
                    (rest.to_string(), String::new())
                };
                if let Some(cat) = categories.get_mut(cat_name) {
                    cat.entries.insert(short.clone(), OntEntry { short, expansion, signature });
                }
            }
        }
    }

    Ok(Ontology { categories })
}
