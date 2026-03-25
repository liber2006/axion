"""Stack-based intermediate representation for Axion native codegen."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto


class Op(Enum):
    # Stack operations
    PUSH_INT = auto()
    PUSH_STR = auto()
    PUSH_LOCAL = auto()
    STORE_LOCAL = auto()
    PUSH_PARAM = auto()
    POP = auto()
    DUP = auto()

    # Arithmetic
    ADD = auto()
    SUB = auto()
    MUL = auto()
    DIV = auto()
    MOD = auto()
    NEG = auto()

    # Comparison (push 1 or 0)
    CMP_EQ = auto()
    CMP_NE = auto()
    CMP_LT = auto()
    CMP_GT = auto()
    CMP_LE = auto()
    CMP_GE = auto()

    # Control flow
    JMP = auto()
    JMP_IF_ZERO = auto()
    JMP_IF_NONZERO = auto()

    # Functions
    CALL = auto()
    CALL_NATIVE = auto()
    RET = auto()

    # String operations
    STR_FMT = auto()
    STR_CAT = auto()
    STR_LEN = auto()


@dataclass
class IRInst:
    op: Op
    operand: int | str | None = None
    operand2: int | str | None = None  # second operand for some ops

    def __repr__(self) -> str:
        parts = [self.op.name]
        if self.operand is not None:
            parts.append(repr(self.operand))
        if self.operand2 is not None:
            parts.append(repr(self.operand2))
        return " ".join(parts)


@dataclass
class IRFunction:
    name: str
    param_count: int
    locals_count: int = 0
    instructions: list[IRInst] = field(default_factory=list)


@dataclass
class IRModule:
    functions: list[IRFunction] = field(default_factory=list)
    strings: list[str] = field(default_factory=list)

    def dump(self) -> str:
        """Pretty-print the IR for debugging."""
        lines = []
        lines.append(f"=== IR Module ({len(self.functions)} functions, {len(self.strings)} strings) ===")
        for i, s in enumerate(self.strings):
            lines.append(f"  str[{i}] = {s!r}")
        for fn in self.functions:
            lines.append(f"\nfn {fn.name} (params={fn.param_count}, locals={fn.locals_count}):")
            for j, inst in enumerate(fn.instructions):
                lines.append(f"  {j:4d}: {inst}")
        return "\n".join(lines)
