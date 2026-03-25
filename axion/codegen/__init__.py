"""Axion native code generation — direct AST to executable compilation.

Pipeline: .ax source -> AST -> IR -> x86-64 machine code -> Mach-O/ELF binary

Zero external dependencies. No C compiler, no linker, no assembler.
Pure Python generating native executables.
"""
from __future__ import annotations

import platform
import subprocess
from typing import Optional

from ..ast_nodes import AxModule, SpecModule


def compile_native(ax: AxModule, output_path: str,
                   spec: Optional[SpecModule] = None) -> str:
    """Compile Axion AST directly to a native executable.

    Args:
        ax: Parsed Axion module AST
        output_path: Path for the output executable
        spec: Optional spec module for parameter naming

    Returns:
        Path to the generated executable.
    """
    from .compiler import compile_to_ir
    from .x86_64 import X86_64Emitter
    from .binary import write_macho, write_elf

    # Step 1: AST -> IR
    ir = compile_to_ir(ax, spec)

    # Step 2: IR -> x86-64 machine code
    emitter = X86_64Emitter()
    emitter.emit_module(ir)

    # Step 3: Machine code -> executable binary
    system = platform.system()
    if system == "Darwin":
        write_macho(emitter, output_path, entry_func="main")
        # macOS requires ad-hoc signing for execution
        try:
            subprocess.run(
                ["codesign", "--sign", "-", "--force", output_path],
                check=True, capture_output=True,
            )
        except (subprocess.CalledProcessError, FileNotFoundError):
            pass  # codesign may not be available or may fail
    elif system == "Linux":
        write_elf(emitter, output_path, entry_func="main")
    else:
        raise RuntimeError(f"Unsupported platform: {system}")

    return output_path


def compile_native_from_source(source: str, output_path: str,
                               spec: Optional[SpecModule] = None) -> str:
    """Compile Axion source code directly to a native executable.

    This is the top-level entry point for zero-dependency compilation:
    .ax file in -> executable binary out.

    Args:
        source: Axion source code string
        output_path: Path for the output executable
        spec: Optional spec module

    Returns:
        Path to the generated executable.
    """
    from ..ax_parser import parse_ax
    ax = parse_ax(source)
    return compile_native(ax, output_path, spec)
