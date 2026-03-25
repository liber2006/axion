"""Command-line interface for Axion."""
from __future__ import annotations

import argparse
import re
import sys
import textwrap
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="axion",
        description="Axion: an agent-optimized programming language with reverse compilation",
    )
    sub = parser.add_subparsers(dest="command")

    # -- transpile --
    p_trans = sub.add_parser("transpile", help="Transpile .ax to executable Python")
    p_trans.add_argument("ax_file", help="Path to .ax file")
    p_trans.add_argument("--spec", dest="spec_file", default=None, help="Path to .spec file")
    p_trans.add_argument("--ont", dest="ont_file", default=None, help="Path to .ont file")
    p_trans.add_argument("-o", dest="output", default=None, help="Output file (default: stdout)")

    # -- humanize (also aliased as "render" for backwards compat) --
    p_render = sub.add_parser("humanize", aliases=["render"], help="Reverse-compile to human-readable code")
    p_render.add_argument("ax_file", help="Path to .ax file")
    p_render.add_argument("--spec", dest="spec_file", required=True, help="Path to .spec file")
    p_render.add_argument("--ont", dest="ont_file", default=None, help="Path to .ont file")
    p_render.add_argument("--log", dest="log_file", default=None, help="Path to .log file")
    p_render.add_argument("-o", dest="output", default=None, help="Output file (default: stdout)")

    # -- validate --
    p_val = sub.add_parser("validate", help="Validate .ax against .spec")
    p_val.add_argument("ax_file", help="Path to .ax file")
    p_val.add_argument("--spec", dest="spec_file", required=True, help="Path to .spec file")

    # -- run --
    p_run = sub.add_parser("run", help="Transpile and execute immediately")
    p_run.add_argument("ax_file", help="Path to .ax file")
    p_run.add_argument("--spec", dest="spec_file", default=None, help="Path to .spec file")
    p_run.add_argument("--ont", dest="ont_file", default=None, help="Path to .ont file")

    # -- stats --
    p_stats = sub.add_parser("stats", help="Show token count comparison")
    p_stats.add_argument("ax_file", help="Path to .ax file")
    p_stats.add_argument("--spec", dest="spec_file", default=None, help="Path to .spec file")

    # -- visualize --
    p_viz = sub.add_parser("visualize", help="Generate Mermaid.js diagrams from .ax code")
    p_viz.add_argument("ax_file", help="Path to .ax file or project directory")
    p_viz.add_argument("--spec", dest="spec_file", default=None, help="Path to .spec file")
    p_viz.add_argument("--view", default="overview",
                       choices=["calls", "modules", "flow", "structs", "overview"],
                       help="Diagram view (default: overview)")
    p_viz.add_argument("--fn", dest="fn_ref", default=None, help="Function ref for flow view")
    p_viz.add_argument("-o", dest="output", default=None, help="Output file (.md or .html)")
    p_viz.add_argument("--html", action="store_true", help="Generate HTML with Mermaid.js CDN")

    # -- check (type checker) --
    p_check = sub.add_parser("check", help="Type-check .ax file")
    p_check.add_argument("ax_file", help="Path to .ax file")
    p_check.add_argument("--spec", dest="spec_file", default=None, help="Path to .spec file")
    p_check.add_argument("--strict", action="store_true", help="Show warnings too")

    # -- emit-c / compile --
    from .cli_compile import register_commands
    register_commands(sub)

    # -- codebook / compress / expand --
    from .huffman import register_huffman_commands
    register_huffman_commands(sub)

    # -- grep / refs / index --
    from .search import register_search_commands
    register_search_commands(sub)

    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 1

    try:
        if args.command == "transpile":
            return cmd_transpile(args)
        elif args.command in ("humanize", "render"):
            return cmd_render(args)
        elif args.command == "validate":
            return cmd_validate(args)
        elif args.command == "run":
            return cmd_run(args)
        elif args.command == "stats":
            return cmd_stats(args)
        elif args.command == "visualize":
            return cmd_visualize(args)
        elif args.command == "check":
            return cmd_check(args)
        elif args.command == "emit-c":
            from .cli_compile import cmd_emit_c
            return cmd_emit_c(args)
        elif args.command == "compile":
            from .cli_compile import cmd_compile
            return cmd_compile(args)
        elif args.command == "codebook":
            from .huffman import cmd_codebook
            return cmd_codebook(args)
        elif args.command == "compress":
            from .huffman import cmd_compress
            return cmd_compress(args)
        elif args.command == "expand":
            from .huffman import cmd_expand
            return cmd_expand(args)
        elif args.command == "grep":
            from .search import cmd_grep
            return cmd_grep(args)
        elif args.command == "refs":
            from .search import cmd_refs
            return cmd_refs(args)
        elif args.command == "index":
            from .search import cmd_index
            return cmd_index(args)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


# ── helpers ───────────────────────────────────────────────

def _read(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


def _load_ax(path: str):
    from .ax_parser import parse_ax
    return parse_ax(_read(path), filename=path)


def _load_spec(path: str | None):
    if path is None:
        return None
    from .spec_parser import parse_spec
    return parse_spec(_read(path))


def _load_ont(path: str | None):
    if path is None:
        return None
    from .ont_parser import parse_ont
    return parse_ont(_read(path))


def _load_log(path: str | None):
    if path is None:
        return None
    from .log_parser import parse_log
    return parse_log(_read(path))


def _write_output(text: str, output_path: str | None):
    if output_path:
        Path(output_path).write_text(text, encoding="utf-8")
        print(f"Written to {output_path}")
    else:
        print(text)


def _count_tokens(text: str) -> int:
    """Rough token count: split on whitespace and punctuation."""
    return len(re.findall(r'[A-Za-z_]\w*|[0-9]+(?:\.[0-9]+)?|"[^"]*"|[^\s]', text))


# ── commands ──────────────────────────────────────────────

def cmd_check(args) -> int:
    from .type_checker import type_check

    ax = _load_ax(args.ax_file)
    spec = _load_spec(getattr(args, "spec_file", None))
    result = type_check(ax, spec=spec)

    strict = getattr(args, "strict", False)
    if strict:
        print(result.summary())
    else:
        # Only print errors
        for e in result.errors:
            print(f"ERROR [{e.ref}]: {e.message}")
        if not result.errors:
            print("Type check passed: no errors.")

    return 0 if result.ok else 1


def cmd_transpile(args) -> int:
    from .transpiler import transpile

    ax = _load_ax(args.ax_file)
    spec = _load_spec(getattr(args, "spec_file", None))
    ont = _load_ont(getattr(args, "ont_file", None))
    result = transpile(ax, spec=spec, ont=ont)
    _write_output(result, getattr(args, "output", None))
    return 0


def cmd_render(args) -> int:
    from .renderer import render

    ax = _load_ax(args.ax_file)
    spec = _load_spec(args.spec_file)
    ont = _load_ont(getattr(args, "ont_file", None))
    log = _load_log(getattr(args, "log_file", None))
    result = render(ax, spec=spec, ont=ont, log=log)
    _write_output(result, getattr(args, "output", None))
    return 0


def cmd_validate(args) -> int:
    from .validator import validate

    ax = _load_ax(args.ax_file)
    spec = _load_spec(args.spec_file)
    result = validate(ax, spec)
    print(result.summary())
    return 0 if result.ok else 1


def cmd_run(args) -> int:
    from .transpiler import transpile

    ax = _load_ax(args.ax_file)
    spec = _load_spec(getattr(args, "spec_file", None))
    ont = _load_ont(getattr(args, "ont_file", None))
    code = transpile(ax, spec=spec, ont=ont)
    exec(code, {"__name__": "__main__"})
    return 0


def cmd_visualize(args) -> int:
    from .visualizer import visualize, generate_html

    ax = _load_ax(args.ax_file)
    spec = _load_spec(getattr(args, "spec_file", None))
    view = args.view
    fn_ref = getattr(args, "fn_ref", None)

    # Determine project dir for module view
    project_dir = None
    ax_path = Path(args.ax_file)
    if ax_path.is_file():
        project_dir = str(ax_path.parent)
    elif ax_path.is_dir():
        project_dir = str(ax_path)

    mermaid_code = visualize(ax, spec=spec, view=view, project_dir=project_dir, fn_ref=fn_ref)

    output = getattr(args, "output", None)
    use_html = getattr(args, "html", False)

    # Auto-detect HTML from output extension
    if output and output.endswith(".html"):
        use_html = True

    if use_html:
        title = f"{view.title()} - {ax_path.stem}"
        content = generate_html(mermaid_code, title=title)
        if output:
            Path(output).write_text(content, encoding="utf-8")
            print(f"Written to {output}")
            # Try to open in browser
            import webbrowser
            webbrowser.open(f"file://{Path(output).resolve()}")
        else:
            print(content)
    else:
        if output:
            text = f"```mermaid\n{mermaid_code}\n```\n"
            Path(output).write_text(text, encoding="utf-8")
            print(f"Written to {output}")
        else:
            print(f"```mermaid\n{mermaid_code}\n```")

    return 0


def cmd_stats(args) -> int:
    from .transpiler import transpile

    ax_source = _read(args.ax_file)
    ax = _load_ax(args.ax_file)
    spec = _load_spec(getattr(args, "spec_file", None))
    py_source = transpile(ax, spec=spec)

    ax_tokens = _count_tokens(ax_source)
    py_tokens = _count_tokens(py_source)
    ax_bytes = len(ax_source.encode("utf-8"))
    py_bytes = len(py_source.encode("utf-8"))

    print(f"Axion (.ax):")
    print(f"  Tokens: {ax_tokens}")
    print(f"  Bytes:  {ax_bytes}")
    print(f"")
    print(f"Python (transpiled):")
    print(f"  Tokens: {py_tokens}")
    print(f"  Bytes:  {py_bytes}")
    print(f"")
    if ax_tokens > 0:
        print(f"Compression ratio (tokens): {py_tokens / ax_tokens:.2f}x expansion")
    if ax_bytes > 0:
        print(f"Compression ratio (bytes):  {py_bytes / ax_bytes:.2f}x expansion")
    return 0
