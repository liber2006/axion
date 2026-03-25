"""Tests for the hello example: parsing, transpiling, rendering, validation, execution."""
from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples" / "hello"


def _read(name: str) -> str:
    return (EXAMPLES_DIR / name).read_text(encoding="utf-8")


class TestSpecParser(unittest.TestCase):
    def test_parse_hello_spec(self):
        from axion.spec_parser import parse_spec
        spec = parse_spec(_read("hello.spec"))
        self.assertEqual(spec.name, "hello")
        self.assertIn("greet", spec.functions)
        self.assertIn("add", spec.functions)
        self.assertIn("factorial", spec.functions)
        self.assertIn("main", spec.functions)

        greet = spec.functions["greet"]
        self.assertEqual(greet.name, "greet")
        self.assertEqual(len(greet.params), 1)
        self.assertEqual(greet.params[0].name, "name")
        self.assertEqual(greet.params[0].type, "str")
        self.assertEqual(greet.return_type, "str")
        self.assertEqual(len(greet.preconditions), 1)
        self.assertEqual(len(greet.postconditions), 1)
        self.assertEqual(greet.description, "Generate a personalized greeting message")

        add = spec.functions["add"]
        self.assertEqual(len(add.params), 2)
        self.assertEqual(add.return_type, "i64")

        main_fn = spec.functions["main"]
        self.assertEqual(len(main_fn.params), 0)
        self.assertEqual(main_fn.return_type, "void")


class TestOntParser(unittest.TestCase):
    def test_parse_hello_ont(self):
        from axion.ont_parser import parse_ont
        ont = parse_ont(_read("hello.ont"))
        self.assertIn("io", ont.categories)
        self.assertIn("str", ont.categories)
        self.assertIn("math", ont.categories)
        self.assertIn("conv", ont.categories)

        self.assertIn("print", ont.categories["io"].entries)
        self.assertIn("fmt", ont.categories["str"].entries)

        entry = ont.resolve("io.print")
        self.assertIsNotNone(entry)
        self.assertEqual(entry.short, "print")
        self.assertEqual(entry.signature, "stdout")

    def test_resolve_missing(self):
        from axion.ont_parser import parse_ont
        ont = parse_ont(_read("hello.ont"))
        self.assertIsNone(ont.resolve("io.nonexistent"))
        self.assertIsNone(ont.resolve("nonexistent.print"))


class TestAxParser(unittest.TestCase):
    def test_parse_hello_ax(self):
        from axion.ax_parser import parse_ax
        ax = parse_ax(_read("hello.ax"))
        self.assertIn("greet", ax.functions)
        self.assertIn("add", ax.functions)
        self.assertIn("factorial", ax.functions)
        self.assertIn("main", ax.functions)

        greet = ax.functions["greet"]
        self.assertEqual(greet.param_types, ["s"])
        self.assertEqual(greet.return_type, "s")

        add = ax.functions["add"]
        self.assertEqual(add.param_types, ["i", "i"])
        self.assertEqual(add.return_type, "i")

    def test_factorial_has_ternary(self):
        from axion.ax_parser import parse_ax
        from axion.ast_nodes import AxTernary
        ax = parse_ax(_read("hello.ax"))
        fact = ax.functions["factorial"]
        self.assertIsInstance(fact.body.return_expr, AxTernary)


class TestLogParser(unittest.TestCase):
    def test_parse_hello_log(self):
        from axion.log_parser import parse_log
        log = parse_log(_read("hello.log"))
        self.assertIn("greet", log.entries)
        self.assertIn("add", log.entries)
        self.assertIn("factorial", log.entries)
        self.assertIn("main", log.entries)

        greet = log.entries["greet"]
        self.assertEqual(greet.var_names.get("a0"), "name")

        add = log.entries["add"]
        self.assertEqual(add.var_names.get("a0"), "a")
        self.assertEqual(add.var_names.get("a1"), "b")

        fact = log.entries["factorial"]
        self.assertTrue(len(fact.alternatives) > 0)


class TestTranspiler(unittest.TestCase):
    def test_transpile_hello(self):
        from axion.ax_parser import parse_ax
        from axion.spec_parser import parse_spec
        from axion.transpiler import transpile

        ax = parse_ax(_read("hello.ax"))
        spec = parse_spec(_read("hello.spec"))
        code = transpile(ax, spec=spec)

        self.assertIn("def greet(", code)
        self.assertIn("def add(", code)
        self.assertIn("def factorial(", code)
        self.assertIn("def main(", code)
        self.assertIn('if __name__ == "__main__":', code)

    def test_transpile_without_spec(self):
        from axion.ax_parser import parse_ax
        from axion.transpiler import transpile

        ax = parse_ax(_read("hello.ax"))
        code = transpile(ax)
        # Without spec, uses ref names directly
        self.assertIn("def greet(", code)
        self.assertIn("def add(", code)


class TestRenderer(unittest.TestCase):
    def test_render_hello(self):
        from axion.ax_parser import parse_ax
        from axion.spec_parser import parse_spec
        from axion.ont_parser import parse_ont
        from axion.log_parser import parse_log
        from axion.renderer import render

        ax = parse_ax(_read("hello.ax"))
        spec = parse_spec(_read("hello.spec"))
        ont = parse_ont(_read("hello.ont"))
        log = parse_log(_read("hello.log"))
        output = render(ax, spec=spec, ont=ont, log=log)

        self.assertIn("def greet(", output)
        self.assertIn('"""Generate a personalized greeting message"""', output)
        self.assertIn("# pre:", output)
        self.assertIn("# post:", output)
        self.assertIn("# approach:", output)
        self.assertIn("# Module: hello", output)


class TestValidator(unittest.TestCase):
    def test_validate_hello_passes(self):
        from axion.ax_parser import parse_ax
        from axion.spec_parser import parse_spec
        from axion.validator import validate

        ax = parse_ax(_read("hello.ax"))
        spec = parse_spec(_read("hello.spec"))
        result = validate(ax, spec)

        self.assertTrue(result.ok, f"Validation failed: {result.summary()}")
        self.assertEqual(len(result.errors), 0)


class TestExecution(unittest.TestCase):
    def test_run_hello(self):
        from axion.ax_parser import parse_ax
        from axion.spec_parser import parse_spec
        from axion.transpiler import transpile

        ax = parse_ax(_read("hello.ax"))
        spec = parse_spec(_read("hello.spec"))
        code = transpile(ax, spec=spec)

        captured = io.StringIO()
        old_stdout = sys.stdout
        try:
            sys.stdout = captured
            exec(code, {"__name__": "__main__"})
        finally:
            sys.stdout = old_stdout

        output = captured.getvalue()
        self.assertIn("Hello, World!", output)


if __name__ == "__main__":
    unittest.main()
