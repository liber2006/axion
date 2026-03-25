"""Tests for the Axion type checker."""
from __future__ import annotations
import unittest
from pathlib import Path

from axion.ast_nodes import (
    AxModule, AxFnDef, AxBlock, AxLiteral, AxRef, AxOntCall,
    AxFnCall, AxBinOp, AxVar, AxAssign, AxReturn, AxTernary,
    AxListLiteral, AxDictLiteral, AxIfBlock, AxForLoop, AxLambda,
)
from axion.type_checker import type_check, _infer_type, TypeCheckResult


def _mk_module(fns: dict[str, AxFnDef]) -> AxModule:
    return AxModule(imports=[], structs={}, functions=fns)


def _mk_fn(ref, param_types, return_type, stmts=None, ret=None):
    return AxFnDef(
        ref=ref,
        param_types=param_types,
        return_type=return_type,
        body=AxBlock(statements=stmts or [], return_expr=ret),
    )


class TestCorrectPrograms(unittest.TestCase):
    """Correct programs should pass with no errors."""

    def test_hello_ax_parses_clean(self):
        """hello.ax should type-check without errors."""
        from axion.ax_parser import parse_ax
        src = Path(__file__).resolve().parent.parent / "examples" / "hello" / "hello.ax"
        if not src.exists():
            self.skipTest("hello.ax not found")
        ax = parse_ax(src.read_text())
        result = type_check(ax)
        self.assertTrue(result.ok, result.summary())

    def test_simple_add(self):
        """F(i,i)->i{a0+a1} should pass."""
        fn = _mk_fn("add", ["i", "i"], "i", ret=AxBinOp("+", AxRef(0), AxRef(1)))
        result = type_check(_mk_module({"add": fn}))
        self.assertTrue(result.ok)

    def test_string_fn(self):
        """F(s)->s{O.str.fmt("hi {}",a0)} should pass."""
        fn = _mk_fn("greet", ["s"], "s",
                     ret=AxOntCall("str.fmt", [AxLiteral("hi {}", "str"), AxRef(0)]))
        result = type_check(_mk_module({"greet": fn}))
        self.assertTrue(result.ok)


class TestParamCountMismatch(unittest.TestCase):
    def test_too_few_args(self):
        add = _mk_fn("add", ["i", "i"], "i", ret=AxBinOp("+", AxRef(0), AxRef(1)))
        caller = _mk_fn("main", [], "i", ret=AxFnCall("add", [AxLiteral("1", "num")]))
        result = type_check(_mk_module({"add": add, "main": caller}))
        self.assertFalse(result.ok)
        self.assertIn("expects 2 args, got 1", result.errors[0].message)

    def test_too_many_args(self):
        inc = _mk_fn("inc", ["i"], "i", ret=AxBinOp("+", AxRef(0), AxLiteral("1", "num")))
        caller = _mk_fn("main", [], "i",
                         ret=AxFnCall("inc", [AxLiteral("1", "num"), AxLiteral("2", "num")]))
        result = type_check(_mk_module({"inc": inc, "main": caller}))
        self.assertFalse(result.ok)
        self.assertIn("expects 1 args, got 2", result.errors[0].message)


class TestUndefinedVariable(unittest.TestCase):
    def test_var_before_assign(self):
        fn = _mk_fn("f", ["i"], "i", ret=AxBinOp("+", AxVar("v"), AxRef(0)))
        result = type_check(_mk_module({"f": fn}))
        self.assertFalse(result.ok)
        self.assertIn("'v' used before assignment", result.errors[0].message)

    def test_var_after_assign_ok(self):
        fn = _mk_fn("f", ["i"], "i",
                     stmts=[AxAssign("v", AxLiteral("10", "num"))],
                     ret=AxBinOp("+", AxVar("v"), AxRef(0)))
        result = type_check(_mk_module({"f": fn}))
        self.assertTrue(result.ok, result.summary())


class TestReturnTypeMismatch(unittest.TestCase):
    def test_returns_int_declared_str(self):
        fn = _mk_fn("f", ["i"], "s", ret=AxBinOp("+", AxRef(0), AxLiteral("1", "num")))
        result = type_check(_mk_module({"f": fn}))
        # Should be a warning, not error
        self.assertTrue(result.ok)
        self.assertTrue(len(result.warnings) > 0)
        self.assertIn("returns 'i' but declared as 's'", result.warnings[0].message)

    def test_numeric_promotion_ok(self):
        fn = _mk_fn("f", ["i"], "f", ret=AxRef(0))
        result = type_check(_mk_module({"f": fn}))
        # i and f are compatible
        self.assertTrue(result.ok)
        self.assertEqual(len(result.warnings), 0)


class TestDeadCode(unittest.TestCase):
    def test_code_after_return(self):
        fn = _mk_fn("f", [], "i",
                     stmts=[
                         AxReturn(AxLiteral("1", "num")),
                         AxAssign("x", AxLiteral("2", "num")),
                     ],
                     ret=AxLiteral("0", "num"))
        result = type_check(_mk_module({"f": fn}))
        dead_warnings = [w for w in result.warnings if "Dead code" in w.message]
        self.assertTrue(len(dead_warnings) > 0)


class TestOntologyArgCount(unittest.TestCase):
    def test_print_no_args(self):
        fn = _mk_fn("f", [], "v", ret=AxOntCall("io.print", []))
        result = type_check(_mk_module({"f": fn}))
        self.assertFalse(result.ok)
        self.assertIn("at least 1 args", result.errors[0].message)

    def test_math_add_one_arg(self):
        fn = _mk_fn("f", [], "i", ret=AxOntCall("math.add", [AxLiteral("1", "num")]))
        result = type_check(_mk_module({"f": fn}))
        self.assertFalse(result.ok)
        self.assertIn("at least 2 args", result.errors[0].message)


class TestUnusedVariable(unittest.TestCase):
    def test_assigned_never_read(self):
        fn = _mk_fn("f", [], "i",
                     stmts=[AxAssign("x", AxLiteral("1", "num"))],
                     ret=AxLiteral("0", "num"))
        result = type_check(_mk_module({"f": fn}))
        unused = [w for w in result.warnings if "never used" in w.message]
        self.assertTrue(len(unused) > 0)


class TestParamOutOfRange(unittest.TestCase):
    def test_a2_on_single_param(self):
        fn = _mk_fn("f", ["i"], "i", ret=AxRef(2))
        result = type_check(_mk_module({"f": fn}))
        self.assertFalse(result.ok)
        self.assertIn("out of range", result.errors[0].message)


class TestInferType(unittest.TestCase):
    def test_infer_int(self):
        self.assertEqual(_infer_type(AxLiteral("42", "num"), {}, {}), "i")

    def test_infer_float(self):
        self.assertEqual(_infer_type(AxLiteral("3.14", "num"), {}, {}), "f")

    def test_infer_str(self):
        self.assertEqual(_infer_type(AxLiteral("hi", "str"), {}, {}), "s")

    def test_infer_bool(self):
        self.assertEqual(_infer_type(AxLiteral("true", "bool"), {}, {}), "b")

    def test_infer_comparison(self):
        self.assertEqual(_infer_type(AxBinOp("==", AxRef(0), AxRef(1)), {}, {}), "b")

    def test_infer_list(self):
        self.assertEqual(_infer_type(AxListLiteral([]), {}, {}), "L")

    def test_infer_dict(self):
        self.assertEqual(_infer_type(AxDictLiteral([]), {}, {}), "J")

    def test_infer_ont_call(self):
        self.assertEqual(_infer_type(AxOntCall("str.fmt", []), {}, {}), "s")

    def test_float_promotion(self):
        env = {"a0": "i", "a1": "f"}
        self.assertEqual(_infer_type(AxBinOp("+", AxRef(0), AxRef(1)), env, {}), "f")


class TestEcommerceCheckout(unittest.TestCase):
    def test_checkout_ax(self):
        """checkout.ax should type-check without errors (it uses imports so some refs won't resolve)."""
        from axion.ax_parser import parse_ax
        src = Path(__file__).resolve().parent.parent / "examples" / "ecommerce" / "src" / "checkout.ax"
        if not src.exists():
            self.skipTest("checkout.ax not found")
        ax = parse_ax(src.read_text())
        result = type_check(ax)
        # We expect no errors (unresolved cross-module calls just return 'any')
        self.assertTrue(result.ok, result.summary())


if __name__ == "__main__":
    unittest.main()
