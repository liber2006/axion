//! AST node definitions for the Axion language.
//!
//! This module defines the complete abstract syntax tree used as the interface
//! between the parser, analyzer, and code generator. The design mirrors the
//! Python reference implementation while leveraging Rust's type system for
//! stronger guarantees.

/// Compact type representation matching Axion's single-character type codes.
#[derive(Debug, Clone, PartialEq)]
pub enum Type {
    Int,
    Float,
    Str,
    Bool,
    Void,
    Json,
    List,
    Enum(u32),
}

impl Type {
    /// Parse a compact type string (e.g., "i", "s", "e2") into a Type.
    pub fn from_compact(s: &str) -> Result<Type, String> {
        match s {
            "i" => Ok(Type::Int),
            "f" => Ok(Type::Float),
            "s" => Ok(Type::Str),
            "b" => Ok(Type::Bool),
            "v" => Ok(Type::Void),
            "J" => Ok(Type::Json),
            "L" => Ok(Type::List),
            _ if s.starts_with('e') && s.len() > 1 => {
                s[1..].parse::<u32>()
                    .map(Type::Enum)
                    .map_err(|_| format!("Invalid enum type: {}", s))
            }
            _ => Err(format!("Unknown type: {}", s)),
        }
    }

    /// Return the C type string for code generation.
    pub fn to_c_type(&self) -> &'static str {
        match self {
            Type::Int => "int64_t",
            Type::Float => "double",
            Type::Str => "const char*",
            Type::Bool => "int",
            Type::Void => "void",
            Type::Json => "const char*",
            Type::List => "void*",
            Type::Enum(_) => "int",
        }
    }

    /// Return the printf format specifier for this type.
    pub fn fmt_specifier(&self) -> &'static str {
        match self {
            Type::Int => "%lld",
            Type::Float => "%f",
            Type::Str | Type::Json => "%s",
            Type::Bool => "%d",
            _ => "%s",
        }
    }
}

/// Binary operators.
#[derive(Debug, Clone, PartialEq)]
pub enum BinOp {
    Add, Sub, Mul, Div, Mod,
    Eq, Ne, Lt, Gt, Le, Ge,
}

impl BinOp {
    pub fn from_str(s: &str) -> Result<BinOp, String> {
        match s {
            "+" => Ok(BinOp::Add),
            "-" => Ok(BinOp::Sub),
            "*" => Ok(BinOp::Mul),
            "/" => Ok(BinOp::Div),
            "%" => Ok(BinOp::Mod),
            "==" => Ok(BinOp::Eq),
            "!=" => Ok(BinOp::Ne),
            "<" => Ok(BinOp::Lt),
            ">" => Ok(BinOp::Gt),
            "<=" => Ok(BinOp::Le),
            ">=" => Ok(BinOp::Ge),
            _ => Err(format!("Unknown operator: {}", s)),
        }
    }

    pub fn to_c(&self) -> &'static str {
        match self {
            BinOp::Add => "+",
            BinOp::Sub => "-",
            BinOp::Mul => "*",
            BinOp::Div => "/",
            BinOp::Mod => "%",
            BinOp::Eq => "==",
            BinOp::Ne => "!=",
            BinOp::Lt => "<",
            BinOp::Gt => ">",
            BinOp::Le => "<=",
            BinOp::Ge => ">=",
        }
    }
}

/// Literal values.
#[derive(Debug, Clone, PartialEq)]
pub enum Literal {
    Int(i64),
    Float(f64),
    Str(String),
    Bool(bool),
}

/// Expression nodes — the core of the Axion AST.
#[derive(Debug, Clone, PartialEq)]
pub enum Expr {
    Literal(Literal),
    ParamRef(usize),
    Var(String),
    BinOp(Box<Expr>, BinOp, Box<Expr>),
    Ternary(Box<Expr>, Box<Expr>, Box<Expr>),
    FnCall(String, Vec<Expr>),
    OntCall(String, Vec<Expr>),
    Assign(String, Box<Expr>),
    StructNew(String, Vec<Expr>),
    FieldAccess(Box<Expr>, String),
    Index(Box<Expr>, Box<Expr>),
    ListLit(Vec<Expr>),
    DictLit(Vec<(Expr, Expr)>),
    ForLoop(String, Box<Expr>, Box<Block>),
    WhileLoop(Box<Expr>, Box<Block>),
    IfElse(Box<Expr>, Box<Block>, Option<Box<Block>>),
    Match(Box<Expr>, Vec<(Expr, Expr)>),
    TryExpr(Box<Expr>, Box<Expr>),
    Pipe(Box<Expr>, Box<Expr>),
    Return(Box<Expr>),
    Lambda(usize, Box<Expr>),
    ExternCall(String, Vec<Expr>),  // direct C function call
    InlineC(String),                // raw C code
}

/// A block of statements with an optional trailing return expression.
#[derive(Debug, Clone, PartialEq)]
pub struct Block {
    pub stmts: Vec<Expr>,
    pub ret: Option<Box<Expr>>,
}

/// A function definition.
#[derive(Debug, Clone)]
pub struct FnDef {
    pub name: String,
    pub params: Vec<Type>,
    pub ret: Type,
    pub body: Block,
}

/// A struct definition.
#[derive(Debug, Clone)]
pub struct StructDef {
    pub name: String,
    pub fields: Vec<(String, Type)>,
}

/// An import declaration.
#[derive(Debug, Clone)]
pub struct Import {
    pub module: String,
    pub refs: Vec<String>,
}

/// An extern (FFI) function declaration.
#[derive(Debug, Clone)]
pub struct ExternDecl {
    pub name: String,
    pub param_types: Vec<Type>,
    pub return_type: Type,
    pub c_name: String,
    pub variadic: bool,
}

/// An inline C expression.
#[derive(Debug, Clone, PartialEq)]
pub struct InlineC {
    pub code: String,
}

/// A complete Axion module — the top-level compilation unit.
#[derive(Debug, Clone)]
pub struct Module {
    pub imports: Vec<Import>,
    pub structs: Vec<StructDef>,
    pub externs: Vec<ExternDecl>,
    pub functions: Vec<FnDef>,
}

// ── Spec AST ──────────────────────────────────────────────

/// A parameter in a spec function signature.
#[derive(Debug, Clone)]
pub struct SpecParam {
    pub name: String,
    pub ty: String,
}

/// A function specification with contracts.
#[derive(Debug, Clone)]
pub struct SpecFn {
    pub name: String,
    pub readable_name: String,
    pub params: Vec<SpecParam>,
    pub ret_type: String,
    pub preconditions: Vec<String>,
    pub postconditions: Vec<String>,
    pub description: String,
}

/// A specification module containing function contracts.
#[derive(Debug, Clone)]
pub struct SpecModule {
    pub name: String,
    pub functions: Vec<SpecFn>,
}
