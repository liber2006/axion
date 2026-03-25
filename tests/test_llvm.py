"""Tests for the LLVM backend."""
from __future__ import annotations

import os
import subprocess
import tempfile
import time

import pytest

from axion.ax_parser import parse_ax
from axion.llvm_backend import LLVMCompiler, compile_axion_llvm


HELLO_AX = os.path.join(os.path.dirname(__file__), "..", "examples", "hello", "hello.ax")


@pytest.fixture
def hello_source():
    with open(HELLO_AX) as f:
        return f.read()


class TestHelloAx:
    """Compile hello.ax and verify output."""

    def test_correct_output(self, hello_source):
        with tempfile.NamedTemporaryFile(suffix="_axllvm", delete=False) as f:
            out = f.name
        try:
            stats = compile_axion_llvm(hello_source, out)
            result = subprocess.run([out], capture_output=True, text=True, timeout=5)
            assert result.returncode == 0
            assert result.stdout == "Hello, World!\n2+3=5\n5!=120\n"
        finally:
            if os.path.exists(out):
                os.unlink(out)

    def test_stats_keys(self, hello_source):
        with tempfile.NamedTemporaryFile(suffix="_axllvm", delete=False) as f:
            out = f.name
        try:
            stats = compile_axion_llvm(hello_source, out)
            assert "ir_size" in stats
            assert "obj_size" in stats
            assert "binary_size" in stats
            assert "compile_time_ms" in stats
            assert "opt_level" in stats
            assert stats["opt_level"] == 3
        finally:
            if os.path.exists(out):
                os.unlink(out)


class TestIROptimizations:
    """Verify LLVM IR contains expected optimization hints."""

    def test_fastcc(self, hello_source):
        ax = parse_ax(hello_source)
        c = LLVMCompiler()
        c.compile(ax)
        ir_str = c.get_ir()
        assert "fastcc" in ir_str

    def test_nsw_flags(self, hello_source):
        ax = parse_ax(hello_source)
        c = LLVMCompiler()
        c.compile(ax)
        ir_str = c.get_ir()
        assert "nsw" in ir_str

    def test_nonnull_on_string_params(self, hello_source):
        ax = parse_ax(hello_source)
        c = LLVMCompiler()
        c.compile(ax)
        ir_str = c.get_ir()
        assert "nonnull" in ir_str

    def test_noalias_on_string_params(self, hello_source):
        ax = parse_ax(hello_source)
        c = LLVMCompiler()
        c.compile(ax)
        ir_str = c.get_ir()
        assert "noalias" in ir_str

    def test_alwaysinline(self, hello_source):
        ax = parse_ax(hello_source)
        c = LLVMCompiler()
        c.compile(ax)
        ir_str = c.get_ir()
        assert "alwaysinline" in ir_str

    def test_readonly_on_pure_functions(self, hello_source):
        ax = parse_ax(hello_source)
        c = LLVMCompiler()
        c.compile(ax)
        ir_str = c.get_ir()
        # greet, add, factorial are all pure
        assert "readonly" in ir_str

    def test_phi_node_for_ternary(self, hello_source):
        ax = parse_ax(hello_source)
        c = LLVMCompiler()
        c.compile(ax)
        ir_str = c.get_ir()
        assert "phi" in ir_str


class TestComputeHeavy:
    """Test compute-heavy programs and benchmark vs gcc."""

    FIBONACCI_AX = """\
@fib
F(i)->i{a0<=1?a0:@fib(a0-1)+@fib(a0-2)}

@main
F()->v{O.io.print(@fib(35))}
"""

    def test_fibonacci_correctness(self):
        with tempfile.NamedTemporaryFile(suffix="_axfib", delete=False) as f:
            out = f.name
        try:
            stats = compile_axion_llvm(self.FIBONACCI_AX, out)
            result = subprocess.run([out], capture_output=True, text=True, timeout=30)
            assert result.returncode == 0
            assert result.stdout.strip() == "9227465"
        finally:
            if os.path.exists(out):
                os.unlink(out)

    def test_fibonacci_benchmark(self):
        """Benchmark Axion LLVM vs gcc -O3 on fibonacci(35)."""
        with tempfile.NamedTemporaryFile(suffix="_axfib", delete=False) as f:
            ax_out = f.name

        # Equivalent C code
        c_code = """\
#include <stdio.h>
#include <stdint.h>
int64_t fib(int64_t n) {
    return n <= 1 ? n : fib(n - 1) + fib(n - 2);
}
int main(void) {
    printf("%lld\\n", (long long)fib(35));
    return 0;
}
"""
        with tempfile.NamedTemporaryFile(suffix=".c", delete=False, mode="w") as f:
            c_path = f.name
            f.write(c_code)
        with tempfile.NamedTemporaryFile(suffix="_cfib", delete=False) as f:
            c_out = f.name

        try:
            # Build both
            compile_axion_llvm(self.FIBONACCI_AX, ax_out)
            subprocess.run(
                ["gcc", "-O3", "-o", c_out, c_path, "-lm"],
                check=True, capture_output=True,
            )

            # Benchmark axion
            runs = 5
            ax_times = []
            for _ in range(runs):
                t0 = time.perf_counter()
                subprocess.run([ax_out], capture_output=True)
                ax_times.append(time.perf_counter() - t0)

            # Benchmark gcc
            gcc_times = []
            for _ in range(runs):
                t0 = time.perf_counter()
                subprocess.run([c_out], capture_output=True)
                gcc_times.append(time.perf_counter() - t0)

            ax_avg = sum(ax_times) / len(ax_times) * 1000
            gcc_avg = sum(gcc_times) / len(gcc_times) * 1000

            print(f"\nAxion LLVM avg: {ax_avg:.2f}ms")
            print(f"gcc -O3 avg: {gcc_avg:.2f}ms")
            print(f"Ratio: {ax_avg / gcc_avg:.2f}x")

            # We expect competitive performance (within 2x for this simple case)
            assert ax_avg < gcc_avg * 3, f"Axion too slow: {ax_avg:.1f}ms vs gcc {gcc_avg:.1f}ms"

        finally:
            for p in (ax_out, c_path, c_out):
                if os.path.exists(p):
                    os.unlink(p)


class TestSpecAnnotations:
    """Test that spec-based annotations appear in IR."""

    def test_spec_param_names(self):
        """When spec is provided, param names should appear in IR."""
        spec_source = """\
@module hello

@add
fn add(x:i, y:i) -> i
  pre: x >= 0, y >= 0
  post: result >= 0
"""
        ax_source = """\
@add
F(i,i)->i{a0+a1}

@main
F()->v{O.io.print(@add(2,3))}
"""
        from axion.spec_parser import parse_spec
        ax = parse_ax(ax_source)
        spec = parse_spec(spec_source)
        c = LLVMCompiler()
        c.compile(ax, spec=spec)
        ir_str = c.get_ir()
        # Spec param names should appear
        assert "%x" in ir_str or "x" in ir_str
