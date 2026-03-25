"""Tests for FFI / extern declarations and inline C."""
from __future__ import annotations

import unittest


class TestExternParsing(unittest.TestCase):
    """Test parsing of @extern declarations."""

    def test_parse_extern_simple(self):
        from axion.ax_parser import parse_ax
        source = """
@extern puts
X(s)->i

@main
F()->v{@puts("hello")}
"""
        module = parse_ax(source)
        self.assertIn("puts", module.externs)
        ext = module.externs["puts"]
        self.assertEqual(ext.param_types, ["s"])
        self.assertEqual(ext.return_type, "i")
        self.assertFalse(ext.variadic)
        self.assertEqual(ext.c_name, "puts")

    def test_parse_extern_variadic(self):
        from axion.ax_parser import parse_ax
        source = """
@extern printf
X(s,...)->i

@main
F()->v{@printf("hello %d",42)}
"""
        module = parse_ax(source)
        self.assertIn("printf", module.externs)
        ext = module.externs["printf"]
        self.assertEqual(ext.param_types, ["s"])
        self.assertTrue(ext.variadic)

    def test_parse_extern_no_params(self):
        from axion.ax_parser import parse_ax
        source = """
@extern get_time
X()->i
"""
        module = parse_ax(source)
        ext = module.externs["get_time"]
        self.assertEqual(ext.param_types, [])
        self.assertEqual(ext.return_type, "i")

    def test_parse_multiple_externs(self):
        from axion.ax_parser import parse_ax
        source = """
@extern puts
X(s)->i

@extern atoi
X(s)->i

@main
F()->v{v=@atoi("42");@puts("done")}
"""
        module = parse_ax(source)
        self.assertIn("puts", module.externs)
        self.assertIn("atoi", module.externs)
        self.assertIn("main", module.functions)


class TestExternTranspileC(unittest.TestCase):
    """Test C transpilation of extern declarations."""

    def test_extern_decl_in_output(self):
        from axion.ax_parser import parse_ax
        from axion.transpiler_c import transpile_c
        source = """
@extern puts
X(s)->i

@main
F()->v{@puts("hello")}
"""
        module = parse_ax(source)
        c_code = transpile_c(module)
        # puts is a libc function, so we skip the extern declaration
        self.assertIn("/* extern puts", c_code)

    def test_extern_variadic_decl(self):
        from axion.ax_parser import parse_ax
        from axion.transpiler_c import transpile_c
        source = """
@extern printf
X(s,...)->i

@main
F()->v{@printf("hello %d\\n",42)}
"""
        module = parse_ax(source)
        c_code = transpile_c(module)
        # printf is a libc function, so we skip the extern declaration
        self.assertIn("/* extern printf", c_code)

    def test_extern_call_no_ax_prefix(self):
        from axion.ax_parser import parse_ax
        from axion.transpiler_c import transpile_c
        source = """
@extern puts
X(s)->i

@main
F()->v{@puts("hello")}
"""
        module = parse_ax(source)
        c_code = transpile_c(module)
        # Should call puts() directly, not ax_puts()
        self.assertIn('puts("hello")', c_code)
        self.assertNotIn("ax_puts", c_code)

    def test_extern_with_variable(self):
        from axion.ax_parser import parse_ax
        from axion.transpiler_c import transpile_c
        source = """
@extern atoi
X(s)->i

@main
F()->v{v=@atoi("42");O.io.print(v)}
"""
        module = parse_ax(source)
        c_code = transpile_c(module)
        self.assertIn('atoi("42")', c_code)


class TestInlineC(unittest.TestCase):
    """Test __C() inline C expressions."""

    def test_parse_inline_c(self):
        from axion.ax_parser import parse_ax
        from axion.ast_nodes import AxInlineC
        source = """
@main
F()->v{__C("printf(\\"hello\\\\n\\")")}
"""
        module = parse_ax(source)
        fn = module.functions["main"]
        # The return expr or a statement should be an AxInlineC
        found = False
        def check(node):
            nonlocal found
            if isinstance(node, AxInlineC):
                found = True
        # Check return expr
        check(fn.body.return_expr)
        for s in fn.body.statements:
            check(s)
        self.assertTrue(found)

    def test_transpile_inline_c(self):
        from axion.ax_parser import parse_ax
        from axion.transpiler_c import transpile_c
        source = '@main\nF()->v{__C("puts(42)")}'
        module = parse_ax(source)
        c_code = transpile_c(module)
        self.assertIn('puts(42)', c_code)


class TestExternNoBreakExisting(unittest.TestCase):
    """Ensure existing functionality is not broken by FFI additions."""

    def test_no_externs_works(self):
        from axion.ax_parser import parse_ax
        from axion.transpiler_c import transpile_c
        source = """
@greet
F(s)->s{O.str.fmt("Hello, {}!",a0)}

@main
F()->v{O.io.print(@greet("world"))}
"""
        module = parse_ax(source)
        self.assertEqual(len(module.externs), 0)
        c_code = transpile_c(module)
        self.assertIn("ax_greet", c_code)
        self.assertIn("ax_main", c_code)

    def test_module_has_externs_field(self):
        from axion.ax_parser import parse_ax
        source = "@main\nF()->v{O.io.print(42)}"
        module = parse_ax(source)
        self.assertIsInstance(module.externs, dict)


class TestBetterErrors(unittest.TestCase):
    """Test improved error messages with line:col and source context."""

    def test_error_has_line_col(self):
        from axion.ax_parser import AxParseError
        err = AxParseError("test error", pos=10, line=3, col=5,
                           source="line1\nline2\nline3 bad\nline4",
                           filename="test.ax")
        msg = str(err)
        self.assertIn("test.ax:3:5", msg)
        self.assertIn("line3 bad", msg)
        self.assertIn("^", msg)

    def test_error_fallback_no_source(self):
        from axion.ax_parser import AxParseError
        err = AxParseError("test error", pos=10)
        msg = str(err)
        self.assertIn("position 10", msg)

    def test_parse_error_shows_context(self):
        from axion.ax_parser import parse_ax, AxParseError
        source = "@main\nF()->v{@foo(}"
        try:
            parse_ax(source, filename="test.ax")
            self.fail("Should have raised AxParseError")
        except AxParseError as e:
            # Should have a formatted error, not just "Position X: ..."
            msg = str(e)
            self.assertIn("error:", msg)


if __name__ == "__main__":
    unittest.main()
