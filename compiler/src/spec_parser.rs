//! Parser for Axion `.spec` specification files.
//!
//! Spec files define function contracts (preconditions, postconditions, and
//! human-readable descriptions) that guide both validation and optimization.
//! Format:
//! ```text
//! @module name
//! @ref
//! fn readable_name(param: type, ...) -> type
//!   pre: condition
//!   post: condition
//!   desc: "description"
//! ```

use crate::ast::{SpecFn, SpecModule, SpecParam};

/// Parse a `.spec` file into a `SpecModule`.
pub fn parse_spec(source: &str) -> Result<SpecModule, String> {
    let lines: Vec<&str> = source.lines().collect();
    let mut module_name = String::new();
    let mut functions = Vec::new();
    let mut i = 0;

    while i < lines.len() {
        let line = lines[i].trim();

        if line.is_empty() || line.starts_with('#') {
            i += 1;
            continue;
        }

        // Module declaration
        if line.starts_with("@module ") {
            module_name = line[8..].trim().to_string();
            i += 1;
            continue;
        }

        // Function reference
        if line.starts_with('@') && !line.starts_with("@module") {
            let ref_name = line[1..].trim().to_string();
            i += 1;

            // Expect fn line
            if i >= lines.len() {
                return Err(format!("Expected fn definition after @{}", ref_name));
            }
            let fn_line = lines[i].trim();
            if !fn_line.starts_with("fn ") {
                return Err(format!("Expected 'fn' after @{}, got: {}", ref_name, fn_line));
            }

            let (readable_name, params, ret_type) = parse_fn_sig(&fn_line[3..])?;
            i += 1;

            // Parse optional pre/post/desc lines
            let mut preconditions = Vec::new();
            let mut postconditions = Vec::new();
            let mut description = String::new();

            while i < lines.len() {
                let l = lines[i].trim();
                if l.starts_with("pre: ") {
                    preconditions.push(l[5..].to_string());
                    i += 1;
                } else if l.starts_with("post: ") {
                    postconditions.push(l[6..].to_string());
                    i += 1;
                } else if l.starts_with("desc: ") {
                    let d = l[6..].trim();
                    description = d.trim_matches('"').to_string();
                    i += 1;
                } else {
                    break;
                }
            }

            functions.push(SpecFn {
                name: ref_name,
                readable_name,
                params,
                ret_type,
                preconditions,
                postconditions,
                description,
            });
            continue;
        }

        i += 1;
    }

    Ok(SpecModule { name: module_name, functions })
}

/// Parse a function signature like `readable_name(param: type, ...) -> type`.
fn parse_fn_sig(sig: &str) -> Result<(String, Vec<SpecParam>, String), String> {
    let paren_open = sig.find('(')
        .ok_or_else(|| format!("Missing '(' in fn signature: {}", sig))?;
    let paren_close = sig.find(')')
        .ok_or_else(|| format!("Missing ')' in fn signature: {}", sig))?;
    let readable_name = sig[..paren_open].trim().to_string();
    let params_str = &sig[paren_open + 1..paren_close];

    let params = if params_str.trim().is_empty() {
        Vec::new()
    } else {
        params_str.split(',')
            .map(|p| {
                let parts: Vec<&str> = p.trim().splitn(2, ':').collect();
                if parts.len() == 2 {
                    Ok(SpecParam {
                        name: parts[0].trim().to_string(),
                        ty: parts[1].trim().to_string(),
                    })
                } else {
                    Err(format!("Invalid parameter: {}", p))
                }
            })
            .collect::<Result<Vec<_>, _>>()?
    };

    let ret_type = if let Some(arrow_idx) = sig[paren_close..].find("->") {
        sig[paren_close + arrow_idx + 2..].trim().to_string()
    } else {
        "void".to_string()
    };

    Ok((readable_name, params, ret_type))
}
