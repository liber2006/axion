"""WASM/native compilation pipeline for Axion."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from .ast_nodes import AxModule, SpecModule, Ontology
from .ax_parser import parse_ax
from .transpiler_c import transpile_c


def _parse_source(ax_source: str) -> AxModule:
    return parse_ax(ax_source)


def _find_compiler() -> tuple[str, str]:
    """Find a C compiler. Returns (path, name)."""
    for name in ("cc", "gcc", "clang"):
        path = shutil.which(name)
        if path:
            return path, name
    raise RuntimeError("No C compiler found (tried cc, gcc, clang)")


def _find_emcc() -> Optional[str]:
    """Find emscripten compiler."""
    return shutil.which("emcc")


def compile_native(
    ax_source: str,
    output_path: str,
    spec: Optional[SpecModule] = None,
    ont: Optional[Ontology] = None,
) -> str:
    """Compile .ax source to a native binary via C.

    Returns the path to the compiled binary.
    """
    ax = _parse_source(ax_source)
    c_code = transpile_c(ax, spec=spec, ont=ont)

    compiler, compiler_name = _find_compiler()

    with tempfile.NamedTemporaryFile(suffix=".c", mode="w", delete=False, encoding="utf-8") as f:
        f.write(c_code)
        c_path = f.name

    try:
        cmd = [compiler, "-O2", "-o", output_path, c_path, "-lm"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(
                f"C compilation failed ({compiler_name}):\n{result.stderr}"
            )
    finally:
        os.unlink(c_path)

    return output_path


def compile_wasm(
    ax_source: str,
    output_path: str,
    spec: Optional[SpecModule] = None,
    ont: Optional[Ontology] = None,
) -> str:
    """Compile .ax source to WASM (or native binary as fallback).

    Returns the path to the compiled output.
    """
    emcc = _find_emcc()

    ax = _parse_source(ax_source)
    c_code = transpile_c(ax, spec=spec, ont=ont)

    with tempfile.NamedTemporaryFile(suffix=".c", mode="w", delete=False, encoding="utf-8") as f:
        f.write(c_code)
        c_path = f.name

    try:
        if emcc:
            # Compile to WASM via emscripten
            if not output_path.endswith(".html"):
                # emcc outputs .wasm + .js; use .html for standalone
                pass
            cmd = [
                emcc, "-O2", "-o", output_path, c_path,
                "-s", "STANDALONE_WASM=1",
                "-lm",
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                raise RuntimeError(f"emcc compilation failed:\n{result.stderr}")
            return output_path
        else:
            # Fallback to native
            print("Warning: emcc not found, falling back to native compilation")
            return compile_native(ax_source, output_path, spec=spec, ont=ont)
    finally:
        os.unlink(c_path)
