"""Transpile Axion .ax AST to heavily-optimized C code.

Generates C with aggressive optimization hints (function attributes,
branch prediction, restrict qualifiers, pragma hints) that give
gcc/clang enough information to produce optimal machine code.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from .ast_nodes import (
    AxModule, AxFnDef, AxBlock, AxLiteral, AxRef, AxOntCall, AxFnCall,
    AxBinOp, AxTernary, AxAssign, AxVar, SpecModule, Ontology,
    AxListLiteral, AxDictLiteral, AxStructNew, AxFieldAccess, AxIndex,
    AxForLoop, AxWhileLoop, AxIfBlock, AxReturn, AxMatch, AxTryExpr,
    AxPipe, AxLambda, AxExternDecl, AxInlineC,
)

# ── Type mapping ─────────────────────────────────────────

_fn_return_types: dict[str, str] = {}

C_TYPES = {
    "s": "const char*",
    "i": "int64_t",
    "f": "double",
    "b": "int",
    "v": "void",
    "J": "AxJson*",
    "L": "AxList*",
}


def _c_type(compact: str) -> str:
    return C_TYPES.get(compact, "int64_t")


def _runtime_header() -> str:
    """Return the runtime.h content to embed."""
    p = Path(__file__).resolve().parent.parent / "stdlib" / "runtime.h"
    return p.read_text(encoding="utf-8")


# ── Side-effect analysis ─────────────────────────────────

class _FnClassification:
    """Classification of a function for optimization attributes."""
    __slots__ = ("is_recursive", "has_side_effects", "reads_memory")

    def __init__(self):
        self.is_recursive = False
        self.has_side_effects = False
        self.reads_memory = False

    @property
    def attr_kind(self) -> str:
        """Return 'const', 'pure', 'normal', or 'recursive'."""
        if self.is_recursive:
            return "recursive"
        if self.has_side_effects:
            return "normal"
        if self.reads_memory:
            return "pure"
        return "const"


def _classify_functions(ax: AxModule) -> dict[str, _FnClassification]:
    """Classify every function for optimization attributes."""
    fn_defs = ax.functions
    result: dict[str, _FnClassification] = {}

    for ref, fn in fn_defs.items():
        c = _FnClassification()
        c.is_recursive = _contains_call_to(fn.body, ref)
        c.has_side_effects = _has_side_effects(fn.body, set(), fn_defs)
        c.reads_memory = _reads_memory(fn.body, fn_defs)
        result[ref] = c

    return result


def _has_side_effects(node, visited: set, fn_defs: dict) -> bool:
    if node is None:
        return False
    if isinstance(node, AxOntCall):
        if node.path.startswith("io."):
            return True
        return any(_has_side_effects(a, visited, fn_defs) for a in node.args)
    if isinstance(node, AxBlock):
        for s in node.statements:
            if _has_side_effects(s, visited, fn_defs):
                return True
        return _has_side_effects(node.return_expr, visited, fn_defs)
    if isinstance(node, AxFnCall):
        ref = node.ref
        if ref in visited:
            return False
        if ref in fn_defs:
            visited.add(ref)
            return _has_side_effects(fn_defs[ref].body, visited, fn_defs)
        return any(_has_side_effects(a, visited, fn_defs) for a in node.args)
    if isinstance(node, AxBinOp):
        return _has_side_effects(node.left, visited, fn_defs) or _has_side_effects(node.right, visited, fn_defs)
    if isinstance(node, AxTernary):
        return (_has_side_effects(node.cond, visited, fn_defs) or
                _has_side_effects(node.then_expr, visited, fn_defs) or
                _has_side_effects(node.else_expr, visited, fn_defs))
    if isinstance(node, AxAssign):
        return _has_side_effects(node.value, visited, fn_defs)
    if isinstance(node, AxReturn):
        return _has_side_effects(node.value, visited, fn_defs) if node.value else False
    return False


def _reads_memory(node, fn_defs: dict) -> bool:
    """Check if a function reads memory (string params, globals, etc.)."""
    if node is None:
        return False
    if isinstance(node, AxOntCall):
        # String operations read memory
        if node.path.startswith("str."):
            return True
        return any(_reads_memory(a, fn_defs) for a in node.args)
    if isinstance(node, AxBlock):
        for s in node.statements:
            if _reads_memory(s, fn_defs):
                return True
        return _reads_memory(node.return_expr, fn_defs)
    if isinstance(node, AxFnCall):
        return True  # conservative: calling another fn may read memory
    if isinstance(node, AxBinOp):
        return _reads_memory(node.left, fn_defs) or _reads_memory(node.right, fn_defs)
    if isinstance(node, AxTernary):
        return (_reads_memory(node.cond, fn_defs) or
                _reads_memory(node.then_expr, fn_defs) or
                _reads_memory(node.else_expr, fn_defs))
    if isinstance(node, AxAssign):
        return _reads_memory(node.value, fn_defs)
    if isinstance(node, AxReturn):
        return _reads_memory(node.value, fn_defs) if node.value else False
    if isinstance(node, AxFieldAccess):
        return True
    if isinstance(node, AxIndex):
        return True
    return False


def _contains_call_to(node, ref: str) -> bool:
    if node is None:
        return False
    if isinstance(node, AxFnCall):
        if node.ref == ref:
            return True
        return any(_contains_call_to(a, ref) for a in node.args)
    if isinstance(node, AxBlock):
        for s in node.statements:
            if _contains_call_to(s, ref):
                return True
        return _contains_call_to(node.return_expr, ref)
    if isinstance(node, AxBinOp):
        return _contains_call_to(node.left, ref) or _contains_call_to(node.right, ref)
    if isinstance(node, AxTernary):
        return (_contains_call_to(node.cond, ref) or
                _contains_call_to(node.then_expr, ref) or
                _contains_call_to(node.else_expr, ref))
    if isinstance(node, AxOntCall):
        return any(_contains_call_to(a, ref) for a in node.args)
    if isinstance(node, AxAssign):
        return _contains_call_to(node.value, ref)
    if isinstance(node, AxReturn):
        return _contains_call_to(node.value, ref) if node.value else False
    return False


# ── Spec helpers ─────────────────────────────────────────

def _spec_nonneg_params(ref: str, spec: Optional[SpecModule]) -> set[str]:
    """Return set of param names known to be non-negative from spec preconditions."""
    if not spec or ref not in spec.functions:
        return set()
    spec_fn = spec.functions[ref]
    nonneg = set()
    for pre in spec_fn.preconditions:
        # Match patterns like "n >= 0", "x > 0", "n > -1"
        for p in spec_fn.params:
            if f"{p.name} >= 0" in pre or f"{p.name} > -1" in pre or f"{p.name} > 0" in pre:
                nonneg.add(p.name)
    return nonneg


# ── Main entry point ─────────────────────────────────────

def transpile_c(
    ax: AxModule,
    spec: Optional[SpecModule] = None,
    ont: Optional[Ontology] = None,
) -> str:
    """Transpile an AxModule to heavily-optimized standalone C source code."""
    global _fn_return_types, _current_externs
    _fn_return_types = {ref: fn.return_type for ref, fn in ax.functions.items()}
    # Also register extern return types so _infer_c_type / _expr_is_* can find them
    for ref, ext in ax.externs.items():
        _fn_return_types[ref] = ext.return_type
    _current_externs = ax.externs

    classifications = _classify_functions(ax)
    lines: list[str] = []

    # File header with optimization pragmas
    lines.append("/* Axion generated — whole-program optimized */")
    lines.append('#pragma GCC optimize("O3,unroll-loops,inline-functions")')
    lines.append("")

    # Embed runtime
    lines.append(_runtime_header())
    lines.append("")

    # Extern C declarations
    if ax.externs:
        lines.append("/* ── Extern declarations ── */")
        for name, ext in ax.externs.items():
            lines.append(_emit_extern_decl(ext))
        lines.append("")

    # Forward declarations with attributes
    lines.append("/* ── Forward declarations ── */")
    for ref, fn in ax.functions.items():
        if ref == "main":
            continue
        cls = classifications.get(ref, _FnClassification())
        fwd = _fn_forward_decl(ref, fn, cls, spec)
        lines.append(fwd)
    lines.append("")

    # Function implementations
    for ref, fn in ax.functions.items():
        cls = classifications.get(ref, _FnClassification())
        lines.append(_transpile_fn(ref, fn, cls, spec))
        lines.append("")

    # main() entry point
    lines.append("int main(void) {")
    lines.append("    ax_arena_init();")
    if "main" in ax.functions:
        lines.append("    ax_main();")
    lines.append("    ax_arena_destroy();")
    lines.append("    return 0;")
    lines.append("}")
    lines.append("")

    return "\n".join(lines)


def transpile_c_optimized(
    source: str,
    spec: Optional[SpecModule] = None,
    ont: Optional[Ontology] = None,
) -> str:
    """Convenience: parse .ax source and transpile to optimized C.

    Accepts raw .ax source text, parses it, and returns optimized C code.
    """
    from .ax_parser import parse_ax
    ax = parse_ax(source)
    return transpile_c(ax, spec=spec, ont=ont)


# ── Extern declaration generation ─────────────────────────

# Functions already declared in standard C headers — don't redeclare
_LIBC_FUNCTIONS = {
    "puts", "printf", "sprintf", "snprintf", "fprintf",
    "strlen", "strcmp", "strncmp", "strcpy", "strcat", "strstr",
    "malloc", "calloc", "realloc", "free",
    "atoi", "atol", "atof", "strtol", "strtod",
    "fopen", "fclose", "fread", "fwrite", "fgets", "fputs",
    "exit", "abort", "system", "getenv",
    "memcpy", "memset", "memmove",
    "rand", "srand", "time", "clock",
    "abs", "sqrt", "pow", "sin", "cos", "log",
}

def _emit_extern_decl(ext: AxExternDecl) -> str:
    """Emit a C extern function declaration. Skip libc functions."""
    if ext.c_name in _LIBC_FUNCTIONS:
        return f"/* extern {ext.c_name} — provided by libc */"
    ret = _c_type(ext.return_type)
    params = []
    for i, ct in enumerate(ext.param_types):
        params.append(_c_type(ct))
    if ext.variadic:
        params.append("...")
    param_str = ", ".join(params) if params else "void"
    return f"extern {ret} {ext.c_name}({param_str});"


# Store module-level reference to externs for expression transpilation
_current_externs: dict[str, AxExternDecl] = {}


# ── Function generation ──────────────────────────────────

def _c_fn_name(ref: str) -> str:
    return f"ax_{ref}"


def _param_names(ref: str, fn: AxFnDef, spec: Optional[SpecModule]) -> list[str]:
    if spec and ref in spec.functions:
        spec_fn = spec.functions[ref]
        if len(spec_fn.params) == len(fn.param_types):
            return [p.name for p in spec_fn.params]
    return [f"a{i}" for i in range(len(fn.param_types))]


def _fn_attrs(ref: str, cls: _FnClassification) -> str:
    """Generate __attribute__ string for a function definition."""
    if ref == "main":
        return ""
    kind = cls.attr_kind
    if kind == "recursive":
        return "__attribute__((noinline))"
    if kind == "const":
        return "__attribute__((const, always_inline))"
    if kind == "pure":
        return "__attribute__((pure, always_inline))"
    # normal (has side effects)
    return "__attribute__((always_inline))"


def _fn_forward_decl(ref: str, fn: AxFnDef, cls: _FnClassification, spec: Optional[SpecModule]) -> str:
    """Generate forward declaration with attributes."""
    names = _param_names(ref, fn, spec)
    params = []
    for i, ct in enumerate(fn.param_types):
        pname = names[i] if i < len(names) else f"a{i}"
        ctype = _c_type(ct)
        if ct == "s":
            params.append(f"const char* __restrict__ const {pname}")
        else:
            params.append(f"{ctype} {pname}")
    param_str = ", ".join(params) if params else "void"
    ret = _c_type(fn.return_type)

    kind = cls.attr_kind
    prefix = "static" if kind == "recursive" else "static inline"

    # Build nonnull attribute for string params
    nonnull_indices = [str(i + 1) for i, ct in enumerate(fn.param_types) if ct == "s"]
    nonnull_attr = ""
    if nonnull_indices:
        nonnull_attr = f" __attribute__((nonnull({','.join(nonnull_indices)})))"

    # Purity attribute
    if kind == "const":
        purity = " __attribute__((const))"
    elif kind == "pure":
        purity = " __attribute__((pure))"
    else:
        purity = ""

    return f"{prefix} {ret} {_c_fn_name(ref)}({param_str}){nonnull_attr}{purity};"


def _fn_signature_optimized(ref: str, fn: AxFnDef, cls: _FnClassification, spec: Optional[SpecModule]) -> str:
    """Generate function signature with full optimization attributes."""
    names = _param_names(ref, fn, spec)
    params = []
    for i, ct in enumerate(fn.param_types):
        pname = names[i] if i < len(names) else f"a{i}"
        ctype = _c_type(ct)
        if ct == "s":
            params.append(f"const char* __restrict__ const {pname}")
        else:
            params.append(f"{ctype} {pname}")
    param_str = ", ".join(params) if params else "void"
    ret = _c_type(fn.return_type)

    if ref == "main":
        return f"void {_c_fn_name(ref)}({param_str})"

    kind = cls.attr_kind
    prefix = "static" if kind == "recursive" else "static inline"
    attrs = _fn_attrs(ref, cls)

    return f"{prefix} {attrs}\n{ret} {_c_fn_name(ref)}({param_str})"


def _fn_signature(ref: str, fn: AxFnDef, spec: Optional[SpecModule]) -> str:
    """Legacy signature for backward compatibility."""
    names = _param_names(ref, fn, spec)
    params = []
    for i, ct in enumerate(fn.param_types):
        pname = names[i] if i < len(names) else f"a{i}"
        params.append(f"{_c_type(ct)} {pname}")
    param_str = ", ".join(params) if params else "void"
    return f"{_c_type(fn.return_type)} {_c_fn_name(ref)}({param_str})"


def _transpile_fn(ref: str, fn: AxFnDef, cls: _FnClassification, spec: Optional[SpecModule]) -> str:
    names = _param_names(ref, fn, spec)
    name_map = {i: names[i] for i in range(len(names))}
    nonneg_params = _spec_nonneg_params(ref, spec)
    ctx = _Ctx(name_map, fn.return_type, is_recursive=cls.is_recursive, nonneg_params=nonneg_params)

    sig = _fn_signature_optimized(ref, fn, cls, spec)
    body_lines = _transpile_block(fn.body, ctx)

    result = [f"{sig} {{"]
    for line in body_lines:
        result.append(f"    {line}")
    result.append("}")
    return "\n".join(result)


class _Ctx:
    """Context for transpiling expressions within a function."""
    def __init__(self, name_map: dict[int, str], return_type: str,
                 is_recursive: bool = False, nonneg_params: set[str] | None = None):
        self.name_map = name_map
        self.return_type = return_type
        self.tmp_counter = 0
        self.is_recursive = is_recursive
        self.nonneg_params = nonneg_params or set()
        self.assigned_vars: set[str] = set()  # track assigned variables for const

    def tmp(self) -> str:
        self.tmp_counter += 1
        return f"_t{self.tmp_counter}"


# ── Block / statement generation ─────────────────────────

def _transpile_block(block: AxBlock, ctx: _Ctx) -> list[str]:
    lines: list[str] = []
    for stmt in block.statements:
        if isinstance(stmt, AxAssign):
            val, pre = _transpile_expr_with_pre(stmt.value, ctx)
            lines.extend(pre)
            c_type = _infer_c_type(stmt.value)
            # Use const for single-assignment variables
            if stmt.name not in ctx.assigned_vars:
                ctx.assigned_vars.add(stmt.name)
                lines.append(f"const {c_type} {stmt.name} = {val};")
            else:
                lines.append(f"{c_type} {stmt.name} = {val};")
        else:
            val, pre = _transpile_expr_with_pre(stmt, ctx)
            lines.extend(pre)
            lines.append(f"{val};")

    if block.return_expr is not None:
        val, pre = _transpile_expr_with_pre(block.return_expr, ctx)
        lines.extend(pre)
        if ctx.return_type != "v":
            lines.append(f"return {val};")
        else:
            if not _is_pure_literal(block.return_expr):
                lines.append(f"{val};")

    return lines


def _is_pure_literal(expr) -> bool:
    return isinstance(expr, AxLiteral)


def _infer_c_type(expr) -> str:
    """Best-effort type inference for variable declarations."""
    if isinstance(expr, AxLiteral):
        if expr.kind == "str":
            return "const char* __restrict__"
        if expr.kind == "num":
            if "." in expr.value:
                return "double"
            return "int64_t"
        if expr.kind == "bool":
            return "int"
    if isinstance(expr, AxOntCall):
        path = expr.path
        if path in ("str.fmt", "str.cat", "conv.itoa"):
            return "const char* __restrict__"
        if path == "str.len":
            return "int64_t"
        if path.startswith("math."):
            return "int64_t"
    if isinstance(expr, AxBinOp):
        return "int64_t"
    if isinstance(expr, AxTernary):
        return _infer_c_type(expr.then_expr)
    if isinstance(expr, AxInlineC):
        return "int64_t"
    if isinstance(expr, AxFnCall):
        rt = _fn_return_types.get(expr.ref, "i")
        return _c_type(rt)
    return "int64_t"


# ── Expression generation ────────────────────────────────

def _transpile_expr_with_pre(expr, ctx: _Ctx) -> tuple[str, list[str]]:
    """Return (expr_str, list_of_prerequisite_statements)."""
    # Handle print specially — it's a statement in C
    if isinstance(expr, AxOntCall) and expr.path == "io.print":
        args_c = []
        pre = []
        for a in expr.args:
            v, p = _transpile_expr_with_pre(a, ctx)
            pre.extend(p)
            args_c.append((v, a))

        stmts = []
        stmts.extend(pre)
        if len(args_c) == 1:
            val, orig = args_c[0]
            if _expr_is_string(orig):
                stmts.append(f'printf("%s\\n", {val});')
            elif _expr_is_int(orig):
                stmts.append(f'printf("%lld\\n", (long long){val});')
            elif _expr_is_float(orig):
                stmts.append(f'printf("%g\\n", {val});')
            else:
                stmts.append(f'printf("%s\\n", {val});')
        elif len(args_c) == 0:
            stmts.append('printf("\\n");')
        else:
            parts = []
            fmt_parts = []
            for val, orig in args_c:
                if _expr_is_string(orig):
                    fmt_parts.append("%s")
                    parts.append(val)
                elif _expr_is_int(orig):
                    fmt_parts.append("%lld")
                    parts.append(f"(long long){val}")
                else:
                    fmt_parts.append("%s")
                    parts.append(val)
            fmt = " ".join(fmt_parts) + "\\n"
            stmts.append(f'printf("{fmt}", {", ".join(parts)});')

        return "(void)0", stmts

    if isinstance(expr, AxInlineC):
        return expr.code, []

    return _transpile_expr(expr, ctx), []


def _expr_is_string(expr) -> bool:
    if isinstance(expr, AxLiteral) and expr.kind == "str":
        return True
    if isinstance(expr, AxOntCall) and expr.path in ("str.fmt", "str.cat", "conv.itoa"):
        return True
    if isinstance(expr, AxVar):
        return False
    if isinstance(expr, AxRef):
        return False
    if isinstance(expr, AxFnCall):
        rt = _fn_return_types.get(expr.ref, "")
        return rt == "s"
    return False


def _expr_is_int(expr) -> bool:
    if isinstance(expr, AxLiteral) and expr.kind == "num" and "." not in expr.value:
        return True
    if isinstance(expr, AxBinOp):
        return True
    if isinstance(expr, AxOntCall) and expr.path == "str.len":
        return True
    if isinstance(expr, AxOntCall) and expr.path.startswith("math."):
        return True
    if isinstance(expr, AxFnCall):
        rt = _fn_return_types.get(expr.ref, "")
        return rt == "i"
    return False


def _expr_is_float(expr) -> bool:
    if isinstance(expr, AxLiteral) and expr.kind == "num" and "." in expr.value:
        return True
    return False


def _is_base_case_check(cond) -> bool:
    """Detect if a ternary condition looks like a base-case check (e.g. a0 <= 1)."""
    if isinstance(cond, AxBinOp):
        if cond.op in ("<=", "<", "=="):
            # Comparing a param to a small literal
            if isinstance(cond.right, AxLiteral) and cond.right.kind == "num":
                try:
                    val = int(cond.right.value)
                    if val <= 2:
                        return True
                except ValueError:
                    pass
            if isinstance(cond.left, AxLiteral) and cond.left.kind == "num":
                try:
                    val = int(cond.left.value)
                    if val <= 2:
                        return True
                except ValueError:
                    pass
    return False


def _transpile_expr(expr, ctx: _Ctx) -> str:
    if isinstance(expr, AxLiteral):
        if expr.kind == "str":
            escaped = expr.value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
            return f'"{escaped}"'
        if expr.kind == "bool":
            return "1" if expr.value in ("true", "True", "1") else "0"
        return expr.value

    if isinstance(expr, AxRef):
        return ctx.name_map.get(expr.index, f"a{expr.index}")

    if isinstance(expr, AxVar):
        return expr.name

    if isinstance(expr, AxOntCall):
        return _transpile_ont_call(expr, ctx)

    if isinstance(expr, AxInlineC):
        return expr.code

    if isinstance(expr, AxFnCall):
        # Check if this is a call to an extern function
        if expr.ref in _current_externs:
            ext = _current_externs[expr.ref]
            args = ", ".join(_transpile_expr(a, ctx) for a in expr.args)
            return f"{ext.c_name}({args})"
        args = ", ".join(_transpile_expr(a, ctx) for a in expr.args)
        return f"{_c_fn_name(expr.ref)}({args})"

    if isinstance(expr, AxBinOp):
        left = _transpile_expr(expr.left, ctx)
        right = _transpile_expr(expr.right, ctx)
        if isinstance(expr.left, (AxBinOp, AxTernary)):
            left = f"({left})"
        if isinstance(expr.right, (AxBinOp, AxTernary)):
            right = f"({right})"
        return f"{left} {expr.op} {right}"

    if isinstance(expr, AxTernary):
        cond = _transpile_expr(expr.cond, ctx)
        then = _transpile_expr(expr.then_expr, ctx)
        else_ = _transpile_expr(expr.else_expr, ctx)
        # Branch prediction: in recursive functions, base case is unlikely
        if ctx.is_recursive and _is_base_case_check(expr.cond):
            return f"(__builtin_expect({cond}, 0) ? ({then}) : ({else_}))"
        return f"(({cond}) ? ({then}) : ({else_}))"

    if isinstance(expr, AxReturn):
        if expr.value is not None:
            val = _transpile_expr(expr.value, ctx)
            return f"return {val}"
        return "return"

    if isinstance(expr, AxListLiteral):
        return f"ax_list_new() /* list literal */"

    return f"/* unknown: {type(expr).__name__} */ 0"


def _transpile_ont_call(call: AxOntCall, ctx: _Ctx) -> str:
    args = [_transpile_expr(a, ctx) for a in call.args]
    path = call.path

    if path == "io.print":
        if args:
            return f'printf("%s\\n", {args[0]})'
        return 'printf("\\n")'

    # String ops
    if path == "str.fmt":
        if len(args) >= 2:
            orig_arg = call.args[1] if len(call.args) > 1 else None
            if len(args) == 2:
                if _expr_is_int(orig_arg):
                    return f"ax_str_fmt_i({args[0]}, {args[1]})"
                elif _expr_is_float(orig_arg):
                    return f"ax_str_fmt_f({args[0]}, {args[1]})"
                else:
                    return f"ax_str_fmt_s({args[0]}, {args[1]})"
            else:
                result = args[0]
                for i, a in enumerate(args[1:]):
                    orig = call.args[i + 1]
                    if _expr_is_int(orig):
                        result = f"ax_str_fmt_i({result}, {a})"
                    elif _expr_is_float(orig):
                        result = f"ax_str_fmt_f({result}, {a})"
                    else:
                        result = f"ax_str_fmt_s({result}, {a})"
                return result
        if len(args) == 1:
            return args[0]
        return '""'

    if path == "str.cat":
        if len(args) == 0:
            return '""'
        if len(args) == 1:
            return args[0]
        result = args[0]
        for a in args[1:]:
            result = f"ax_str_cat({result}, {a})"
        return result

    if path == "str.len":
        return f"(int64_t)strlen({args[0]})" if args else "0"

    if path == "str.upper":
        return f"ax_str_upper({args[0]})" if args else '""'

    # Math
    _math_ops = {
        "math.add": "+", "math.sub": "-", "math.mul": "*",
        "math.div": "/", "math.mod": "%",
    }
    if path in _math_ops and len(args) == 2:
        return f"({args[0]} {_math_ops[path]} {args[1]})"

    # Conversions
    if path == "conv.itoa":
        return f"ax_itoa({args[0]})" if args else '""'
    if path == "conv.atoi":
        return f"atoll({args[0]})" if args else "0"

    # io.read
    if path == "io.read":
        return "ax_io_read()"

    return f"/* O.{path} */ 0"
