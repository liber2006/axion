"""Tests for native code generation pipeline.

Tests the full path: .ax source -> AST -> IR -> x86-64 -> Mach-O/ELF -> execution.
"""
import os
import platform
import subprocess
import tempfile

import unittest

from axion.ax_parser import parse_ax
from axion.codegen.compiler import compile_to_ir
from axion.codegen.ir import Op


# ── IR compilation tests ──

HELLO_AX = """\
@greet
F(s)->s{O.str.fmt("Hello, {}!",a0)}

@add
F(i,i)->i{a0+a1}

@factorial
F(i)->i{a0<=1?1:a0*@factorial(a0-1)}

@main
F()->v{O.io.print(@greet("World"));O.io.print(O.str.fmt("2+3={}",@add(2,3)));O.io.print(O.str.fmt("5!={}",@factorial(5)))}
"""


def test_parse_hello():
    """Verify hello.ax parses correctly."""
    ax = parse_ax(HELLO_AX)
    assert "greet" in ax.functions
    assert "add" in ax.functions
    assert "factorial" in ax.functions
    assert "main" in ax.functions


def test_compile_ir():
    """Verify AST->IR compilation produces valid IR."""
    ax = parse_ax(HELLO_AX)
    ir = compile_to_ir(ax)

    assert len(ir.functions) == 4
    fn_names = [f.name for f in ir.functions]
    assert "greet" in fn_names
    assert "add" in fn_names
    assert "factorial" in fn_names
    assert "main" in fn_names

    # Check greet function
    greet = next(f for f in ir.functions if f.name == "greet")
    assert greet.param_count == 1
    # Should have PUSH_STR (for "Hello, {}!"), PUSH_PARAM, STR_FMT, RET
    ops = [inst.op for inst in greet.instructions]
    assert Op.PUSH_STR in ops
    assert Op.PUSH_PARAM in ops
    assert Op.STR_FMT in ops
    assert Op.RET in ops

    # Check add function
    add = next(f for f in ir.functions if f.name == "add")
    assert add.param_count == 2
    ops = [inst.op for inst in add.instructions]
    assert Op.PUSH_PARAM in ops
    assert Op.ADD in ops
    assert Op.RET in ops

    # Check factorial function
    fact = next(f for f in ir.functions if f.name == "factorial")
    assert fact.param_count == 1
    ops = [inst.op for inst in fact.instructions]
    assert Op.CMP_LE in ops
    assert Op.JMP_IF_ZERO in ops
    assert Op.CALL in ops  # recursive call
    assert Op.MUL in ops
    assert Op.RET in ops

    # Check string table has expected strings
    assert any("Hello, {}!" in s for s in ir.strings)


def test_compile_ir_dump():
    """Verify IR dump is readable."""
    ax = parse_ax(HELLO_AX)
    ir = compile_to_ir(ax)
    dump = ir.dump()
    assert "fn greet" in dump
    assert "fn add" in dump
    assert "fn factorial" in dump
    assert "fn main" in dump


def test_x86_64_emitter_basic():
    """Test basic x86-64 instruction encoding."""
    from axion.codegen.x86_64 import X86_64Emitter, RAX, RBX, RCX, RDI

    e = X86_64Emitter()

    # push rax = 0x50
    e.emit_push_reg(RAX)
    assert e.code[-1] == 0x50

    # pop rax = 0x58
    e.emit_pop_reg(RAX)
    assert e.code[-1] == 0x58

    # ret = 0xC3
    e.emit_ret()
    assert e.code[-1] == 0xC3


def test_x86_64_emit_module():
    """Test that IR->x86-64 compilation produces non-empty code."""
    from axion.codegen.x86_64 import X86_64Emitter

    ax = parse_ax(HELLO_AX)
    ir = compile_to_ir(ax)

    emitter = X86_64Emitter()
    emitter.emit_module(ir)

    # Should have generated code
    assert len(emitter.code) > 0
    # Should have all functions
    assert "greet" in emitter.function_offsets
    assert "add" in emitter.function_offsets
    assert "factorial" in emitter.function_offsets
    assert "main" in emitter.function_offsets
    # Should have string data
    assert len(emitter.string_data) > 0


@unittest.skipUnless(
    platform.system() == "Darwin" and platform.machine() == "x86_64",
    "Mach-O x86-64 test only runs on macOS x86-64"
)
def test_compile_and_run_hello():
    """End-to-end: compile hello.ax to native binary and run it."""
    from axion.codegen import compile_native_from_source

    with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
        output_path = f.name

    try:
        compile_native_from_source(HELLO_AX, output_path)

        assert os.path.exists(output_path)
        assert os.path.getsize(output_path) > 0

        # Check it's a valid Mach-O
        with open(output_path, "rb") as f:
            magic = f.read(4)
        assert magic == b'\xcf\xfa\xed\xfe'  # MH_MAGIC_64 in little-endian

        # Try to run it
        result = subprocess.run(
            [output_path],
            capture_output=True, text=True, timeout=5,
        )
        expected = "Hello, World!\n2+3=5\n5!=120\n"
        assert result.stdout == expected, f"Got: {result.stdout!r}"
        assert result.returncode == 0
    finally:
        if os.path.exists(output_path):
            os.unlink(output_path)


def test_binary_is_executable():
    """Test that the generated binary has execute permissions."""
    from axion.codegen import compile_native_from_source

    with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
        output_path = f.name

    try:
        compile_native_from_source(HELLO_AX, output_path)
        mode = os.stat(output_path).st_mode
        assert mode & 0o111  # at least one execute bit set
    finally:
        if os.path.exists(output_path):
            os.unlink(output_path)


# ── Simple arithmetic test ──

ARITH_AX = """\
@double
F(i)->i{a0*2}

@main
F()->v{O.io.print(@double(21))}
"""


def test_compile_ir_arithmetic():
    """Test IR compilation for simple arithmetic."""
    ax = parse_ax(ARITH_AX)
    ir = compile_to_ir(ax)

    double_fn = next(f for f in ir.functions if f.name == "double")
    ops = [inst.op for inst in double_fn.instructions]
    assert Op.PUSH_PARAM in ops
    assert Op.PUSH_INT in ops
    assert Op.MUL in ops


# ── Conditional test ──

COND_AX = """\
@max
F(i,i)->i{a0>a1?a0:a1}

@main
F()->v{O.io.print(@max(3,7))}
"""


def test_compile_ir_conditional():
    """Test IR compilation for ternary conditional."""
    ax = parse_ax(COND_AX)
    ir = compile_to_ir(ax)

    max_fn = next(f for f in ir.functions if f.name == "max")
    ops = [inst.op for inst in max_fn.instructions]
    assert Op.CMP_GT in ops
    assert Op.JMP_IF_ZERO in ops
    assert Op.JMP in ops
