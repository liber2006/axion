"""Type checker for Axion – walks the AST after parsing and reports type errors."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .ast_nodes import (
    AxModule, AxFnDef, AxBlock, AxLiteral, AxRef, AxOntCall,
    AxFnCall, AxBinOp, AxTernary, AxAssign, AxVar,
    AxImport, AxStructDef, AxStructNew, AxFieldAccess, AxIndex,
    AxListLiteral, AxDictLiteral, AxForLoop, AxWhileLoop, AxMatch,
    AxIfBlock, AxTryExpr, AxPipe, AxReturn, AxLambda,
    SpecModule,
)


# ── Result types ─────────────────────────────────────────

@dataclass
class TypeError:
    ref: str           # function ref where error occurs
    line: int          # approximate line (or 0 if unknown)
    message: str
    severity: str      # "error" or "warning"

@dataclass
class TypeCheckResult:
    errors: list[TypeError] = field(default_factory=list)
    warnings: list[TypeError] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0

    def summary(self) -> str:
        lines = []
        for e in self.errors:
            lines.append(f"ERROR [{e.ref}]: {e.message}")
        for w in self.warnings:
            lines.append(f"WARNING [{w.ref}]: {w.message}")
        if not lines:
            lines.append("Type check passed: no errors.")
        return "\n".join(lines)


# ── Ontology type table ──────────────────────────────────

ONT_RETURN_TYPES = {
    "io.print": "v", "io.read": "s",
    "str.fmt": "s", "str.cat": "s", "str.len": "i",
    "str.upper": "s", "str.lower": "s", "str.split": "L",
    "str.join": "s", "str.contains": "b", "str.starts": "b",
    "str.ends": "b", "str.trim": "s", "str.replace": "s",
    "math.add": "i", "math.sub": "i", "math.mul": "i",
    "math.div": "i", "math.mod": "i", "math.pow": "f",
    "math.sqrt": "f", "math.abs": "i", "math.min": "i",
    "math.max": "i", "math.round": "f", "math.floor": "i",
    "math.ceil": "i",
    "list.len": "i", "list.map": "L", "list.filter": "L",
    "list.reduce": "any", "list.find": "any", "list.findx": "i",
    "list.sort": "L", "list.sortby": "L", "list.rev": "L",
    "list.push": "L", "list.slice": "L", "list.contains": "b",
    "list.every": "b", "list.some": "b", "list.get": "any",
    "list.head": "any", "list.last": "any", "list.join": "s",
    "list.range": "L", "list.count": "i",
    "dict.get": "any", "dict.set": "J", "dict.del": "J",
    "dict.keys": "L", "dict.vals": "L", "dict.items": "L",
    "dict.has": "b", "dict.merge": "J", "dict.len": "i",
    "conv.itoa": "s", "conv.atoi": "i", "conv.ftoa": "s",
    "conv.atof": "f", "conv.json_enc": "s", "conv.json_dec": "any",
    "fs.read": "s", "fs.write": "v", "fs.exists": "b",
    "http.ok": "J", "http.err": "J", "http.notfound": "J",
    "http.created": "J", "http.get": "J", "http.post": "J",
    "time.now": "f", "time.fmt": "s", "time.sleep": "v",
    "hash.sha256": "s", "hash.uuid": "s",
    "err.new": "any", "err.msg": "s",
    "validate.email": "b", "validate.nonempty": "b",
    "re.match": "b", "re.find": "L", "re.replace": "s", "re.split": "L",
    "log.info": "v", "log.warn": "v", "log.error": "v",
    "env.get": "s", "env.args": "L",
    "db.find": "J", "db.findall": "L", "db.insert": "J",
    "db.update": "J", "db.delete": "v", "db.count": "i",
}

# Minimum arg counts for known ontology calls
ONT_MIN_ARGS = {
    "io.print": 1,
    "str.fmt": 1,
    "math.add": 2, "math.sub": 2, "math.mul": 2, "math.div": 2, "math.mod": 2,
    "math.pow": 2, "math.sqrt": 1, "math.abs": 1, "math.min": 2, "math.max": 2,
    "math.round": 1, "math.floor": 1, "math.ceil": 1,
}

# Comparison and logical operators
_COMPARISON_OPS = frozenset({"==", "!=", "<", ">", "<=", ">=", "&&", "||"})
_MATH_OPS = frozenset({"+", "-", "*", "/", "%"})


# ── Type compatibility ───────────────────────────────────

_TYPE_ALIASES = {
    "s": "str", "str": "str", "string": "str",
    "i": "int", "int": "int", "i64": "int", "i32": "int",
    "f": "float", "float": "float", "f64": "float", "f32": "float",
    "b": "bool", "bool": "bool",
    "v": "void", "void": "void", "none": "void", "None": "void",
    "J": "dict", "dict": "dict", "json": "dict",
    "L": "list", "list": "list",
}

def _normalize(t: str) -> str:
    return _TYPE_ALIASES.get(t, _TYPE_ALIASES.get(t.lower(), t))

def _types_compatible(declared: str, actual: str) -> bool:
    """Check if actual type is compatible with declared type."""
    d, a = _normalize(declared), _normalize(actual)
    if d == a:
        return True
    if "any" in (d, a):
        return True
    # numeric promotion
    if {d, a} <= {"int", "float"}:
        return True
    return False


# ── Type inference ───────────────────────────────────────

def _infer_type(expr, env: dict[str, str], fn_table: dict[str, AxFnDef]) -> str:
    """Infer the type of an expression given an environment."""
    if expr is None:
        return "v"

    if isinstance(expr, AxLiteral):
        if expr.kind == "num":
            return "f" if "." in expr.value else "i"
        if expr.kind == "str":
            return "s"
        if expr.kind == "bool":
            return "b"
        return "any"

    if isinstance(expr, AxRef):
        return env.get(f"a{expr.index}", "any")

    if isinstance(expr, AxVar):
        return env.get(expr.name, "any")

    if isinstance(expr, AxBinOp):
        if expr.op in _COMPARISON_OPS:
            return "b"
        if expr.op in _MATH_OPS:
            lt = _infer_type(expr.left, env, fn_table)
            rt = _infer_type(expr.right, env, fn_table)
            # string concat
            if expr.op == "+" and (lt == "s" or rt == "s"):
                return "s"
            # promote to float if either is float
            if lt == "f" or rt == "f":
                return "f"
            return "i"
        return "any"

    if isinstance(expr, AxFnCall):
        fn = fn_table.get(expr.ref)
        if fn:
            return fn.return_type
        return "any"

    if isinstance(expr, AxOntCall):
        return ONT_RETURN_TYPES.get(expr.path, "any")

    if isinstance(expr, AxTernary):
        return _infer_type(expr.then_expr, env, fn_table)

    if isinstance(expr, AxListLiteral):
        return "L"

    if isinstance(expr, AxDictLiteral):
        return "J"

    if isinstance(expr, AxIfBlock):
        return _infer_type(expr.then_body, env, fn_table)

    if isinstance(expr, AxForLoop):
        return "v"

    if isinstance(expr, AxWhileLoop):
        return "v"

    if isinstance(expr, AxLambda):
        return "any"

    if isinstance(expr, AxBlock):
        return _infer_type(expr.return_expr, env, fn_table)

    if isinstance(expr, AxAssign):
        return _infer_type(expr.value, env, fn_table)

    if isinstance(expr, AxReturn):
        return _infer_type(expr.value, env, fn_table)

    if isinstance(expr, AxPipe):
        return _infer_type(expr.fn, env, fn_table)

    if isinstance(expr, AxTryExpr):
        return _infer_type(expr.try_expr, env, fn_table)

    if isinstance(expr, AxIndex):
        return "any"

    if isinstance(expr, AxFieldAccess):
        return "any"

    if isinstance(expr, AxStructNew):
        return "J"

    if isinstance(expr, AxMatch):
        if expr.arms:
            return _infer_type(expr.arms[0][1], env, fn_table)
        return "any"

    return "any"


# ── Main checker ─────────────────────────────────────────

def type_check(ax: AxModule, spec: Optional[SpecModule] = None) -> TypeCheckResult:
    """Type-check an Axion module."""
    result = TypeCheckResult()
    fn_table = ax.functions

    # Check 5: Duplicate function refs (already dict so no dupes in parsed form,
    # but we note this is structurally prevented by the parser)

    for ref, fn in fn_table.items():
        _check_function(ref, fn, fn_table, result)

    # Check 8: Spec contract validation
    if spec:
        _check_spec(ax, spec, result)

    return result


def _check_function(ref: str, fn: AxFnDef, fn_table: dict[str, AxFnDef],
                    result: TypeCheckResult):
    """Check a single function definition."""
    # Build initial environment from parameters
    env: dict[str, str] = {}
    for i, pt in enumerate(fn.param_types):
        env[f"a{i}"] = pt

    assigned: set[str] = set()  # variables that have been assigned
    read: set[str] = set()      # variables that have been read

    # Walk the body
    if fn.body:
        _walk_block(ref, fn.body, env, assigned, read, fn, fn_table, result)

    # Check 6: Unused variables (warning)
    for v in assigned:
        if v not in read:
            result.warnings.append(TypeError(ref, 0, f"Variable '{v}' assigned but never used", "warning"))

    # Check 3: Return type consistency
    if fn.body and fn.body.return_expr is not None:
        actual = _infer_type(fn.body.return_expr, env, fn_table)
        if not _types_compatible(fn.return_type, actual):
            result.warnings.append(TypeError(ref, 0,
                f"Function returns '{actual}' but declared as '{fn.return_type}'", "warning"))


def _walk_block(ref: str, block, env: dict, assigned: set, read: set,
                fn: AxFnDef, fn_table: dict, result: TypeCheckResult):
    """Walk a block, checking statements and collecting env info."""
    if isinstance(block, AxBlock):
        found_return = False
        for i, stmt in enumerate(block.statements):
            if found_return:
                result.warnings.append(TypeError(ref, 0,
                    "Dead code after return statement", "warning"))
                break
            if isinstance(stmt, AxReturn):
                found_return = True
            _walk_expr(ref, stmt, env, assigned, read, fn, fn_table, result)
        if block.return_expr is not None:
            if found_return:
                result.warnings.append(TypeError(ref, 0,
                    "Dead code after return statement", "warning"))
            else:
                _walk_expr(ref, block.return_expr, env, assigned, read, fn, fn_table, result)
    else:
        _walk_expr(ref, block, env, assigned, read, fn, fn_table, result)


def _walk_expr(ref: str, expr, env: dict, assigned: set, read: set,
               fn: AxFnDef, fn_table: dict, result: TypeCheckResult):
    """Recursively walk an expression, performing checks."""
    if expr is None:
        return

    if isinstance(expr, AxVar):
        # Check 2: Variable defined before use
        # Skip language builtins/keywords
        if expr.name in ("null", "true", "false", "nil", "_"):
            return
        if expr.name not in env:
            result.errors.append(TypeError(ref, 0,
                f"Variable '{expr.name}' used before assignment", "error"))
        else:
            read.add(expr.name)
        return

    if isinstance(expr, AxRef):
        # Params are always defined
        if expr.index >= len(fn.param_types):
            result.errors.append(TypeError(ref, 0,
                f"Parameter 'a{expr.index}' out of range (function has {len(fn.param_types)} params)", "error"))
        return

    if isinstance(expr, AxLiteral):
        return

    if isinstance(expr, AxAssign):
        _walk_expr(ref, expr.value, env, assigned, read, fn, fn_table, result)
        inferred = _infer_type(expr.value, env, fn_table)
        env[expr.name] = inferred
        assigned.add(expr.name)
        return

    if isinstance(expr, AxBinOp):
        _walk_expr(ref, expr.left, env, assigned, read, fn, fn_table, result)
        _walk_expr(ref, expr.right, env, assigned, read, fn, fn_table, result)
        return

    if isinstance(expr, AxFnCall):
        # Check 1: Parameter count
        target = fn_table.get(expr.ref)
        if target:
            expected = len(target.param_types)
            actual = len(expr.args)
            if expected != actual:
                result.errors.append(TypeError(ref, 0,
                    f"Function @{expr.ref} expects {expected} args, got {actual}", "error"))
        for arg in expr.args:
            _walk_expr(ref, arg, env, assigned, read, fn, fn_table, result)
        return

    if isinstance(expr, AxOntCall):
        # Check 4: Ontology call argument count
        if expr.path in ONT_MIN_ARGS:
            minimum = ONT_MIN_ARGS[expr.path]
            if len(expr.args) < minimum:
                result.errors.append(TypeError(ref, 0,
                    f"O.{expr.path} expects at least {minimum} args, got {len(expr.args)}", "error"))
        for arg in expr.args:
            _walk_expr(ref, arg, env, assigned, read, fn, fn_table, result)
        return

    if isinstance(expr, AxTernary):
        _walk_expr(ref, expr.cond, env, assigned, read, fn, fn_table, result)
        _walk_expr(ref, expr.then_expr, env, assigned, read, fn, fn_table, result)
        _walk_expr(ref, expr.else_expr, env, assigned, read, fn, fn_table, result)
        return

    if isinstance(expr, AxReturn):
        _walk_expr(ref, expr.value, env, assigned, read, fn, fn_table, result)
        return

    if isinstance(expr, AxIfBlock):
        _walk_expr(ref, expr.cond, env, assigned, read, fn, fn_table, result)
        if expr.then_body:
            _walk_block(ref, expr.then_body, env, assigned, read, fn, fn_table, result)
        if expr.else_body:
            _walk_block(ref, expr.else_body, env, assigned, read, fn, fn_table, result)
        return

    if isinstance(expr, AxForLoop):
        _walk_expr(ref, expr.iter_expr, env, assigned, read, fn, fn_table, result)
        # Loop var is defined inside the loop
        env[expr.var] = "any"
        assigned.add(expr.var)
        read.add(expr.var)  # loop var is implicitly used
        if expr.body:
            _walk_block(ref, expr.body, env, assigned, read, fn, fn_table, result)
        return

    if isinstance(expr, AxWhileLoop):
        _walk_expr(ref, expr.cond, env, assigned, read, fn, fn_table, result)
        if expr.body:
            _walk_block(ref, expr.body, env, assigned, read, fn, fn_table, result)
        return

    if isinstance(expr, AxMatch):
        _walk_expr(ref, expr.expr, env, assigned, read, fn, fn_table, result)
        for pattern, body in expr.arms:
            _walk_expr(ref, pattern, env, assigned, read, fn, fn_table, result)
            _walk_expr(ref, body, env, assigned, read, fn, fn_table, result)
        return

    if isinstance(expr, AxListLiteral):
        for el in expr.elements:
            _walk_expr(ref, el, env, assigned, read, fn, fn_table, result)
        return

    if isinstance(expr, AxDictLiteral):
        for k, v in expr.pairs:
            _walk_expr(ref, k, env, assigned, read, fn, fn_table, result)
            _walk_expr(ref, v, env, assigned, read, fn, fn_table, result)
        return

    if isinstance(expr, AxPipe):
        _walk_expr(ref, expr.value, env, assigned, read, fn, fn_table, result)
        _walk_expr(ref, expr.fn, env, assigned, read, fn, fn_table, result)
        return

    if isinstance(expr, AxTryExpr):
        _walk_expr(ref, expr.try_expr, env, assigned, read, fn, fn_table, result)
        _walk_expr(ref, expr.catch_expr, env, assigned, read, fn, fn_table, result)
        return

    if isinstance(expr, AxIndex):
        _walk_expr(ref, expr.obj, env, assigned, read, fn, fn_table, result)
        _walk_expr(ref, expr.index, env, assigned, read, fn, fn_table, result)
        return

    if isinstance(expr, AxFieldAccess):
        _walk_expr(ref, expr.obj, env, assigned, read, fn, fn_table, result)
        return

    if isinstance(expr, AxStructNew):
        for arg in expr.args:
            _walk_expr(ref, arg, env, assigned, read, fn, fn_table, result)
        return

    if isinstance(expr, AxLambda):
        # Lambda has its own scope; we don't deeply check it
        return

    if isinstance(expr, AxBlock):
        _walk_block(ref, expr, env, assigned, read, fn, fn_table, result)
        return


# ── Spec validation ──────────────────────────────────────

def _check_spec(ax: AxModule, spec: SpecModule, result: TypeCheckResult):
    """Validate ax functions against spec contracts."""
    for ref, spec_fn in spec.functions.items():
        ax_fn = ax.functions.get(ref)
        if ax_fn is None:
            result.errors.append(TypeError(ref, 0,
                f"Spec declares @{ref} but it is not defined in .ax", "error"))
            continue

        # Parameter count
        if len(ax_fn.param_types) != len(spec_fn.params):
            result.errors.append(TypeError(ref, 0,
                f"Spec expects {len(spec_fn.params)} params, .ax has {len(ax_fn.param_types)}", "error"))

        # Parameter types
        for i, sp in enumerate(spec_fn.params):
            if i < len(ax_fn.param_types):
                if not _types_compatible(ax_fn.param_types[i], sp.type):
                    result.errors.append(TypeError(ref, 0,
                        f"Param {i} type mismatch: spec says '{sp.type}', .ax has '{ax_fn.param_types[i]}'", "error"))

        # Return type
        if not _types_compatible(ax_fn.return_type, spec_fn.return_type):
            result.warnings.append(TypeError(ref, 0,
                f"Return type mismatch: spec says '{spec_fn.return_type}', .ax has '{ax_fn.return_type}'", "warning"))
