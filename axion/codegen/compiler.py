"""Compile Axion AST to stack-based IR."""
from __future__ import annotations

from typing import Optional

from ..ast_nodes import (
    AxModule, AxFnDef, AxBlock, AxLiteral, AxRef, AxOntCall, AxFnCall,
    AxBinOp, AxTernary, AxAssign, AxVar, AxIfBlock, AxReturn,
    AxForLoop, AxWhileLoop, SpecModule,
)
from .ir import IRModule, IRFunction, IRInst, Op


class CompileError(Exception):
    pass


class _FnCompiler:
    """Compiles a single Axion function to IR instructions."""

    def __init__(self, fn: AxFnDef, module: AxModule, string_table: list[str]):
        self.fn = fn
        self.module = module
        self.strings = string_table
        self.instructions: list[IRInst] = []
        self.locals: dict[str, int] = {}  # name -> local index
        self.next_local = 0
        self._label_counter = 0

    def _alloc_local(self, name: str) -> int:
        if name not in self.locals:
            self.locals[name] = self.next_local
            self.next_local += 1
        return self.locals[name]

    def _add_string(self, s: str) -> int:
        # Deduplicate
        for i, existing in enumerate(self.strings):
            if existing == s:
                return i
        idx = len(self.strings)
        self.strings.append(s)
        return idx

    def _emit(self, op: Op, operand=None, operand2=None):
        self.instructions.append(IRInst(op, operand, operand2))

    def _new_label(self) -> int:
        """Return a unique label id (just an int used as jump target placeholder)."""
        self._label_counter += 1
        return self._label_counter

    def _current_pos(self) -> int:
        return len(self.instructions)

    def _patch_jump(self, inst_idx: int, target: int):
        """Patch a jump instruction's operand to point to target."""
        self.instructions[inst_idx].operand = target

    def compile(self) -> IRFunction:
        self._compile_block(self.fn.body, is_top=True)
        return IRFunction(
            name=self.fn.ref,
            param_count=len(self.fn.param_types),
            locals_count=self.next_local,
            instructions=self.instructions,
        )

    def _compile_block(self, block: AxBlock, is_top: bool = False):
        for stmt in block.statements:
            if isinstance(stmt, AxAssign):
                self._compile_expr(stmt.value)
                idx = self._alloc_local(stmt.name)
                self._emit(Op.STORE_LOCAL, idx)
            else:
                self._compile_expr(stmt)
                # Statement result is discarded -- always pop
                self._emit(Op.POP)

        if block.return_expr is not None:
            self._compile_expr(block.return_expr)
            if is_top:
                if self.fn.return_type == "v":
                    # Void function: discard expression result, return 0
                    self._emit(Op.POP)
                    self._emit(Op.PUSH_INT, 0)
                self._emit(Op.RET)

    def _compile_expr(self, expr):
        if isinstance(expr, AxLiteral):
            if expr.kind == "num":
                self._emit(Op.PUSH_INT, int(expr.value))
            elif expr.kind == "str":
                idx = self._add_string(expr.value)
                self._emit(Op.PUSH_STR, idx)
            elif expr.kind == "bool":
                self._emit(Op.PUSH_INT, 1 if expr.value in ("true", "True", "1") else 0)
            return

        if isinstance(expr, AxRef):
            self._emit(Op.PUSH_PARAM, expr.index)
            return

        if isinstance(expr, AxVar):
            if expr.name in self.locals:
                self._emit(Op.PUSH_LOCAL, self.locals[expr.name])
            else:
                raise CompileError(f"Undefined variable: {expr.name}")
            return

        if isinstance(expr, AxBinOp):
            self._compile_expr(expr.left)
            self._compile_expr(expr.right)
            op_map = {
                "+": Op.ADD, "-": Op.SUB, "*": Op.MUL,
                "/": Op.DIV, "%": Op.MOD,
                "==": Op.CMP_EQ, "!=": Op.CMP_NE,
                "<": Op.CMP_LT, ">": Op.CMP_GT,
                "<=": Op.CMP_LE, ">=": Op.CMP_GE,
            }
            if expr.op not in op_map:
                raise CompileError(f"Unknown operator: {expr.op}")
            self._emit(op_map[expr.op])
            return

        if isinstance(expr, AxTernary):
            self._compile_expr(expr.cond)
            jmp_else = self._current_pos()
            self._emit(Op.JMP_IF_ZERO, 0)  # placeholder
            self._compile_expr(expr.then_expr)
            jmp_end = self._current_pos()
            self._emit(Op.JMP, 0)  # placeholder
            else_target = self._current_pos()
            self._patch_jump(jmp_else, else_target)
            self._compile_expr(expr.else_expr)
            end_target = self._current_pos()
            self._patch_jump(jmp_end, end_target)
            return

        if isinstance(expr, AxFnCall):
            for arg in expr.args:
                self._compile_expr(arg)
            self._emit(Op.CALL, expr.ref, len(expr.args))
            return

        if isinstance(expr, AxOntCall):
            self._compile_ont_call(expr)
            return

        if isinstance(expr, AxReturn):
            if expr.value is not None:
                self._compile_expr(expr.value)
            else:
                self._emit(Op.PUSH_INT, 0)
            self._emit(Op.RET)
            return

        if isinstance(expr, AxIfBlock):
            self._compile_expr(expr.cond)
            jmp_else = self._current_pos()
            self._emit(Op.JMP_IF_ZERO, 0)
            self._compile_block(expr.then_body)
            if expr.else_body:
                jmp_end = self._current_pos()
                self._emit(Op.JMP, 0)
                else_target = self._current_pos()
                self._patch_jump(jmp_else, else_target)
                self._compile_block(expr.else_body)
                end_target = self._current_pos()
                self._patch_jump(jmp_end, end_target)
            else:
                end_target = self._current_pos()
                self._patch_jump(jmp_else, end_target)
            return

        raise CompileError(f"Unsupported expression type: {type(expr).__name__}")

    def _compile_ont_call(self, call: AxOntCall):
        path = call.path

        if path == "io.print":
            # Single arg print: determine type and call appropriate native
            if len(call.args) == 1:
                arg = call.args[0]
                self._compile_expr(arg)
                if self._expr_is_string(arg):
                    self._emit(Op.CALL_NATIVE, "print_str")
                elif self._expr_is_int(arg):
                    self._emit(Op.CALL_NATIVE, "print_int")
                else:
                    self._emit(Op.CALL_NATIVE, "print_str")
            elif len(call.args) == 0:
                self._emit(Op.CALL_NATIVE, "print_nl")
            else:
                # Multi-arg: print first, then rest
                for arg in call.args:
                    self._compile_expr(arg)
                    if self._expr_is_string(arg):
                        self._emit(Op.CALL_NATIVE, "print_str")
                    else:
                        self._emit(Op.CALL_NATIVE, "print_int")
            return

        if path == "str.fmt":
            if len(call.args) >= 2:
                # Push format string first, then args
                self._compile_expr(call.args[0])
                for arg in call.args[1:]:
                    self._compile_expr(arg)
                    if self._expr_is_int(arg):
                        self._emit(Op.STR_FMT, "int", None)
                    else:
                        self._emit(Op.STR_FMT, "str", None)
                return
            if len(call.args) == 1:
                self._compile_expr(call.args[0])
                return
            self._emit(Op.PUSH_STR, self._add_string(""))
            return

        if path == "str.cat":
            if len(call.args) == 0:
                self._emit(Op.PUSH_STR, self._add_string(""))
                return
            self._compile_expr(call.args[0])
            for arg in call.args[1:]:
                self._compile_expr(arg)
                self._emit(Op.STR_CAT)
            return

        if path == "str.len":
            if call.args:
                self._compile_expr(call.args[0])
                self._emit(Op.STR_LEN)
            else:
                self._emit(Op.PUSH_INT, 0)
            return

        # Fallback: unsupported ontology call
        raise CompileError(f"Unsupported ontology call: O.{path}")

    def _expr_is_string(self, expr) -> bool:
        if isinstance(expr, AxLiteral) and expr.kind == "str":
            return True
        if isinstance(expr, AxOntCall) and expr.path in ("str.fmt", "str.cat"):
            return True
        if isinstance(expr, AxFnCall):
            fn = self.module.functions.get(expr.ref)
            if fn and fn.return_type == "s":
                return True
        return False

    def _expr_is_int(self, expr) -> bool:
        if isinstance(expr, AxLiteral) and expr.kind == "num":
            return True
        if isinstance(expr, AxBinOp):
            return True
        if isinstance(expr, AxFnCall):
            fn = self.module.functions.get(expr.ref)
            if fn and fn.return_type == "i":
                return True
        return False


def compile_to_ir(ax: AxModule, spec: Optional[SpecModule] = None) -> IRModule:
    """Compile Axion AST to stack-based IR."""
    module = IRModule()

    for ref, fn in ax.functions.items():
        compiler = _FnCompiler(fn, ax, module.strings)
        ir_fn = compiler.compile()
        module.functions.append(ir_fn)
        # String table is shared via reference
        module.strings = compiler.strings

    return module
