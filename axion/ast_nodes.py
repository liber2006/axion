"""Shared AST node definitions for Axion.

The AST is the interface between all components:
  - Parsers produce AST nodes
  - Transpiler consumes AST → Python
  - Renderer consumes AST + Spec + Ontology → human-readable
  - Validator checks AST against Spec
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional


# ── Spec AST ──────────────────────────────────────────────

@dataclass
class SpecParam:
    name: str
    type: str

@dataclass
class SpecFn:
    ref: str                          # @-reference id
    name: str
    params: list[SpecParam]
    return_type: str
    preconditions: list[str] = field(default_factory=list)
    postconditions: list[str] = field(default_factory=list)
    description: str = ""

@dataclass
class SpecModule:
    name: str
    functions: dict[str, SpecFn] = field(default_factory=dict)


# ── Ontology AST ──────────────────────────────────────────

@dataclass
class OntEntry:
    short: str          # compact alias (e.g. "print")
    expansion: str      # what it expands to (e.g. "stdout(str) -> void")
    signature: str      # callable signature for transpilation

@dataclass
class OntCategory:
    name: str           # e.g. "io", "str", "math"
    entries: dict[str, OntEntry] = field(default_factory=dict)

@dataclass
class Ontology:
    categories: dict[str, OntCategory] = field(default_factory=dict)

    def resolve(self, path: str) -> Optional[OntEntry]:
        """Resolve O.category.entry path."""
        parts = path.split(".")
        if len(parts) == 2:
            cat, entry = parts
            if cat in self.categories and entry in self.categories[cat].entries:
                return self.categories[cat].entries[entry]
        return None


# ── Axion (.ax) AST ───────────────────────────────────────

@dataclass
class AxLiteral:
    value: str          # raw literal: string, number, bool
    kind: str           # "str", "num", "bool"

@dataclass
class AxRef:
    index: int          # a0, a1, a2 → 0, 1, 2

@dataclass
class AxOntCall:
    path: str           # "io.print", "str.fmt"
    args: list          # list of AxExpr

@dataclass
class AxFnCall:
    ref: str            # @-reference to another function
    args: list          # list of AxExpr

@dataclass
class AxBinOp:
    op: str             # +, -, *, /, %, ==, !=, <, >, <=, >=
    left: object        # AxExpr
    right: object       # AxExpr

@dataclass
class AxTernary:
    cond: object        # AxExpr
    then_expr: object   # AxExpr
    else_expr: object   # AxExpr

@dataclass
class AxAssign:
    name: str           # variable name (short, like v, w, x)
    value: object       # AxExpr

@dataclass
class AxVar:
    name: str           # reference to assigned variable

@dataclass
class AxBlock:
    statements: list    # list of AxStatement (assigns + final expr)
    return_expr: object # final expression (the return value)

@dataclass
class AxFnDef:
    ref: str                        # @-reference id
    param_types: list[str]          # ["s", "i", "f", "b", "e2"] compact types
    return_type: str                # compact return type
    body: AxBlock

# ── Imports ──

@dataclass
class AxImport:
    module: str          # module name
    refs: list[str] = field(default_factory=list)  # which @refs to import, empty = all

# ── Structs ──

@dataclass
class AxStructDef:
    ref: str             # @-reference
    fields: list[tuple[str, str]] = field(default_factory=list)  # (name, compact_type) pairs

@dataclass
class AxStructNew:
    ref: str             # struct @ref
    args: list = field(default_factory=list)  # field values (AxExpr list)

@dataclass
class AxFieldAccess:
    obj: object = None   # AxExpr
    field: str = ""      # field name

@dataclass
class AxIndex:
    obj: object = None   # AxExpr
    index: object = None # AxExpr

# ── Collections ──

@dataclass
class AxListLiteral:
    elements: list = field(default_factory=list)  # list of AxExpr

@dataclass
class AxDictLiteral:
    pairs: list[tuple] = field(default_factory=list)  # list of (AxExpr, AxExpr) key-value pairs

# ── Control Flow ──

@dataclass
class AxForLoop:
    var: str = ""        # loop variable
    iter_expr: object = None  # AxExpr to iterate over
    body: object = None  # AxBlock

@dataclass
class AxWhileLoop:
    cond: object = None  # AxExpr
    body: object = None  # AxBlock

@dataclass
class AxMatch:
    expr: object = None  # AxExpr to match on
    arms: list[tuple] = field(default_factory=list)  # (pattern_expr, body_expr) pairs

@dataclass
class AxIfBlock:
    cond: object = None       # AxExpr
    then_body: object = None  # AxBlock
    else_body: object = None  # AxBlock or None

# ── Error Handling ──

@dataclass
class AxTryExpr:
    try_expr: object = None   # AxExpr
    catch_expr: object = None # AxExpr (fallback value)

# ── Pipe ──

@dataclass
class AxPipe:
    value: object = None # AxExpr (input)
    fn: object = None    # AxExpr (function to pipe into)

# ── Return ──

@dataclass
class AxReturn:
    value: object = None # AxExpr

# ── Lambda ──

@dataclass
class AxLambda:
    param_count: int = 0 # number of params (accessed as a0, a1...)
    body: object = None  # AxExpr

@dataclass
class AxExternDecl:
    ref: str              # function name
    param_types: list[str] = field(default_factory=list)
    return_type: str = "v"
    c_name: str = ""      # actual C function name (defaults to ref)
    variadic: bool = False

    def __post_init__(self):
        if not self.c_name:
            self.c_name = self.ref

@dataclass
class AxInlineC:
    code: str    # raw C code to embed

@dataclass
class AxModule:
    imports: list[AxImport] = field(default_factory=list)
    structs: dict[str, AxStructDef] = field(default_factory=dict)
    externs: dict[str, AxExternDecl] = field(default_factory=dict)
    functions: dict[str, AxFnDef] = field(default_factory=dict)


# ── Log AST ───────────────────────────────────────────────

@dataclass
class LogEntry:
    ref: str
    var_names: dict[str, str] = field(default_factory=dict)      # v → "taxable_income"
    alternatives: list[str] = field(default_factory=list)
    rationale: str = ""

@dataclass
class LogModule:
    entries: dict[str, LogEntry] = field(default_factory=dict)


# ── Type mapping ──────────────────────────────────────────

COMPACT_TYPES = {
    "s": "str",
    "i": "int",
    "f": "float",
    "b": "bool",
    "v": "None",
    "J": "dict",        # JSON
    "L": "list",
    "e": "enum",
}

def expand_type(compact: str) -> str:
    """Expand compact type to full type. e.g. 's' → 'str', 'e2' → 'enum(2)'."""
    if compact.startswith("e") and len(compact) > 1:
        return f"enum({compact[1:]})"
    return COMPACT_TYPES.get(compact, compact)
