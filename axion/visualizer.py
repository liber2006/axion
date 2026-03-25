"""Mermaid.js diagram generation from Axion .ax code."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from .ast_nodes import (
    AxModule, AxFnDef, AxBlock, AxLiteral, AxRef, AxOntCall,
    AxFnCall, AxBinOp, AxTernary, AxAssign, AxVar, AxStructDef,
    AxStructNew, AxFieldAccess, AxIndex, AxListLiteral, AxDictLiteral,
    AxForLoop, AxWhileLoop, AxMatch, AxIfBlock, AxTryExpr, AxPipe,
    AxReturn, AxLambda, SpecModule, expand_type,
)


# ── Ontology category display names ─────────────────────

_ONT_ICONS = {
    "io": "I/O",
    "str": "String",
    "math": "Math",
    "list": "List",
    "dict": "Dict",
    "conv": "Conv",
    "fs": "File",
    "http": "HTTP",
    "time": "Time",
    "err": "Error",
    "re": "Regex",
    "hash": "Hash",
    "env": "Env",
    "validate": "Validate",
    "log": "Log",
    "db": "DB",
}

_ONT_EMOJI = {
    "io": "\\U+1F50C",
    "str": "\\U+1F4DD",
    "math": "\\U+1F522",
    "list": "\\U+1F4CB",
    "dict": "\\U+1F4D6",
    "conv": "\\U+1F504",
    "fs": "\\U+1F4C1",
    "http": "\\U+1F310",
    "time": "\\U+23F0",
    "err": "\\U+26A0",
    "re": "\\U+1F50D",
    "hash": "\\U+1F511",
    "env": "\\U+2699",
    "validate": "\\U+2705",
    "log": "\\U+1F4AC",
    "db": "\\U+1F4BE",
}


# ── AST walking helpers ──────────────────────────────────

def _walk_expr(node, visitor):
    """Recursively walk an AST expression, calling visitor(node) on each."""
    if node is None:
        return
    visitor(node)
    if isinstance(node, AxOntCall):
        for arg in node.args:
            _walk_expr(arg, visitor)
    elif isinstance(node, AxFnCall):
        for arg in node.args:
            _walk_expr(arg, visitor)
    elif isinstance(node, AxBinOp):
        _walk_expr(node.left, visitor)
        _walk_expr(node.right, visitor)
    elif isinstance(node, AxTernary):
        _walk_expr(node.cond, visitor)
        _walk_expr(node.then_expr, visitor)
        _walk_expr(node.else_expr, visitor)
    elif isinstance(node, AxAssign):
        _walk_expr(node.value, visitor)
    elif isinstance(node, AxBlock):
        for stmt in node.statements:
            _walk_expr(stmt, visitor)
        _walk_expr(node.return_expr, visitor)
    elif isinstance(node, AxStructNew):
        for arg in node.args:
            _walk_expr(arg, visitor)
    elif isinstance(node, AxFieldAccess):
        _walk_expr(node.obj, visitor)
    elif isinstance(node, AxIndex):
        _walk_expr(node.obj, visitor)
        _walk_expr(node.index, visitor)
    elif isinstance(node, AxListLiteral):
        for el in node.elements:
            _walk_expr(el, visitor)
    elif isinstance(node, AxDictLiteral):
        for k, v in node.pairs:
            _walk_expr(k, visitor)
            _walk_expr(v, visitor)
    elif isinstance(node, AxForLoop):
        _walk_expr(node.iter_expr, visitor)
        _walk_expr(node.body, visitor)
    elif isinstance(node, AxWhileLoop):
        _walk_expr(node.cond, visitor)
        _walk_expr(node.body, visitor)
    elif isinstance(node, AxMatch):
        _walk_expr(node.expr, visitor)
        for pat, body in node.arms:
            _walk_expr(pat, visitor)
            _walk_expr(body, visitor)
    elif isinstance(node, AxIfBlock):
        _walk_expr(node.cond, visitor)
        _walk_expr(node.then_body, visitor)
        _walk_expr(node.else_body, visitor)
    elif isinstance(node, AxTryExpr):
        _walk_expr(node.try_expr, visitor)
        _walk_expr(node.catch_expr, visitor)
    elif isinstance(node, AxPipe):
        _walk_expr(node.value, visitor)
        _walk_expr(node.fn, visitor)
    elif isinstance(node, AxReturn):
        _walk_expr(node.value, visitor)
    elif isinstance(node, AxLambda):
        _walk_expr(node.body, visitor)


def _collect_calls(fn_def: AxFnDef) -> tuple[set[str], set[str]]:
    """Return (fn_calls, ont_calls) for a function definition."""
    fn_calls: set[str] = set()
    ont_calls: set[str] = set()

    def visitor(node):
        if isinstance(node, AxFnCall):
            fn_calls.add(node.ref)
        elif isinstance(node, AxOntCall):
            ont_calls.add(node.path)

    _walk_expr(fn_def.body, visitor)
    return fn_calls, ont_calls


def _collect_flow(fn_def: AxFnDef) -> list:
    """Collect flow nodes: assigns, ternaries, ont calls, fn calls, for flow diagram."""
    nodes = []
    counter = [0]

    def _id():
        counter[0] += 1
        return counter[0]

    def visitor(node):
        if isinstance(node, AxAssign):
            nodes.append(("assign", node.name, node, _id()))
        elif isinstance(node, AxTernary):
            nodes.append(("decision", None, node, _id()))
        elif isinstance(node, AxOntCall):
            nodes.append(("ont", node.path, node, _id()))
        elif isinstance(node, AxFnCall):
            nodes.append(("fn", node.ref, node, _id()))

    _walk_expr(fn_def.body, visitor)
    return nodes


# ── Mermaid escape ───────────────────────────────────────

def _esc(s: str) -> str:
    """Escape a string for use in Mermaid labels."""
    return s.replace('"', '#quot;').replace('<', '&lt;').replace('>', '&gt;')


# ── Spec helpers ─────────────────────────────────────────

def _fn_label(ref: str, spec=None) -> str:
    """Get a human-readable label for a function from spec."""
    if spec and ref in spec.functions:
        sf = spec.functions[ref]
        name = sf.name.replace("_", " ").title()
        return name
    return ref.replace("_", " ").title()


def _fn_desc(ref: str, spec=None) -> str:
    """Get description for a function from spec."""
    if spec and ref in spec.functions:
        return spec.functions[ref].description
    return ""


def _fn_sig(ref: str, spec=None) -> str:
    """Get short signature like (user_id, code) -> dict"""
    if spec and ref in spec.functions:
        sf = spec.functions[ref]
        params = ", ".join(p.name for p in sf.params)
        return f"({params}) → {sf.return_type}"
    return ""


# ── View: Call Graph ─────────────────────────────────────

def visualize_calls(ax: AxModule, spec=None) -> str:
    """Generate call graph with spec-enriched labels."""
    lines = ["graph TD"]
    ont_categories_used: dict[str, set[str]] = {}

    # Declare all function nodes with readable names and descriptions
    for ref in ax.functions:
        label = _fn_label(ref, spec)
        desc = _fn_desc(ref, spec)
        sig = _fn_sig(ref, spec)
        if desc:
            # Truncate long descriptions
            short_desc = desc[:60] + "..." if len(desc) > 60 else desc
            if sig:
                lines.append(f'    {ref}["{_esc(label)}\\n<small>{_esc(sig)}</small>\\n<small><i>{_esc(short_desc)}</i></small>"]')
            else:
                lines.append(f'    {ref}["{_esc(label)}\\n<small><i>{_esc(short_desc)}</i></small>"]')
        elif sig:
            lines.append(f'    {ref}["{_esc(label)}\\n<small>{_esc(sig)}</small>"]')
        else:
            lines.append(f'    {ref}["{_esc(label)}"]')

    # Add edges
    for ref, fn_def in ax.functions.items():
        fn_calls, ont_calls = _collect_calls(fn_def)
        for target in sorted(fn_calls):
            # Only draw edges to functions defined in this module
            if target in ax.functions:
                lines.append(f"    {ref} --> {target}")
            else:
                # External call — show with dotted line
                ext_label = target.replace("_", " ").title()
                lines.append(f'    {ref} -.->|"calls"| ext_{target}["{_esc(ext_label)}"]')
        for ont_path in sorted(ont_calls):
            cat = ont_path.split(".")[0]
            if cat not in ont_categories_used:
                ont_categories_used[cat] = set()
            ont_categories_used[cat].add(ref)

    # Add ontology category nodes with icons
    for cat in sorted(ont_categories_used):
        label = _ONT_ICONS.get(cat, cat.title())
        node_id = f"ONT_{cat}"
        lines.append(f'    {node_id}[("{label}")]')
        for caller in sorted(ont_categories_used[cat]):
            fn_def = ax.functions[caller]
            _, ont_calls = _collect_calls(fn_def)
            cat_calls = sorted(c for c in ont_calls if c.startswith(cat + "."))
            # Show readable names instead of O.x.y
            readable = ", ".join(c.split(".")[1] for c in cat_calls)
            lines.append(f'    {caller} -->|"{_esc(readable)}"| {node_id}')

    # Style
    lines.append("")
    lines.append("    classDef ont fill:#2d5a27,stroke:#4a9,color:#fff")
    lines.append("    classDef ext fill:#5a2d27,stroke:#a94,color:#fff")
    for cat in ont_categories_used:
        lines.append(f"    class ONT_{cat} ont")
    # Style external calls
    for ref, fn_def in ax.functions.items():
        fn_calls, _ = _collect_calls(fn_def)
        for target in sorted(fn_calls):
            if target not in ax.functions:
                lines.append(f"    class ext_{target} ext")

    return "\n".join(lines)


# ── View: Modules ────────────────────────────────────────

def visualize_modules(project_dir: str) -> str:
    """Generate module dependency graph from a project directory."""
    from .ax_parser import parse_ax
    from .spec_parser import parse_spec

    ax_files: dict[str, AxModule] = {}
    spec_files: dict[str, SpecModule] = {}
    project_path = Path(project_dir)

    # Find all .ax files
    for ax_path in sorted(project_path.rglob("*.ax")):
        source = ax_path.read_text(encoding="utf-8")
        module_name = ax_path.stem
        try:
            ax_files[module_name] = parse_ax(source)
        except Exception:
            continue

    # Try to find specs
    for spec_path in sorted(project_path.parent.rglob("*.spec")):
        try:
            spec_files[spec_path.stem] = parse_spec(spec_path.read_text(encoding="utf-8"))
        except Exception:
            continue

    lines = ["graph LR"]

    # Declare module nodes with function counts and descriptions
    for mod_name, ax in ax_files.items():
        fn_count = len(ax.functions)
        spec = spec_files.get(mod_name)
        if spec and spec.name:
            label = spec.name.replace("_", " ").title()
        else:
            label = mod_name.replace("_", " ").title()
        fn_names = ", ".join(list(ax.functions.keys())[:4])
        if len(ax.functions) > 4:
            fn_names += f" +{len(ax.functions)-4} more"
        lines.append(f'    {mod_name}["{_esc(label)}\\n<small>{fn_count} functions</small>\\n<small>{_esc(fn_names)}</small>"]')

    # Add dependency edges
    for mod_name, ax in ax_files.items():
        for imp in ax.imports:
            lines.append(f"    {mod_name} --> {imp.module}")

    if len(ax_files) <= 1:
        lines.append("    %% No inter-module dependencies found")

    return "\n".join(lines)


# ── View: Data Flow ──────────────────────────────────────

def visualize_flow(ax: AxModule, fn_ref: str, spec=None) -> str:
    """Generate data flow diagram for a specific function."""
    if fn_ref not in ax.functions:
        return f"flowchart LR\n    ERR[\"Function @{fn_ref} not found\"]"

    fn_def = ax.functions[fn_ref]
    lines = ["flowchart LR"]
    node_id = [0]

    def _nid(prefix="n"):
        node_id[0] += 1
        return f"{prefix}{node_id[0]}"

    # Add parameter nodes
    param_ids = []
    for i, pt in enumerate(fn_def.param_types):
        nid = _nid("p")
        type_label = expand_type(pt)
        lines.append(f'    {nid}["param a{i}: {type_label}"]')
        param_ids.append(nid)

    # Walk the body to build flow
    prev_ids = list(param_ids) if param_ids else []

    def _process_block(block: AxBlock, incoming: list[str]) -> list[str]:
        current = list(incoming)

        for stmt in block.statements:
            current = _process_node(stmt, current)
        current = _process_node(block.return_expr, current)
        return current

    def _process_node(node, incoming: list[str]) -> list[str]:
        if node is None:
            return incoming

        if isinstance(node, AxAssign):
            val_ids = _process_node(node.value, incoming)
            nid = _nid("v")
            lines.append(f'    {nid}["{_esc(node.name)}"]')
            for src in val_ids:
                lines.append(f"    {src} --> {nid}")
            return [nid]

        if isinstance(node, AxOntCall):
            nid = _nid("o")
            lines.append(f'    {nid}["O.{_esc(node.path)}"]')
            for src in incoming:
                lines.append(f"    {src} --> {nid}")
            return [nid]

        if isinstance(node, AxFnCall):
            nid = _nid("f")
            lines.append(f'    {nid}["@{_esc(node.ref)}"]')
            for src in incoming:
                lines.append(f"    {src} --> {nid}")
            return [nid]

        if isinstance(node, AxTernary):
            check_id = _nid("d")
            lines.append(f'    {check_id}{{"check"}}')
            for src in incoming:
                lines.append(f"    {src} --> {check_id}")
            then_ids = _process_node(node.then_expr, [check_id])
            else_ids = _process_node(node.else_expr, [check_id])
            # Label edges
            if then_ids and then_ids != [check_id]:
                lines.append(f"    %% yes branch -> {then_ids[0]}")
            if else_ids and else_ids != [check_id]:
                lines.append(f"    %% no branch -> {else_ids[0]}")
            return then_ids + else_ids

        if isinstance(node, AxIfBlock):
            check_id = _nid("d")
            lines.append(f'    {check_id}{{"if"}}')
            for src in incoming:
                lines.append(f"    {src} --> {check_id}")
            then_ids = _process_node(node.then_body, [check_id]) if node.then_body else [check_id]
            else_ids = _process_node(node.else_body, [check_id]) if node.else_body else [check_id]
            return then_ids + else_ids

        if isinstance(node, AxBlock):
            return _process_block(node, incoming)

        if isinstance(node, AxPipe):
            left_ids = _process_node(node.value, incoming)
            return _process_node(node.fn, left_ids)

        if isinstance(node, AxVar):
            nid = _nid("r")
            lines.append(f'    {nid}["{_esc(node.name)}"]')
            for src in incoming:
                lines.append(f"    {src} --> {nid}")
            return [nid]

        # For literals and refs, just pass through
        return incoming

    _process_node(fn_def.body, prev_ids)

    return "\n".join(lines)


# ── View: Structs ────────────────────────────────────────

def visualize_structs(ax: AxModule, spec=None) -> str:
    """Generate class/struct relationship diagram."""
    if not ax.structs:
        return "classDiagram\n    %% No structs defined"

    lines = ["classDiagram"]
    for ref, struct_def in ax.structs.items():
        lines.append(f"    class {ref} {{")
        for fname, ftype in struct_def.fields:
            lines.append(f"        {ftype} {fname}")
        lines.append("    }")

    # Check if any functions create or use structs
    for fn_ref, fn_def in ax.functions.items():
        struct_refs: set[str] = set()

        def visitor(node):
            if isinstance(node, AxStructNew):
                struct_refs.add(node.ref)
            elif isinstance(node, AxFieldAccess):
                pass  # Could track usage but harder to resolve type

        _walk_expr(fn_def.body, visitor)
        for sref in sorted(struct_refs):
            if sref in ax.structs:
                lines.append(f"    {fn_ref} ..> {sref} : creates")

    return "\n".join(lines)


# ── View: Overview ───────────────────────────────────────

def visualize(ax: AxModule, spec=None, view="overview", project_dir=None, fn_ref=None) -> str:
    """Generate Mermaid diagram from AxModule."""
    if view == "calls":
        return visualize_calls(ax, spec)
    elif view == "modules":
        if project_dir is None:
            return "graph LR\n    %% No project directory specified for module view"
        return visualize_modules(project_dir)
    elif view == "flow":
        if fn_ref is None:
            return "flowchart LR\n    %% No function specified. Use --fn <ref>"
        return visualize_flow(ax, fn_ref, spec)
    elif view == "structs":
        return visualize_structs(ax, spec)
    elif view == "overview":
        parts = [visualize_calls(ax, spec)]
        if project_dir:
            parts.append("")
            parts.append(visualize_modules(project_dir))
        return "\n".join(parts)
    else:
        return f"graph TD\n    ERR[\"Unknown view: {view}\"]"


# ── HTML output ──────────────────────────────────────────

def generate_html(mermaid_code: str, title: str = "Axion Visualization") -> str:
    """Wrap Mermaid code in an HTML page with the Mermaid.js CDN for viewing in a browser."""
    return f"""<!DOCTYPE html>
<html>
<head><title>Axion - {title}</title>
<script src="https://cdn.jsdelivr.net/npm/mermaid/dist/mermaid.min.js"></script>
<style>
  body {{ font-family: system-ui; max-width: 1200px; margin: 0 auto; padding: 20px; background: #1a1a2e; color: #eee; }}
  h1 {{ color: #e94560; }}
  .mermaid {{ background: #16213e; padding: 20px; border-radius: 8px; }}
</style>
</head>
<body>
<h1>{title}</h1>
<div class="mermaid">
{mermaid_code}
</div>
<script>mermaid.initialize({{startOnLoad:true, theme:'dark'}});</script>
</body>
</html>"""
