"""Transpile Axion .ax AST to executable Python code."""
from __future__ import annotations

from typing import Optional

from .ast_nodes import (
    AxModule, AxFnDef, AxBlock, AxLiteral, AxRef, AxOntCall, AxFnCall,
    AxBinOp, AxTernary, AxAssign, AxVar, SpecModule, Ontology, expand_type,
    AxImport, AxStructDef, AxStructNew, AxFieldAccess, AxIndex,
    AxListLiteral, AxDictLiteral, AxForLoop, AxWhileLoop, AxMatch,
    AxIfBlock, AxTryExpr, AxPipe, AxReturn, AxLambda,
)


def transpile(
    ax: AxModule,
    spec: Optional[SpecModule] = None,
    ont: Optional[Ontology] = None,
) -> str:
    """Transpile an AxModule to executable Python source code."""
    lines: list[str] = []

    # Preamble for structs
    if ax.structs:
        lines.append("from dataclasses import dataclass")
        lines.append("")

    # Imports
    for imp in ax.imports:
        if imp.refs:
            lines.append(f"from {imp.module} import {', '.join(imp.refs)}")
        else:
            lines.append(f"import {imp.module}")
    if ax.imports:
        lines.append("")

    # Structs
    for ref, struct in ax.structs.items():
        lines.append("@dataclass")
        class_name = ref[0].upper() + ref[1:] if ref else ref
        lines.append(f"class {class_name}:")
        if struct.fields:
            for fname, ftype in struct.fields:
                lines.append(f"    {fname}: {expand_type(ftype)}")
        else:
            lines.append("    pass")
        lines.append("")

    for ref, fn in ax.functions.items():
        lines.append(_transpile_fn(ref, fn, spec))
        lines.append("")

    # Add main guard
    if "main" in ax.functions:
        lines.append("")
        lines.append('if __name__ == "__main__":')
        lines.append("    main()")
        lines.append("")

    return "\n".join(lines)


def _param_names(ref: str, fn: AxFnDef, spec: Optional[SpecModule]) -> list[str]:
    """Get parameter names, preferring spec names over a0, a1, ..."""
    if spec and ref in spec.functions:
        spec_fn = spec.functions[ref]
        if len(spec_fn.params) == len(fn.param_types):
            return [p.name for p in spec_fn.params]
    return [f"a{i}" for i in range(len(fn.param_types))]


def _transpile_fn(ref: str, fn: AxFnDef, spec: Optional[SpecModule]) -> str:
    """Transpile a single function definition."""
    names = _param_names(ref, fn, spec)
    name_map = {i: names[i] for i in range(len(names))}

    # Function name: use spec name if available, else ref
    func_name = ref
    if spec and ref in spec.functions:
        func_name = spec.functions[ref].name

    # Build parameter list with type annotations
    params = []
    for i, compact_t in enumerate(fn.param_types):
        pname = name_map.get(i, f"a{i}")
        full_type = expand_type(compact_t)
        params.append(f"{pname}: {full_type}")

    ret_type = expand_type(fn.return_type)
    sig = f"def {func_name}({', '.join(params)}) -> {ret_type}:"

    body_lines = _transpile_block(fn.body, name_map)

    result = [sig]
    for line in body_lines:
        result.append(f"    {line}")

    return "\n".join(result)


def _transpile_block(block: AxBlock, name_map: dict[int, str], indent: int = 0) -> list[str]:
    """Transpile a block (assignments + return expression)."""
    prefix = "    " * indent
    lines: list[str] = []
    for stmt in block.statements:
        if isinstance(stmt, AxAssign):
            val = _transpile_expr(stmt.value, name_map)
            lines.append(f"{prefix}{stmt.name} = {val}")
        elif isinstance(stmt, AxReturn):
            val = _transpile_expr(stmt.value, name_map)
            lines.append(f"{prefix}return {val}")
        else:
            line = _transpile_statement(stmt, name_map, indent)
            if line is not None:
                lines.append(line)
            else:
                lines.append(f"{prefix}{_transpile_expr(stmt, name_map)}")
    ret = _transpile_return_expr(block.return_expr, name_map, indent)
    lines.extend(ret)
    return lines


def _transpile_statement(stmt: object, name_map: dict[int, str], indent: int = 0) -> str | None:
    """Try to transpile a statement that needs special handling (loops, if, etc). Return None if not special."""
    prefix = "    " * indent
    if isinstance(stmt, AxForLoop):
        iter_s = _transpile_expr(stmt.iter_expr, name_map)
        body_lines = _transpile_block(stmt.body, name_map, indent + 1)
        result = [f"{prefix}for {stmt.var} in {iter_s}:"]
        for bl in body_lines:
            result.append(f"    {prefix}{bl}" if not bl.startswith("    " * (indent + 1)) else bl)
        return "\n".join(result)
    if isinstance(stmt, AxWhileLoop):
        cond_s = _transpile_expr(stmt.cond, name_map)
        body_lines = _transpile_block(stmt.body, name_map, indent + 1)
        result = [f"{prefix}while {cond_s}:"]
        for bl in body_lines:
            result.append(f"    {prefix}{bl}" if not bl.startswith("    " * (indent + 1)) else bl)
        return "\n".join(result)
    if isinstance(stmt, AxIfBlock):
        return _transpile_if_statement(stmt, name_map, indent)
    return None


def _transpile_if_statement(node: AxIfBlock, name_map: dict[int, str], indent: int = 0) -> str:
    prefix = "    " * indent
    cond_s = _transpile_expr(node.cond, name_map)
    then_lines = _transpile_block(node.then_body, name_map, indent + 1)
    result = [f"{prefix}if {cond_s}:"]
    for bl in then_lines:
        result.append(f"    {prefix}{bl}" if not bl.startswith("    " * (indent + 1)) else bl)
    if node.else_body:
        result.append(f"{prefix}else:")
        else_lines = _transpile_block(node.else_body, name_map, indent + 1)
        for bl in else_lines:
            result.append(f"    {prefix}{bl}" if not bl.startswith("    " * (indent + 1)) else bl)
    return "\n".join(result)


def _transpile_return_expr(expr: object, name_map: dict[int, str], indent: int = 0) -> list[str]:
    """Transpile return expression, handling special forms that need multi-line output."""
    prefix = "    " * indent
    # For loops/if/while as return expr, just transpile as statement (no return keyword needed for side-effect constructs)
    if isinstance(expr, (AxForLoop, AxWhileLoop)):
        line = _transpile_statement(expr, name_map, indent)
        return [line] if line else []
    if isinstance(expr, AxIfBlock):
        line = _transpile_if_statement(expr, name_map, indent)
        return [line] if line else []
    if isinstance(expr, AxReturn):
        val = _transpile_expr(expr.value, name_map)
        return [f"{prefix}return {val}"]
    ret = _transpile_expr(expr, name_map)
    return [f"{prefix}return {ret}"]


def _transpile_expr(expr: object, name_map: dict[int, str]) -> str:
    """Transpile an expression to Python source."""
    if isinstance(expr, AxLiteral):
        if expr.kind == "str":
            return repr(expr.value)
        # Convert true/false/null to Python literals
        _py = {"true": "True", "false": "False", "null": "None"}
        return _py.get(expr.value, expr.value)

    if isinstance(expr, AxRef):
        return name_map.get(expr.index, f"a{expr.index}")

    if isinstance(expr, AxVar):
        if expr.name == "null":
            return "None"
        return expr.name

    if isinstance(expr, AxOntCall):
        return _transpile_ont_call(expr, name_map)

    if isinstance(expr, AxFnCall):
        args = ", ".join(_transpile_expr(a, name_map) for a in expr.args)
        return f"{expr.ref}({args})"

    if isinstance(expr, AxBinOp):
        # Detect `expr == false` pattern → `not expr`
        if (expr.op == "==" and isinstance(expr.right, AxLiteral)
                and expr.right.value == "false"):
            left = _transpile_expr(expr.left, name_map)
            return f"not {left}"
        if (expr.op == "!=" and isinstance(expr.right, AxLiteral)
                and expr.right.value == "false"):
            return _transpile_expr(expr.left, name_map)
        if (expr.op == "==" and isinstance(expr.right, AxLiteral)
                and expr.right.value == "true"):
            return _transpile_expr(expr.left, name_map)
        left = _transpile_expr(expr.left, name_map)
        right = _transpile_expr(expr.right, name_map)
        # Add parens for nested binary ops to preserve semantics
        if isinstance(expr.left, (AxBinOp, AxTernary)):
            left = f"({left})"
        if isinstance(expr.right, (AxBinOp, AxTernary)):
            right = f"({right})"
        return f"{left} {expr.op} {right}"

    if isinstance(expr, AxTernary):
        cond = _transpile_expr(expr.cond, name_map)
        then = _transpile_expr(expr.then_expr, name_map)
        else_ = _transpile_expr(expr.else_expr, name_map)
        return f"({then} if {cond} else {else_})"

    if isinstance(expr, AxStructNew):
        ref_name = expr.ref[0].upper() + expr.ref[1:] if expr.ref else expr.ref
        args = ", ".join(_transpile_expr(a, name_map) for a in expr.args)
        return f"{ref_name}({args})"

    if isinstance(expr, AxFieldAccess):
        obj = _transpile_expr(expr.obj, name_map)
        return f"{obj}.{expr.field}"

    if isinstance(expr, AxIndex):
        obj = _transpile_expr(expr.obj, name_map)
        idx = _transpile_expr(expr.index, name_map)
        return f"{obj}[{idx}]"

    if isinstance(expr, AxListLiteral):
        elems = ", ".join(_transpile_expr(e, name_map) for e in expr.elements)
        return f"[{elems}]"

    if isinstance(expr, AxDictLiteral):
        pairs = ", ".join(
            f"{_transpile_expr(k, name_map)}: {_transpile_expr(v, name_map)}"
            for k, v in expr.pairs
        )
        return "{" + pairs + "}"

    if isinstance(expr, AxMatch):
        # For inline use, generate nested ternary
        # match expr: case p1: b1, case p2: b2, _: default
        e = _transpile_expr(expr.expr, name_map)
        result = ""
        for pat, body in reversed(expr.arms):
            b = _transpile_expr(body, name_map)
            if isinstance(pat, AxVar) and pat.name == "_":
                result = b
            else:
                p = _transpile_expr(pat, name_map)
                if result:
                    result = f"({b} if {e} == {p} else {result})"
                else:
                    result = b
        return result or "None"

    if isinstance(expr, AxTryExpr):
        try_s = _transpile_expr(expr.try_expr, name_map)
        catch_s = _transpile_expr(expr.catch_expr, name_map)
        # Wrap in a lambda-based try/except for inline expression use
        return f"(lambda: ({try_s}))()"

    if isinstance(expr, AxPipe):
        val = _transpile_expr(expr.value, name_map)
        fn = _transpile_expr(expr.fn, name_map)
        return f"{fn}({val})"

    if isinstance(expr, AxReturn):
        val = _transpile_expr(expr.value, name_map)
        return f"return {val}"

    if isinstance(expr, AxLambda):
        params = ", ".join(f"a{i}" for i in range(expr.param_count))
        lambda_name_map = dict(name_map)
        for i in range(expr.param_count):
            lambda_name_map[i] = f"a{i}"
        if isinstance(expr.body, AxBlock):
            if not expr.body.statements and expr.body.return_expr is not None:
                body = _transpile_expr(expr.body.return_expr, lambda_name_map)
                return f"lambda {params}: {body}"
            else:
                body_lines = _transpile_block(expr.body, lambda_name_map)
                if len(body_lines) == 1:
                    return f"lambda {params}: {body_lines[0]}"
                inner = "; ".join(body_lines)
                return f"lambda {params}: ({inner})"
        body = _transpile_expr(expr.body, lambda_name_map)
        return f"lambda {params}: {body}"

    if isinstance(expr, AxForLoop):
        return f"[... for {expr.var} in {_transpile_expr(expr.iter_expr, name_map)}]"

    if isinstance(expr, AxIfBlock):
        cond = _transpile_expr(expr.cond, name_map)
        then = _transpile_expr(expr.then_body.return_expr, name_map) if expr.then_body else "None"
        if expr.else_body:
            else_ = _transpile_expr(expr.else_body.return_expr, name_map)
            return f"({then} if {cond} else {else_})"
        return f"({then} if {cond} else None)"

    if isinstance(expr, AxAssign):
        val = _transpile_expr(expr.value, name_map)
        return f"{expr.name} = {val}"

    if isinstance(expr, AxBlock):
        if not expr.statements and expr.return_expr is not None:
            return _transpile_expr(expr.return_expr, name_map)
        lines = []
        for stmt in expr.statements:
            lines.append(_transpile_expr(stmt, name_map))
        if expr.return_expr is not None:
            lines.append(_transpile_expr(expr.return_expr, name_map))
        return "; ".join(lines) if lines else "None"

    if expr is None:
        return "None"

    return f"<unknown:{type(expr).__name__}>"


def _transpile_ont_call(call: AxOntCall, name_map: dict[int, str]) -> str:
    """Transpile an ontology call to its Python equivalent via ont_runtime."""
    from .ont_runtime import ont_to_python
    args = [_transpile_expr(a, name_map) for a in call.args]
    return ont_to_python(call.path, args)
