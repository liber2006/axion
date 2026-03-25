"""CLI commands for C transpilation and compilation."""
from __future__ import annotations

import sys
from pathlib import Path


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


def cmd_emit_c(args) -> int:
    """axion emit-c <ax_file> [--spec ...] [--ont ...] [-o output.c]

    Transpile an .ax file to C source code.
    """
    from .transpiler_c import transpile_c

    ax = _load_ax(args.ax_file)
    spec = _load_spec(getattr(args, "spec_file", None))
    ont = _load_ont(getattr(args, "ont_file", None))
    c_code = transpile_c(ax, spec=spec, ont=ont)

    output = getattr(args, "output", None)
    if output:
        Path(output).write_text(c_code, encoding="utf-8")
        print(f"Written to {output}")
    else:
        print(c_code)
    return 0


def cmd_compile(args) -> int:
    """axion compile <ax_file> [--target native|wasm] [--spec ...] [--ont ...] [-o output]

    Compile an .ax file to a native binary or WASM.
    """
    from .wasm_compiler import compile_native, compile_wasm

    ax_source = _read(args.ax_file)
    spec = _load_spec(getattr(args, "spec_file", None))
    ont = _load_ont(getattr(args, "ont_file", None))
    target = getattr(args, "target", "native") or "native"
    output = getattr(args, "output", None)

    if output is None:
        base = Path(args.ax_file).stem
        output = f"{base}.wasm" if target == "wasm" else base

    if target == "wasm":
        result = compile_wasm(ax_source, output, spec=spec, ont=ont)
    else:
        result = compile_native(ax_source, output, spec=spec, ont=ont)

    print(f"Compiled to {result}")
    return 0


def register_commands(sub):
    """Register compile/emit-c subcommands on an argparse subparsers object."""
    # -- emit-c --
    p_ec = sub.add_parser("emit-c", help="Transpile .ax to C source code")
    p_ec.add_argument("ax_file", help="Path to .ax file")
    p_ec.add_argument("--spec", dest="spec_file", default=None)
    p_ec.add_argument("--ont", dest="ont_file", default=None)
    p_ec.add_argument("-o", dest="output", default=None, help="Output file (default: stdout)")

    # -- compile --
    p_comp = sub.add_parser("compile", help="Compile .ax to native binary or WASM")
    p_comp.add_argument("ax_file", help="Path to .ax file")
    p_comp.add_argument("--target", choices=["native", "wasm"], default="native")
    p_comp.add_argument("--spec", dest="spec_file", default=None)
    p_comp.add_argument("--ont", dest="ont_file", default=None)
    p_comp.add_argument("-o", dest="output", default=None, help="Output path")
