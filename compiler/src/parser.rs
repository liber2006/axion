//! Recursive descent parser for Axion source files.
//!
//! Parses tokenized input into AST nodes. Handles the complete Axion grammar
//! including top-level declarations (`@ref`, `F(...)`, `S{...}`, `I`),
//! expression precedence (pipe > ternary > comparison > additive > multiplicative
//! > unary > postfix), and block-level assignment detection.

use crate::ast::*;
use crate::lexer::{Token, TokenKind, tokenize};

/// Parser state holding the token stream and current position.
struct Parser {
    tokens: Vec<Token>,
    pos: usize,
}

impl Parser {
    fn new(tokens: Vec<Token>) -> Self {
        Parser { tokens, pos: 0 }
    }

    fn peek(&self) -> Option<&Token> {
        self.tokens.get(self.pos)
    }

    fn advance(&mut self) -> &Token {
        let t = &self.tokens[self.pos];
        self.pos += 1;
        t
    }

    fn expect_op(&mut self, value: &str) -> Result<(), String> {
        match self.peek() {
            Some(t) if matches!(&t.kind, TokenKind::Op(s) if s == value) => {
                self.pos += 1;
                Ok(())
            }
            Some(t) => Err(format!("Expected '{}', got {:?} at pos {}", value, t.kind, t.pos)),
            None => Err(format!("Expected '{}', got EOF", value)),
        }
    }

    fn match_op(&mut self, value: &str) -> bool {
        if let Some(t) = self.peek() {
            if matches!(&t.kind, TokenKind::Op(s) if s == value) {
                self.pos += 1;
                return true;
            }
        }
        false
    }

    fn peek_is_op(&self, value: &str) -> bool {
        matches!(self.peek(), Some(t) if matches!(&t.kind, TokenKind::Op(s) if s == value))
    }

    // ── Expression parsing with precedence climbing ─────────

    fn parse_expr(&mut self) -> Result<Expr, String> {
        self.parse_ternary()
    }

    fn parse_ternary(&mut self) -> Result<Expr, String> {
        let expr = self.parse_pipe()?;
        if self.match_op("?") {
            let then_expr = self.parse_expr()?;
            self.expect_op(":")?;
            let else_expr = self.parse_expr()?;
            Ok(Expr::Ternary(Box::new(expr), Box::new(then_expr), Box::new(else_expr)))
        } else {
            Ok(expr)
        }
    }

    fn parse_pipe(&mut self) -> Result<Expr, String> {
        let mut expr = self.parse_comparison()?;
        while self.match_op("|>") {
            let rhs = self.parse_comparison()?;
            expr = Expr::Pipe(Box::new(expr), Box::new(rhs));
        }
        Ok(expr)
    }

    fn parse_comparison(&mut self) -> Result<Expr, String> {
        let mut left = self.parse_additive()?;
        loop {
            let op_str = match self.peek() {
                Some(t) => match &t.kind {
                    TokenKind::Op(s) if matches!(s.as_str(), "==" | "!=" | "<" | ">" | "<=" | ">=") => {
                        s.clone()
                    }
                    _ => break,
                },
                None => break,
            };
            self.pos += 1;
            let right = self.parse_additive()?;
            left = Expr::BinOp(Box::new(left), BinOp::from_str(&op_str)?, Box::new(right));
        }
        Ok(left)
    }

    fn parse_additive(&mut self) -> Result<Expr, String> {
        let mut left = self.parse_multiplicative()?;
        loop {
            let op_str = match self.peek() {
                Some(t) => match &t.kind {
                    TokenKind::Op(s) if s == "+" || s == "-" => s.clone(),
                    _ => break,
                },
                None => break,
            };
            self.pos += 1;
            let right = self.parse_multiplicative()?;
            left = Expr::BinOp(Box::new(left), BinOp::from_str(&op_str)?, Box::new(right));
        }
        Ok(left)
    }

    fn parse_multiplicative(&mut self) -> Result<Expr, String> {
        let mut left = self.parse_postfix()?;
        loop {
            let op_str = match self.peek() {
                Some(t) => match &t.kind {
                    TokenKind::Op(s) if s == "*" || s == "/" || s == "%" => s.clone(),
                    _ => break,
                },
                None => break,
            };
            self.pos += 1;
            let right = self.parse_postfix()?;
            left = Expr::BinOp(Box::new(left), BinOp::from_str(&op_str)?, Box::new(right));
        }
        Ok(left)
    }

    fn parse_postfix(&mut self) -> Result<Expr, String> {
        let mut expr = self.parse_call()?;
        loop {
            if self.match_op(".") {
                let field = match self.peek() {
                    Some(t) => match &t.kind {
                        TokenKind::Id(s) => { let s = s.clone(); self.pos += 1; s }
                        _ => return Err("Expected field name after '.'".to_string()),
                    },
                    None => return Err("Expected field name after '.'".to_string()),
                };
                expr = Expr::FieldAccess(Box::new(expr), field);
            } else if self.match_op("[") {
                let index = self.parse_expr()?;
                self.expect_op("]")?;
                expr = Expr::Index(Box::new(expr), Box::new(index));
            } else {
                break;
            }
        }
        Ok(expr)
    }

    fn parse_call(&mut self) -> Result<Expr, String> {
        let t = match self.peek() {
            Some(t) => t,
            None => return Err("Unexpected end of expression".to_string()),
        };

        // Struct new: N.ref(args)
        if let TokenKind::StructNew(ref_name) = &t.kind {
            let ref_name = ref_name.clone();
            self.pos += 1;
            let args = self.parse_args()?;
            return Ok(Expr::StructNew(ref_name, args));
        }

        // Ontology call: O.category.entry(args)
        if let TokenKind::Id(name) = &t.kind {
            if name.starts_with("O.") {
                let name = name.clone();
                let parts: Vec<&str> = name.split('.').collect();
                if parts.len() != 3 {
                    return Err(format!("Invalid ontology path: {}", name));
                }
                let path = format!("{}.{}", parts[1], parts[2]);
                self.pos += 1;
                let args = self.parse_args()?;
                return Ok(Expr::OntCall(path, args));
            }
        }

        // @ref call
        if let TokenKind::Ref(ref_name) = &t.kind {
            let ref_name = ref_name.clone();
            self.pos += 1;
            let args = self.parse_args()?;
            return Ok(Expr::FnCall(ref_name, args));
        }

        // Lambda: \n{expr}
        if matches!(&t.kind, TokenKind::Op(s) if s == "\\") {
            self.pos += 1;
            let count = match self.peek() {
                Some(t) => match &t.kind {
                    TokenKind::Num(s) => { let n = s.parse::<usize>().map_err(|e| e.to_string())?; self.pos += 1; n }
                    _ => return Err("Expected parameter count after '\\'".to_string()),
                },
                None => return Err("Expected parameter count after '\\'".to_string()),
            };
            self.expect_op("{")?;
            let body = self.parse_expr()?;
            self.expect_op("}")?;
            return Ok(Expr::Lambda(count, Box::new(body)));
        }

        // Inline C: __C("code")
        if let TokenKind::Id(name) = &t.kind {
            if name == "__C" {
                self.pos += 1;
                self.expect_op("(")?;
                if let Some(tok) = self.peek() {
                    if let TokenKind::Str(code) = &tok.kind {
                        let code = code.clone();
                        self.pos += 1;
                        self.expect_op(")")?;
                        return Ok(Expr::InlineC(code));
                    }
                }
                return Err("__C() requires a string argument".to_string());
            }
        }

        // Special keyword-like constructs: L, W, C, M, E, R
        if let TokenKind::Id(name) = &t.kind {
            let name_clone = name.clone();

            // For loop: L(var,iter){body}
            if name_clone == "L" && self.lookahead_is_op(1, "(") {
                self.pos += 1;
                self.expect_op("(")?;
                let var = match self.peek() {
                    Some(t) => match &t.kind {
                        TokenKind::Id(s) => { let s = s.clone(); self.pos += 1; s }
                        _ => return Err("Expected variable name in for loop".to_string()),
                    },
                    None => return Err("Expected variable name in for loop".to_string()),
                };
                self.expect_op(",")?;
                let iter_expr = self.parse_expr()?;
                self.expect_op(")")?;
                self.expect_op("{")?;
                let body = self.parse_block_with_assignments()?;
                self.expect_op("}")?;
                return Ok(Expr::ForLoop(var, Box::new(iter_expr), Box::new(body)));
            }

            // While loop: W(cond){body}
            if name_clone == "W" && self.lookahead_is_op(1, "(") {
                self.pos += 1;
                self.expect_op("(")?;
                let cond = self.parse_expr()?;
                self.expect_op(")")?;
                self.expect_op("{")?;
                let body = self.parse_block_with_assignments()?;
                self.expect_op("}")?;
                return Ok(Expr::WhileLoop(Box::new(cond), Box::new(body)));
            }

            // If block: C(cond){then}:{else}
            if name_clone == "C" && self.lookahead_is_op(1, "(") {
                self.pos += 1;
                self.expect_op("(")?;
                let cond = self.parse_expr()?;
                self.expect_op(")")?;
                self.expect_op("{")?;
                let then_body = self.parse_block_with_assignments()?;
                self.expect_op("}")?;
                let else_body = if self.match_op(":") {
                    self.expect_op("{")?;
                    let eb = self.parse_block_with_assignments()?;
                    self.expect_op("}")?;
                    Some(Box::new(eb))
                } else {
                    None
                };
                return Ok(Expr::IfElse(Box::new(cond), Box::new(then_body), else_body));
            }

            // Match: M(expr){pat:body,...}
            if name_clone == "M" && self.lookahead_is_op(1, "(") {
                self.pos += 1;
                self.expect_op("(")?;
                let match_expr = self.parse_expr()?;
                self.expect_op(")")?;
                self.expect_op("{")?;
                let mut arms = Vec::new();
                while !self.peek_is_op("}") {
                    if !arms.is_empty() {
                        self.expect_op(",")?;
                    }
                    let pat = self.parse_expr()?;
                    self.expect_op(":")?;
                    let body = self.parse_expr()?;
                    arms.push((pat, body));
                }
                self.expect_op("}")?;
                return Ok(Expr::Match(Box::new(match_expr), arms));
            }

            // Error handling: E(try,catch)
            if name_clone == "E" && self.lookahead_is_op(1, "(") {
                self.pos += 1;
                self.expect_op("(")?;
                let try_expr = self.parse_expr()?;
                self.expect_op(",")?;
                let catch_expr = self.parse_expr()?;
                self.expect_op(")")?;
                return Ok(Expr::TryExpr(Box::new(try_expr), Box::new(catch_expr)));
            }

            // Return: R expr
            if name_clone == "R" && self.pos + 1 < self.tokens.len() {
                if let Some(next) = self.tokens.get(self.pos + 1) {
                    if !matches!(&next.kind, TokenKind::Op(_)) {
                        self.pos += 1;
                        let value = self.parse_expr()?;
                        return Ok(Expr::Return(Box::new(value)));
                    }
                }
            }
        }

        self.parse_atom()
    }

    fn parse_atom(&mut self) -> Result<Expr, String> {
        let kind = match self.peek() {
            Some(t) => t.kind.clone(),
            None => return Err("Unexpected end of expression".to_string()),
        };

        // String literal
        if let TokenKind::Str(s) = &kind {
            self.pos += 1;
            return Ok(Expr::Literal(Literal::Str(s.clone())));
        }

        // Number literal
        if let TokenKind::Num(s) = &kind {
            let s = s.clone();
            self.pos += 1;
            if s.contains('.') {
                let f: f64 = s.parse().map_err(|e: std::num::ParseFloatError| e.to_string())?;
                return Ok(Expr::Literal(Literal::Float(f)));
            } else {
                let i: i64 = s.parse().map_err(|e: std::num::ParseIntError| e.to_string())?;
                return Ok(Expr::Literal(Literal::Int(i)));
            }
        }

        // List literal: [a, b, c]
        if matches!(&kind, TokenKind::Op(s) if s == "[") {
            self.pos += 1;
            let mut elements = Vec::new();
            if !self.peek_is_op("]") {
                elements.push(self.parse_expr()?);
                while self.match_op(",") {
                    elements.push(self.parse_expr()?);
                }
            }
            self.expect_op("]")?;
            return Ok(Expr::ListLit(elements));
        }

        // Dict literal: {k:v, ...}
        if matches!(&kind, TokenKind::Op(s) if s == "{") {
            let saved = self.pos;
            self.pos += 1;
            // Empty dict
            if self.peek_is_op("}") {
                self.pos += 1;
                return Ok(Expr::DictLit(Vec::new()));
            }
            // Try parsing as dict
            match self.try_parse_dict() {
                Ok(pairs) => return Ok(Expr::DictLit(pairs)),
                Err(_) => { self.pos = saved; }
            }
        }

        // Parenthesized expression
        if matches!(&kind, TokenKind::Op(s) if s == "(") {
            self.pos += 1;
            let expr = self.parse_expr()?;
            self.expect_op(")")?;
            return Ok(expr);
        }

        // Identifier: param ref (a0, a1), bool literal, or variable
        if let TokenKind::Id(name) = &kind {
            let name = name.clone();
            self.pos += 1;
            if name.len() >= 2 && name.starts_with('a') && name[1..].chars().all(|c| c.is_ascii_digit()) {
                let idx: usize = name[1..].parse().map_err(|e: std::num::ParseIntError| e.to_string())?;
                return Ok(Expr::ParamRef(idx));
            }
            if name == "true" {
                return Ok(Expr::Literal(Literal::Bool(true)));
            }
            if name == "false" {
                return Ok(Expr::Literal(Literal::Bool(false)));
            }
            return Ok(Expr::Var(name));
        }

        Err(format!("Unexpected token: {:?}", kind))
    }

    fn try_parse_dict(&mut self) -> Result<Vec<(Expr, Expr)>, String> {
        let key = self.parse_expr()?;
        self.expect_op(":")?;
        let val = self.parse_expr()?;
        let mut pairs = vec![(key, val)];
        while self.match_op(",") {
            let k = self.parse_expr()?;
            self.expect_op(":")?;
            let v = self.parse_expr()?;
            pairs.push((k, v));
        }
        self.expect_op("}")?;
        Ok(pairs)
    }

    fn parse_args(&mut self) -> Result<Vec<Expr>, String> {
        self.expect_op("(")?;
        let mut args = Vec::new();
        if !self.peek_is_op(")") {
            args.push(self.parse_expr()?);
            while self.match_op(",") {
                args.push(self.parse_expr()?);
            }
        }
        self.expect_op(")")?;
        Ok(args)
    }

    fn parse_block(&mut self) -> Result<Block, String> {
        let mut stmts = Vec::new();
        loop {
            let expr = self.parse_expr()?;
            if self.match_op(";") {
                if self.pos >= self.tokens.len() || self.peek_is_op("}") {
                    return Ok(Block { stmts, ret: Some(Box::new(expr)) });
                }
                stmts.push(expr);
            } else {
                return Ok(Block { stmts, ret: Some(Box::new(expr)) });
            }
        }
    }

    fn parse_block_with_assignments(&mut self) -> Result<Block, String> {
        let mut stmts = Vec::new();
        loop {
            // Check for assignment: ID = expr
            if self.pos + 1 < self.tokens.len() {
                if let TokenKind::Id(name) = &self.tokens[self.pos].kind {
                    if let TokenKind::Op(op) = &self.tokens[self.pos + 1].kind {
                        if op == "=" {
                            let name = name.clone();
                            self.pos += 2; // skip name and =
                            let value = self.parse_expr()?;
                            let assign = Expr::Assign(name.clone(), Box::new(value));
                            if self.match_op(";") {
                                stmts.push(assign);
                                if self.pos >= self.tokens.len() || self.peek_is_op("}") {
                                    return Ok(Block { stmts, ret: Some(Box::new(Expr::Var(name))) });
                                }
                                continue;
                            } else {
                                return Ok(Block { stmts, ret: Some(Box::new(assign)) });
                            }
                        }
                    }
                }
            }

            let expr = self.parse_expr()?;
            if self.match_op(";") {
                if self.pos >= self.tokens.len() || self.peek_is_op("}") {
                    return Ok(Block { stmts, ret: Some(Box::new(expr)) });
                }
                stmts.push(expr);
            } else {
                return Ok(Block { stmts, ret: Some(Box::new(expr)) });
            }
        }
    }

    fn lookahead_is_op(&self, offset: usize, value: &str) -> bool {
        self.tokens.get(self.pos + offset)
            .map(|t| matches!(&t.kind, TokenKind::Op(s) if s == value))
            .unwrap_or(false)
    }
}

// ── Top-level .ax file parser ───────────────────────────────

/// Parse a complete `.ax` source file into a `Module`.
///
/// Expects the source to have already been preprocessed (dictionary expansion).
pub fn parse_ax(source: &str) -> Result<Module, String> {
    let mut imports = Vec::new();
    let mut structs = Vec::new();
    let mut externs = Vec::new();
    let mut functions = Vec::new();
    let lines: Vec<&str> = source.lines().collect();

    let mut i = 0;
    while i < lines.len() {
        let line = lines[i].trim();

        if line.is_empty() || line.starts_with('#') {
            i += 1;
            continue;
        }

        // Import: I module_name or I module_name.ref1.ref2
        if line.starts_with("I ") {
            let parts: Vec<&str> = line[2..].trim().split('.').collect();
            let module = parts[0].to_string();
            let refs: Vec<String> = parts[1..].iter().map(|s| s.to_string()).collect();
            imports.push(Import { module, refs });
            i += 1;
            continue;
        }

        // @ref followed by definition
        if line.starts_with('@') {
            let ref_name = line[1..].trim().to_string();

            // Extern declaration: @extern <name>
            if ref_name.starts_with("extern ") {
                let extern_name = ref_name[7..].trim().to_string();
                i += 1;
                if i >= lines.len() {
                    return Err(format!("Expected X(...) after @extern {}", extern_name));
                }
                let x_line = lines[i].trim();
                if !x_line.starts_with("X(") {
                    return Err(format!("Expected X(...) for @extern {}, got: {:?}", extern_name, x_line));
                }
                let paren_close = x_line.find(')').ok_or_else(|| format!("Missing ')' in extern {}", extern_name))?;
                let param_str = &x_line[2..paren_close];
                let mut variadic = false;
                let clean_param_str = if param_str.trim().ends_with("...") {
                    variadic = true;
                    param_str.trim().trim_end_matches("...").trim_end_matches(',').trim()
                } else {
                    param_str.trim()
                };
                let param_types: Vec<Type> = if clean_param_str.is_empty() {
                    Vec::new()
                } else {
                    clean_param_str.split(',')
                        .map(|s| Type::from_compact(s.trim()))
                        .collect::<Result<Vec<_>, _>>()?
                };
                let arrow_idx = x_line[paren_close..].find("->")
                    .ok_or_else(|| format!("Missing '->' in extern {}", extern_name))?
                    + paren_close;
                let return_type = Type::from_compact(x_line[arrow_idx + 2..].trim())?;
                externs.push(ExternDecl {
                    name: extern_name.clone(),
                    param_types,
                    return_type,
                    c_name: extern_name,
                    variadic,
                });
                i += 1;
                continue;
            }

            // raw_c marker — skip
            if ref_name == "raw_c" {
                i += 1;
                continue;
            }

            i += 1;
            if i >= lines.len() {
                return Err(format!("Expected definition after @{}", ref_name));
            }
            let def_line = lines[i].trim();

            // Struct: S{fields}
            if def_line.starts_with("S{") {
                let brace_close = def_line.find('}')
                    .ok_or_else(|| format!("Missing '}}' in struct @{}", ref_name))?;
                let fields_str = &def_line[2..brace_close];
                let field_types: Vec<&str> = fields_str.split(',')
                    .map(|s| s.trim())
                    .filter(|s| !s.is_empty())
                    .collect();
                let mut fields = Vec::new();
                for (j, ft) in field_types.iter().enumerate() {
                    fields.push((format!("f{}", j), Type::from_compact(ft)?));
                }
                structs.push(StructDef { name: ref_name, fields });
                i += 1;
                continue;
            }

            // Function: F(types)->rtype{body}
            let fn_def = parse_fn_def(&ref_name, def_line)?;
            functions.push(fn_def);
            i += 1;
            continue;
        }

        return Err(format!("Unexpected line: {:?}", line));
    }

    Ok(Module { imports, structs, externs, functions })
}

/// Parse a single function definition line: `F(types)->rtype{body}`.
fn parse_fn_def(ref_name: &str, line: &str) -> Result<FnDef, String> {
    if !line.starts_with("F(") {
        return Err(format!("Expected F(...) for @{}, got: {:?}", ref_name, line));
    }

    let paren_close = line.find(')')
        .ok_or_else(|| format!("Missing ')' in @{}", ref_name))?;
    let param_str = &line[2..paren_close];
    let param_types: Vec<Type> = if param_str.trim().is_empty() {
        Vec::new()
    } else {
        param_str.split(',')
            .map(|s| Type::from_compact(s.trim()))
            .collect::<Result<Vec<_>, _>>()?
    };

    let arrow_idx = line[paren_close..].find("->")
        .ok_or_else(|| format!("Missing '->' in @{}", ref_name))?
        + paren_close;
    let brace_open = line[arrow_idx..].find('{')
        .ok_or_else(|| format!("Missing '{{' in @{}", ref_name))?
        + arrow_idx;
    let return_type = Type::from_compact(line[arrow_idx + 2..brace_open].trim())?;

    // Find matching closing brace (handle nesting)
    let brace_close = find_matching_brace(line, brace_open)?;
    let body_src = &line[brace_open + 1..brace_close];

    let tokens = tokenize(body_src)?;
    let mut parser = Parser::new(tokens);
    let body = parser.parse_block_with_assignments()?;

    Ok(FnDef {
        name: ref_name.to_string(),
        params: param_types,
        ret: return_type,
        body,
    })
}

/// Find the matching closing brace for an opening brace at the given position.
fn find_matching_brace(s: &str, open: usize) -> Result<usize, String> {
    let bytes = s.as_bytes();
    let mut depth = 0;
    let mut in_string = false;
    for i in open..bytes.len() {
        if bytes[i] == b'"' && (i == 0 || bytes[i - 1] != b'\\') {
            in_string = !in_string;
        }
        if !in_string {
            if bytes[i] == b'{' { depth += 1; }
            if bytes[i] == b'}' {
                depth -= 1;
                if depth == 0 { return Ok(i); }
            }
        }
    }
    Err("Unmatched '{'".to_string())
}
