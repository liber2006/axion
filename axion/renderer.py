"""Render Axion AST + metadata into human-readable Python-like pseudocode."""
from __future__ import annotations

from typing import Optional

from .ast_nodes import (
    AxModule, AxFnDef, AxBlock, AxLiteral, AxRef, AxOntCall, AxFnCall,
    AxBinOp, AxTernary, AxAssign, AxVar,
    SpecModule, SpecFn, Ontology, LogModule, LogEntry, expand_type,
    AxImport, AxStructDef, AxStructNew, AxFieldAccess, AxIndex,
    AxListLiteral, AxDictLiteral, AxForLoop, AxWhileLoop, AxMatch,
    AxIfBlock, AxTryExpr, AxPipe, AxReturn, AxLambda,
)
from .ont_runtime import ont_to_python


# Python literal mapping for booleans and null
_PYTHON_LITERALS = {"true": "True", "false": "False", "null": "None"}


def render(
    ax: AxModule,
    spec: Optional[SpecModule] = None,
    ont: Optional[Ontology] = None,
    log: Optional[LogModule] = None,
) -> str:
    """Render an AxModule to beautiful, annotated pseudocode."""
    sections: list[str] = []

    # Module header
    if spec:
        sections.append(f"# Module: {spec.name}")
        sections.append("")

    # Imports
    for imp in ax.imports:
        if imp.refs:
            sections.append(f"from {imp.module} import {', '.join(imp.refs)}")
        else:
            sections.append(f"import {imp.module}")
    if ax.imports:
        sections.append("")

    # Structs
    for ref, struct in ax.structs.items():
        class_name = ref[0].upper() + ref[1:] if ref else ref
        sections.append(f"@dataclass")
        sections.append(f"class {class_name}:")
        for fname, ftype in struct.fields:
            sections.append(f"    {fname}: {expand_type(ftype)}")
        sections.append("")

    for ref, fn in ax.functions.items():
        spec_fn = spec.functions.get(ref) if spec else None
        log_entry = log.entries.get(ref) if log else None
        sections.append(_render_fn(ref, fn, spec_fn, log_entry))
        sections.append("")

    # Main guard
    if "main" in ax.functions:
        sections.append("")
        sections.append('if __name__ == "__main__":')
        sections.append("    main()")
        sections.append("")

    return "\n".join(sections)


def _build_name_map(
    ref: str, fn: AxFnDef, spec_fn: Optional[SpecFn], log_entry: Optional[LogEntry]
) -> dict[int, str]:
    """Build index->name mapping from spec params and log var_names."""
    names: dict[int, str] = {}
    # Spec params first
    if spec_fn and len(spec_fn.params) == len(fn.param_types):
        for i, p in enumerate(spec_fn.params):
            names[i] = p.name
    else:
        for i in range(len(fn.param_types)):
            names[i] = f"a{i}"
    return names


def _build_var_map(log_entry: Optional[LogEntry]) -> dict[str, str]:
    """Build short_var->readable_name mapping from log."""
    if log_entry and log_entry.var_names:
        return dict(log_entry.var_names)
    return {}


def _render_fn(
    ref: str,
    fn: AxFnDef,
    spec_fn: Optional[SpecFn],
    log_entry: Optional[LogEntry],
) -> str:
    """Render a single function with full annotations."""
    name_map = _build_name_map(ref, fn, spec_fn, log_entry)
    var_map = _build_var_map(log_entry)

    # Function name and signature
    func_name = spec_fn.name if spec_fn else ref

    params = []
    for i, compact_t in enumerate(fn.param_types):
        pname = name_map.get(i, f"a{i}")
        ptype = expand_type(compact_t)
        params.append(f"{pname}: {ptype}")

    ret_type = expand_type(fn.return_type)
    sig = f"def {func_name}({', '.join(params)}) -> {ret_type}:"

    lines = [sig]

    # Docstring from spec
    if spec_fn and spec_fn.description:
        lines.append(f'    """{spec_fn.description}"""')

    # Preconditions
    if spec_fn:
        for pre in spec_fn.preconditions:
            lines.append(f"    # pre: {pre}")

    # Postconditions
    if spec_fn:
        for post in spec_fn.postconditions:
            lines.append(f"    # post: {post}")

    # Body
    body_lines = _render_block(fn.body, name_map, var_map, indent=0)
    for line in body_lines:
        lines.append(f"    {line}")

    # Log: approach and alternatives
    if log_entry:
        if log_entry.rationale:
            lines.append(f"    # approach: {log_entry.rationale}")
        if log_entry.alternatives:
            for alt in log_entry.alternatives:
                lines.append(f"    # alt: {alt}")

    return "\n".join(lines)


def _render_block(
    block: AxBlock,
    name_map: dict[int, str],
    var_map: dict[str, str],
    indent: int = 0,
) -> list[str]:
    """Render a block with readable variable names."""
    prefix = "    " * indent
    lines: list[str] = []
    for stmt in block.statements:
        if isinstance(stmt, AxAssign):
            readable_name = var_map.get(stmt.name, stmt.name)
            val = _render_expr(stmt.value, name_map, var_map)
            lines.append(f"{prefix}{readable_name} = {val}")
        elif isinstance(stmt, AxReturn):
            val = _render_expr(stmt.value, name_map, var_map)
            lines.append(f"{prefix}return {val}")
        elif isinstance(stmt, (AxForLoop, AxWhileLoop, AxIfBlock)):
            stmt_lines = _render_statement(stmt, name_map, var_map, indent)
            lines.extend(stmt_lines)
        else:
            lines.append(f"{prefix}{_render_expr(stmt, name_map, var_map)}")

    # Return expression
    if block.return_expr is not None:
        ret_lines = _render_return_expr(block.return_expr, name_map, var_map, indent)
        lines.extend(ret_lines)
    return lines


def _render_statement(
    stmt: object,
    name_map: dict[int, str],
    var_map: dict[str, str],
    indent: int = 0,
) -> list[str]:
    """Render a statement that needs multi-line output."""
    prefix = "    " * indent
    if isinstance(stmt, AxForLoop):
        iter_s = _render_expr(stmt.iter_expr, name_map, var_map)
        var_name = var_map.get(stmt.var, stmt.var)
        result = [f"{prefix}for {var_name} in {iter_s}:"]
        body_lines = _render_block(stmt.body, name_map, var_map, indent + 1)
        result.extend(body_lines)
        return result
    if isinstance(stmt, AxWhileLoop):
        cond_s = _render_expr(stmt.cond, name_map, var_map)
        result = [f"{prefix}while {cond_s}:"]
        body_lines = _render_block(stmt.body, name_map, var_map, indent + 1)
        result.extend(body_lines)
        return result
    if isinstance(stmt, AxIfBlock):
        return _render_if_statement(stmt, name_map, var_map, indent)
    return [f"{prefix}{_render_expr(stmt, name_map, var_map)}"]


def _render_if_statement(
    node: AxIfBlock,
    name_map: dict[int, str],
    var_map: dict[str, str],
    indent: int = 0,
) -> list[str]:
    """Render an if block as a proper if/else statement."""
    prefix = "    " * indent
    cond = _render_expr(node.cond, name_map, var_map)
    result = [f"{prefix}if {cond}:"]
    if node.then_body:
        then_lines = _render_block(node.then_body, name_map, var_map, indent + 1)
        result.extend(then_lines)
    else:
        result.append(f"{prefix}    pass")
    if node.else_body:
        # Check if else_body is trivial (just returns None)
        is_trivial = (
            not node.else_body.statements
            and isinstance(node.else_body.return_expr, AxLiteral)
            and node.else_body.return_expr.value in ("null", "None")
        )
        if not is_trivial:
            result.append(f"{prefix}else:")
            else_lines = _render_block(node.else_body, name_map, var_map, indent + 1)
            result.extend(else_lines)
    return result


def _render_return_expr(
    expr: object,
    name_map: dict[int, str],
    var_map: dict[str, str],
    indent: int = 0,
) -> list[str]:
    """Render a return expression, handling multi-line forms."""
    prefix = "    " * indent
    if isinstance(expr, (AxForLoop, AxWhileLoop)):
        return _render_statement(expr, name_map, var_map, indent)
    if isinstance(expr, AxIfBlock):
        return _render_if_statement(expr, name_map, var_map, indent)
    if isinstance(expr, AxReturn):
        val = _render_expr(expr.value, name_map, var_map)
        return [f"{prefix}return {val}"]
    if isinstance(expr, AxAssign):
        readable_name = var_map.get(expr.name, expr.name)
        val = _render_expr(expr.value, name_map, var_map)
        return [f"{prefix}{readable_name} = {val}"]
    ret = _render_expr(expr, name_map, var_map)
    return [f"{prefix}return {ret}"]


def _render_expr(
    expr: object,
    name_map: dict[int, str],
    var_map: dict[str, str],
) -> str:
    """Render an expression to readable pseudocode."""
    if expr is None:
        return "None"

    if isinstance(expr, AxLiteral):
        if expr.kind == "str":
            return repr(expr.value)
        # Convert true/false/null to Python literals
        return _PYTHON_LITERALS.get(expr.value, expr.value)

    if isinstance(expr, AxRef):
        return name_map.get(expr.index, f"a{expr.index}")

    if isinstance(expr, AxVar):
        if expr.name == "null":
            return "None"
        return var_map.get(expr.name, expr.name)

    if isinstance(expr, AxOntCall):
        return _render_ont_call(expr, name_map, var_map)

    if isinstance(expr, AxFnCall):
        args = ", ".join(_render_expr(a, name_map, var_map) for a in expr.args)
        return f"{expr.ref}({args})"

    if isinstance(expr, AxBinOp):
        # Detect `expr == false` pattern → render as `not expr`
        if (expr.op == "==" and isinstance(expr.right, AxLiteral)
                and expr.right.value == "false"):
            left = _render_expr(expr.left, name_map, var_map)
            return f"not {left}"
        # Detect `expr != false` pattern → render as `expr` (truthy)
        if (expr.op == "!=" and isinstance(expr.right, AxLiteral)
                and expr.right.value == "false"):
            return _render_expr(expr.left, name_map, var_map)
        # Detect `expr == true` → render as `expr`
        if (expr.op == "==" and isinstance(expr.right, AxLiteral)
                and expr.right.value == "true"):
            return _render_expr(expr.left, name_map, var_map)

        left = _render_expr(expr.left, name_map, var_map)
        right = _render_expr(expr.right, name_map, var_map)
        if isinstance(expr.left, (AxBinOp, AxTernary)):
            left = f"({left})"
        if isinstance(expr.right, (AxBinOp, AxTernary)):
            right = f"({right})"
        return f"{left} {expr.op} {right}"

    if isinstance(expr, AxTernary):
        cond = _render_expr(expr.cond, name_map, var_map)
        then = _render_expr(expr.then_expr, name_map, var_map)
        else_ = _render_expr(expr.else_expr, name_map, var_map)
        return f"({then} if {cond} else {else_})"

    if isinstance(expr, AxStructNew):
        ref_name = expr.ref[0].upper() + expr.ref[1:] if expr.ref else expr.ref
        args = ", ".join(_render_expr(a, name_map, var_map) for a in expr.args)
        return f"{ref_name}({args})"

    if isinstance(expr, AxFieldAccess):
        obj = _render_expr(expr.obj, name_map, var_map)
        return f"{obj}.{expr.field}"

    if isinstance(expr, AxIndex):
        obj = _render_expr(expr.obj, name_map, var_map)
        idx = _render_expr(expr.index, name_map, var_map)
        return f"{obj}[{idx}]"

    if isinstance(expr, AxListLiteral):
        elems = ", ".join(_render_expr(e, name_map, var_map) for e in expr.elements)
        return f"[{elems}]"

    if isinstance(expr, AxDictLiteral):
        pairs = ", ".join(
            f"{_render_expr(k, name_map, var_map)}: {_render_expr(v, name_map, var_map)}"
            for k, v in expr.pairs
        )
        return "{" + pairs + "}"

    if isinstance(expr, AxForLoop):
        iter_s = _render_expr(expr.iter_expr, name_map, var_map)
        var_name = var_map.get(expr.var, expr.var)
        body_s = _render_expr(expr.body.return_expr, name_map, var_map) if expr.body else "..."
        return f"[{body_s} for {var_name} in {iter_s}]"

    if isinstance(expr, AxWhileLoop):
        cond_s = _render_expr(expr.cond, name_map, var_map)
        return f"while {cond_s}: ..."

    if isinstance(expr, AxMatch):
        e = _render_expr(expr.expr, name_map, var_map)
        lines = [f"match {e}:"]
        for pat, body in expr.arms:
            p = _render_expr(pat, name_map, var_map)
            b = _render_expr(body, name_map, var_map)
            lines.append(f"    case {p}: {b}")
        return "\n".join(lines)

    if isinstance(expr, AxIfBlock):
        # When used as an expression (inline), use ternary form
        cond = _render_expr(expr.cond, name_map, var_map)
        then = _render_expr(expr.then_body.return_expr, name_map, var_map) if expr.then_body else "None"
        if expr.else_body:
            else_ = _render_expr(expr.else_body.return_expr, name_map, var_map)
            return f"({then} if {cond} else {else_})"
        return f"({then} if {cond} else None)"

    if isinstance(expr, AxTryExpr):
        try_s = _render_expr(expr.try_expr, name_map, var_map)
        catch_s = _render_expr(expr.catch_expr, name_map, var_map)
        return f"try {try_s} except {catch_s}"

    if isinstance(expr, AxPipe):
        val = _render_expr(expr.value, name_map, var_map)
        fn = _render_expr(expr.fn, name_map, var_map)
        return f"{fn}({val})"

    if isinstance(expr, AxReturn):
        val = _render_expr(expr.value, name_map, var_map)
        return f"return {val}"

    if isinstance(expr, AxLambda):
        params = ", ".join(f"a{i}" for i in range(expr.param_count))
        # Lambda params override outer refs; higher indices fall through to outer name_map
        lambda_name_map = dict(name_map)
        for i in range(expr.param_count):
            lambda_name_map[i] = f"a{i}"
        # If body is an AxBlock, render its return_expr directly
        if isinstance(expr.body, AxBlock):
            if not expr.body.statements and expr.body.return_expr is not None:
                body = _render_expr(expr.body.return_expr, lambda_name_map, var_map)
                return f"lambda {params}: {body}"
            else:
                # Multi-statement lambda - render body lines
                body_lines = _render_block(expr.body, lambda_name_map, var_map)
                if len(body_lines) == 1:
                    return f"lambda {params}: {body_lines[0]}"
                inner = "; ".join(body_lines)
                return f"lambda {params}: ({inner})"
        body = _render_expr(expr.body, lambda_name_map, var_map)
        return f"lambda {params}: {body}"

    if isinstance(expr, AxBlock):
        # Standalone block reference (e.g. inside lambda)
        if not expr.statements and expr.return_expr is not None:
            return _render_expr(expr.return_expr, name_map, var_map)
        lines = []
        for stmt in expr.statements:
            lines.append(_render_expr(stmt, name_map, var_map))
        if expr.return_expr is not None:
            lines.append(_render_expr(expr.return_expr, name_map, var_map))
        return "; ".join(lines) if lines else "None"

    if isinstance(expr, AxAssign):
        readable_name = var_map.get(expr.name, expr.name)
        val = _render_expr(expr.value, name_map, var_map)
        return f"{readable_name} = {val}"

    return f"<unknown:{type(expr).__name__}>"


def _render_ont_call(
    call: AxOntCall,
    name_map: dict[int, str],
    var_map: dict[str, str],
) -> str:
    """Render an ontology call using the shared ont_runtime mappings."""
    args = [_render_expr(a, name_map, var_map) for a in call.args]
    return ont_to_python(call.path, args)
