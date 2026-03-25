//! Side-effect analysis and purity detection for Axion functions.
//!
//! Determines whether functions are const-evaluable, pure (no side effects),
//! or have side effects. This information drives code generation optimizations
//! such as `__attribute__((const))` and `__attribute__((pure))`.

use crate::ast::*;

/// Purity classification for a function.
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Purity {
    /// No side effects and result depends only on arguments.
    Const,
    /// No side effects but may read global state.
    Pure,
    /// May have side effects (I/O, mutation, etc.).
    Normal,
}

/// Analyze the purity of a function based on its body and callees.
///
/// Uses a visited set to prevent infinite recursion on recursive functions.
pub fn analyze_purity(func: &FnDef, all_fns: &[FnDef]) -> Purity {
    let mut visited = Vec::new();
    analyze_purity_inner(func, all_fns, &mut visited)
}

fn analyze_purity_inner(func: &FnDef, all_fns: &[FnDef], visited: &mut Vec<String>) -> Purity {
    if visited.contains(&func.name) {
        // Recursive call — assume const (the recursion itself doesn't add side effects)
        return Purity::Const;
    }
    visited.push(func.name.clone());

    let mut purity = Purity::Const;
    for stmt in &func.body.stmts {
        purity = merge_purity(purity, classify_expr(stmt, all_fns, visited));
    }
    if let Some(ret) = &func.body.ret {
        purity = merge_purity(purity, classify_expr(ret, all_fns, visited));
    }

    visited.pop();
    purity
}

/// Check if a function is recursive (calls itself directly).
pub fn is_recursive(func: &FnDef) -> bool {
    expr_calls_fn(func.body.ret.as_deref(), &func.name)
        || func.body.stmts.iter().any(|s| expr_calls_fn(Some(s), &func.name))
}

fn classify_expr(expr: &Expr, all_fns: &[FnDef], visited: &mut Vec<String>) -> Purity {
    match expr {
        Expr::Literal(_) | Expr::ParamRef(_) | Expr::Var(_) => Purity::Const,

        Expr::BinOp(l, _, r) => {
            merge_purity(classify_expr(l, all_fns, visited), classify_expr(r, all_fns, visited))
        }

        Expr::Ternary(c, t, e) => {
            merge_purity(
                classify_expr(c, all_fns, visited),
                merge_purity(classify_expr(t, all_fns, visited), classify_expr(e, all_fns, visited)),
            )
        }

        Expr::FnCall(name, args) => {
            let arg_purity = args.iter().fold(Purity::Const, |p, a| {
                merge_purity(p, classify_expr(a, all_fns, visited))
            });
            let callee_purity = all_fns.iter()
                .find(|f| f.name == *name)
                .map(|f| analyze_purity_inner(f, all_fns, visited))
                .unwrap_or(Purity::Normal);
            merge_purity(arg_purity, callee_purity)
        }

        Expr::OntCall(path, args) => {
            let arg_p = args.iter().fold(Purity::Const, |p, a| {
                merge_purity(p, classify_expr(a, all_fns, visited))
            });
            let ont_p = if path.starts_with("io.") {
                Purity::Normal
            } else if path.starts_with("str.") || path.starts_with("math.") || path.starts_with("conv.") {
                Purity::Const
            } else {
                Purity::Normal
            };
            merge_purity(arg_p, ont_p)
        }

        Expr::Assign(_, val) => merge_purity(Purity::Normal, classify_expr(val, all_fns, visited)),

        Expr::IfElse(c, then_b, else_b) => {
            let mut p = classify_expr(c, all_fns, visited);
            p = merge_purity(p, block_purity(then_b, all_fns, visited));
            if let Some(eb) = else_b {
                p = merge_purity(p, block_purity(eb, all_fns, visited));
            }
            p
        }

        Expr::ForLoop(_, iter, body) | Expr::WhileLoop(iter, body) => {
            merge_purity(classify_expr(iter, all_fns, visited), block_purity(body, all_fns, visited))
        }

        Expr::Return(e) | Expr::Pipe(e, _) | Expr::Lambda(_, e) => {
            classify_expr(e, all_fns, visited)
        }

        _ => Purity::Normal,
    }
}

fn block_purity(block: &Block, all_fns: &[FnDef], visited: &mut Vec<String>) -> Purity {
    let mut p = Purity::Const;
    for stmt in &block.stmts {
        p = merge_purity(p, classify_expr(stmt, all_fns, visited));
    }
    if let Some(ret) = &block.ret {
        p = merge_purity(p, classify_expr(ret, all_fns, visited));
    }
    p
}

fn merge_purity(a: Purity, b: Purity) -> Purity {
    match (a, b) {
        (Purity::Normal, _) | (_, Purity::Normal) => Purity::Normal,
        (Purity::Pure, _) | (_, Purity::Pure) => Purity::Pure,
        _ => Purity::Const,
    }
}

fn expr_calls_fn(expr: Option<&Expr>, name: &str) -> bool {
    let expr = match expr { Some(e) => e, None => return false };
    match expr {
        Expr::FnCall(n, args) => n == name || args.iter().any(|a| expr_calls_fn(Some(a), name)),
        Expr::BinOp(l, _, r) => expr_calls_fn(Some(l), name) || expr_calls_fn(Some(r), name),
        Expr::Ternary(c, t, e) => {
            expr_calls_fn(Some(c), name) || expr_calls_fn(Some(t), name) || expr_calls_fn(Some(e), name)
        }
        Expr::OntCall(_, args) => args.iter().any(|a| expr_calls_fn(Some(a), name)),
        Expr::Return(e) | Expr::Pipe(e, _) | Expr::Lambda(_, e) => expr_calls_fn(Some(e), name),
        Expr::IfElse(c, then_b, else_b) => {
            expr_calls_fn(Some(c), name)
                || block_calls_fn(then_b, name)
                || else_b.as_ref().map_or(false, |eb| block_calls_fn(eb, name))
        }
        _ => false,
    }
}

fn block_calls_fn(block: &Block, name: &str) -> bool {
    block.stmts.iter().any(|s| expr_calls_fn(Some(s), name))
        || expr_calls_fn(block.ret.as_deref(), name)
}
