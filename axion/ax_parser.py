"""Recursive descent parser for Axion .ax files."""
from __future__ import annotations

import re

from .ast_nodes import (
    AxModule, AxFnDef, AxBlock, AxLiteral, AxRef, AxOntCall,
    AxFnCall, AxBinOp, AxTernary, AxAssign, AxVar,
    AxImport, AxStructDef, AxStructNew, AxFieldAccess, AxIndex,
    AxListLiteral, AxDictLiteral, AxForLoop, AxWhileLoop, AxMatch,
    AxIfBlock, AxTryExpr, AxPipe, AxReturn, AxLambda,
    AxExternDecl, AxInlineC,
)


class AxParseError(Exception):
    def __init__(self, message: str, pos: int = 0, line: int = 0, col: int = 0,
                 source: str = "", filename: str = ""):
        self.message = message
        self.pos = pos
        self.line = line
        self.col = col
        self.source = source
        self.filename = filename
        super().__init__(self.format_error())

    def format_error(self) -> str:
        if not self.source or self.line == 0:
            return f"error: {self.message} (position {self.pos})"

        lines = self.source.splitlines()
        if self.line <= len(lines):
            src_line = lines[self.line - 1]
            pointer = " " * self.col + "^"
            fname = self.filename or "<input>"
            return (
                f"error: {self.message}\n"
                f"  --> {fname}:{self.line}:{self.col}\n"
                f"   |\n"
                f"{self.line:3d} | {src_line}\n"
                f"   | {pointer}"
            )
        return f"error: {self.message}"


# ── Tokenizer ────────────────────────────────────────────

class Token:
    __slots__ = ("kind", "value", "pos", "line", "col")

    def __init__(self, kind: str, value: str, pos: int, line: int = 0, col: int = 0):
        self.kind = kind
        self.value = value
        self.pos = pos
        self.line = line
        self.col = col

    def __repr__(self) -> str:
        return f"Token({self.kind}, {self.value!r}, {self.pos})"


_KEYWORDS = frozenset()

_TWO_CHAR_OPS = {"==", "!=", "<=", ">=", "->", "|>", "&&", "||"}
_ONE_CHAR_OPS = set("+-*/%=<>(){},.;?:[]!")


def _build_line_col_map(source: str) -> list[tuple[int, int]]:
    """Build a mapping from character offset to (line, col), both 1-based line, 0-based col."""
    line = 1
    col = 0
    result = []
    for ch in source:
        result.append((line, col))
        if ch == '\n':
            line += 1
            col = 0
        else:
            col += 1
    return result


def tokenize(source: str) -> list[Token]:
    """Tokenize an .ax function body or top-level."""
    tokens: list[Token] = []
    i = 0
    n = len(source)
    lc_map = _build_line_col_map(source)

    def _lc(pos: int) -> tuple[int, int]:
        if pos < len(lc_map):
            return lc_map[pos]
        if lc_map:
            return lc_map[-1]
        return (1, 0)

    while i < n:
        c = source[i]

        # whitespace
        if c in " \t\r\n":
            i += 1
            continue

        # comment
        if c == '#':
            while i < n and source[i] != '\n':
                i += 1
            continue

        # string literal
        if c == '"':
            j = i + 1
            while j < n and source[j] != '"':
                if source[j] == '\\':
                    j += 1  # skip escaped char
                j += 1
            if j >= n:
                ln, co = _lc(i)
                raise AxParseError("Unterminated string literal", i, ln, co)
            ln, co = _lc(i)
            tokens.append(Token("STR", source[i + 1:j], i, ln, co))
            i = j + 1
            continue

        # number
        if c.isdigit() or (c == '-' and i + 1 < n and source[i + 1].isdigit()
                           and (not tokens or (tokens[-1].kind == "OP"
                                and tokens[-1].value not in (")", "]", "}")))):
            j = i
            if c == '-':
                j += 1
            while j < n and (source[j].isdigit() or source[j] == '.'):
                j += 1
            ln, co = _lc(i)
            tokens.append(Token("NUM", source[i:j], i, ln, co))
            i = j
            continue

        # backslash (lambda)
        if c == '\\':
            ln, co = _lc(i)
            tokens.append(Token("OP", "\\", i, ln, co))
            i += 1
            continue

        # two-char operator
        if i + 1 < n and source[i:i + 2] in _TWO_CHAR_OPS:
            ln, co = _lc(i)
            tokens.append(Token("OP", source[i:i + 2], i, ln, co))
            i += 2
            continue

        # one-char operator/punctuation
        if c in _ONE_CHAR_OPS:
            ln, co = _lc(i)
            tokens.append(Token("OP", c, i, ln, co))
            i += 1
            continue

        # @ reference
        if c == '@':
            j = i + 1
            while j < n and (source[j].isalnum() or source[j] == '_'):
                j += 1
            ln, co = _lc(i)
            tokens.append(Token("REF", source[i + 1:j], i, ln, co))
            i = j
            continue

        # __C("...") inline C — tokenize as special ID
        if source[i:i+3] == '__C':
            ln, co = _lc(i)
            tokens.append(Token("ID", "__C", i, ln, co))
            i += 3
            continue

        # identifier (includes O.cat.entry, N.ref, a0, variable names)
        if c.isalpha() or c == '_':
            j = i
            # Special handling for N. prefix (struct new)
            if c == 'N' and i + 1 < n and source[i + 1] == '.':
                j = i + 2
                while j < n and (source[j].isalnum() or source[j] == '_'):
                    j += 1
                ln, co = _lc(i)
                tokens.append(Token("STRUCTNEW", source[i + 2:j], i, ln, co))
                i = j
                continue
            # Special handling for O. prefix (ontology) - consume dots
            if c == 'O' and i + 1 < n and source[i + 1] == '.':
                j = i
                while j < n and (source[j].isalnum() or source[j] in '_.'):
                    j += 1
                word = source[i:j]
                ln, co = _lc(i)
                tokens.append(Token("ID", word, i, ln, co))
                i = j
                continue
            while j < n and (source[j].isalnum() or source[j] == '_'):
                j += 1
            # Check if followed by dot (module.method pattern)
            word = source[i:j]
            if j < n and source[j] == '.' and not (word in ('true', 'false')):
                # Consume dotted identifier (e.g. store.find_one)
                while j < n and source[j] == '.':
                    j += 1  # skip dot
                    while j < n and (source[j].isalnum() or source[j] == '_'):
                        j += 1
            word = source[i:j]
            ln, co = _lc(i)
            tokens.append(Token("ID", word, i, ln, co))
            i = j
            continue

        ln, co = _lc(i)
        raise AxParseError(f"Unexpected character: {c!r}", i, ln, co)

    return tokens


# ── Parser ───────────────────────────────────────────────

class Parser:
    def __init__(self, tokens: list[Token], source: str = "", filename: str = ""):
        self.tokens = tokens
        self.pos = 0
        self.source = source
        self.filename = filename

    def peek(self) -> Token | None:
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return None

    def advance(self) -> Token:
        t = self.tokens[self.pos]
        self.pos += 1
        return t

    def _error(self, message: str, token: Token | None = None) -> AxParseError:
        if token:
            return AxParseError(message, token.pos, token.line, token.col,
                                self.source, self.filename)
        return AxParseError(message, source=self.source, filename=self.filename)

    def expect(self, kind: str, value: str | None = None) -> Token:
        t = self.peek()
        if t is None:
            raise self._error(f"Expected '{value or kind}' but found end of input")
        if t.kind != kind or (value is not None and t.value != value):
            raise self._error(
                f"Expected '{value or kind}' but found '{t.value}'", t)
        return self.advance()

    def match(self, kind: str, value: str | None = None) -> Token | None:
        t = self.peek()
        if t and t.kind == kind and (value is None or t.value == value):
            return self.advance()
        return None

    # ── Expression parsing (precedence climbing) ─────────

    def parse_expr(self) -> object:
        return self.parse_ternary()

    def parse_ternary(self) -> object:
        expr = self.parse_pipe()
        if self.match("OP", "?"):
            then_expr = self.parse_expr()
            self.expect("OP", ":")
            else_expr = self.parse_expr()
            return AxTernary(cond=expr, then_expr=then_expr, else_expr=else_expr)
        return expr

    def parse_pipe(self) -> object:
        expr = self.parse_logical_or()
        while self.match("OP", "|>"):
            fn = self.parse_logical_or()
            expr = AxPipe(value=expr, fn=fn)
        return expr

    def parse_logical_or(self) -> object:
        left = self.parse_logical_and()
        while True:
            t = self.peek()
            if t and t.kind == "OP" and t.value == "||":
                self.advance()
                right = self.parse_logical_and()
                left = AxBinOp(op="||", left=left, right=right)
            else:
                break
        return left

    def parse_logical_and(self) -> object:
        left = self.parse_comparison()
        while True:
            t = self.peek()
            if t and t.kind == "OP" and t.value == "&&":
                self.advance()
                right = self.parse_comparison()
                left = AxBinOp(op="&&", left=left, right=right)
            else:
                break
        return left

    def parse_comparison(self) -> object:
        left = self.parse_additive()
        while True:
            t = self.peek()
            if t and t.kind == "OP" and t.value in ("==", "!=", "<", ">", "<=", ">="):
                op = self.advance().value
                right = self.parse_additive()
                left = AxBinOp(op=op, left=left, right=right)
            else:
                break
        return left

    def parse_additive(self) -> object:
        left = self.parse_multiplicative()
        while True:
            t = self.peek()
            if t and t.kind == "OP" and t.value in ("+", "-"):
                op = self.advance().value
                right = self.parse_multiplicative()
                left = AxBinOp(op=op, left=left, right=right)
            else:
                break
        return left

    def parse_multiplicative(self) -> object:
        left = self.parse_unary()
        while True:
            t = self.peek()
            if t and t.kind == "OP" and t.value in ("*", "/", "%"):
                op = self.advance().value
                right = self.parse_unary()
                left = AxBinOp(op=op, left=left, right=right)
            else:
                break
        return left

    def parse_unary(self) -> object:
        t = self.peek()
        if t and t.kind == "OP" and t.value == "!":
            self.advance()
            operand = self.parse_unary()
            # !x  →  x == false  (logical not)
            return AxBinOp(op="==", left=operand, right=AxLiteral(value="false", kind="bool"))
        if t and t.kind == "OP" and t.value == "-":
            # Check if it's unary minus (not binary)
            # Only treat as unary if previous token was an operator or start
            self.advance()
            operand = self.parse_unary()
            return AxBinOp(op="*", left=AxLiteral(value="-1", kind="num"), right=operand)
        return self.parse_postfix()

    def parse_postfix(self) -> object:
        """Parse call, field access, and indexing as postfix operations."""
        expr = self.parse_call()
        while True:
            t = self.peek()
            if t and t.kind == "OP" and t.value == ".":
                self.advance()
                field_tok = self.expect("ID")
                expr = AxFieldAccess(obj=expr, field=field_tok.value)
            elif t and t.kind == "OP" and t.value == "[":
                self.advance()
                index = self.parse_expr()
                self.expect("OP", "]")
                expr = AxIndex(obj=expr, index=index)
            else:
                break
        return expr

    def parse_call(self) -> object:
        """Parse atoms, and handle calls: O.x.y(args), @ref(args), N.ref(args), id(args)."""
        t = self.peek()
        if t is None:
            raise AxParseError("Unexpected end of expression")

        # Struct new: N.ref(args)
        if t.kind == "STRUCTNEW":
            ref = self.advance().value
            args = self._parse_args()
            return AxStructNew(ref=ref, args=args)

        # Ontology call: O.category.entry(args) or O.category.entry (no args)
        if t.kind == "ID" and t.value.startswith("O."):
            token = self.advance()
            parts = token.value.split(".")
            if len(parts) != 3:
                raise AxParseError(f"Invalid ontology path: {token.value}", token.pos)
            path = f"{parts[1]}.{parts[2]}"
            if self.peek() and self.peek().kind == "OP" and self.peek().value == "(":
                args = self._parse_args()
            else:
                args = []
            return AxOntCall(path=path, args=args)

        # @ref call
        if t.kind == "REF":
            ref = self.advance().value
            if self.peek() and self.peek().kind == "OP" and self.peek().value == "(":
                args = self._parse_args()
            else:
                args = []
            return AxFnCall(ref=ref, args=args)

        # Lambda: \n{expr}
        if t.kind == "OP" and t.value == "\\":
            self.advance()
            count_tok = self.expect("NUM")
            param_count = int(count_tok.value)
            self.expect("OP", "{")
            body = self.parse_block_with_assignments()
            self.expect("OP", "}")
            return AxLambda(param_count=param_count, body=body)

        # Inline C: __C("code")
        if t.kind == "ID" and t.value == "__C":
            self.advance()
            self.expect("OP", "(")
            str_tok = self.peek()
            if str_tok is None or str_tok.kind != "STR":
                raise self._error("__C() requires a string argument", str_tok)
            code = self.advance().value
            self.expect("OP", ")")
            return AxInlineC(code=code)

        # Dotted identifier as function call (e.g. store.find_one(...))
        if t.kind == "ID" and '.' in t.value and not t.value.startswith("O."):
            token = self.advance()
            if self.peek() and self.peek().kind == "OP" and self.peek().value == "(":
                args = self._parse_args()
                return AxFnCall(ref=token.value, args=args)
            # Not a call, just a dotted var
            return AxVar(name=token.value)

        # Special ID-based constructs: L, W, C, M, E, R
        if t.kind == "ID":
            # For loop: L(var,iter){body}
            if t.value == "L" and self.pos + 1 < len(self.tokens) and self.tokens[self.pos + 1].kind == "OP" and self.tokens[self.pos + 1].value == "(":
                self.advance()  # consume L
                self.expect("OP", "(")
                var_tok = self.expect("ID")
                self.expect("OP", ",")
                iter_expr = self.parse_expr()
                self.expect("OP", ")")
                self.expect("OP", "{")
                body = self.parse_block_with_assignments()
                self.expect("OP", "}")
                return AxForLoop(var=var_tok.value, iter_expr=iter_expr, body=body)

            # While loop: W(cond){body}
            if t.value == "W" and self.pos + 1 < len(self.tokens) and self.tokens[self.pos + 1].kind == "OP" and self.tokens[self.pos + 1].value == "(":
                self.advance()
                self.expect("OP", "(")
                cond = self.parse_expr()
                self.expect("OP", ")")
                self.expect("OP", "{")
                body = self.parse_block_with_assignments()
                self.expect("OP", "}")
                return AxWhileLoop(cond=cond, body=body)

            # If block: C(cond){then}:{else} or C(cond){then}
            if t.value == "C" and self.pos + 1 < len(self.tokens) and self.tokens[self.pos + 1].kind == "OP" and self.tokens[self.pos + 1].value == "(":
                self.advance()
                self.expect("OP", "(")
                cond = self.parse_expr()
                self.expect("OP", ")")
                self.expect("OP", "{")
                then_body = self.parse_block_with_assignments()
                self.expect("OP", "}")
                else_body = None
                if self.match("OP", ":"):
                    if self.peek() and self.peek().kind == "OP" and self.peek().value == "{":
                        # Check if this is a dict literal or a block
                        # Dict literal: {STR:... or {ID:... where next-next is :
                        is_dict = False
                        if self.pos + 2 < len(self.tokens):
                            t1 = self.tokens[self.pos + 1]
                            t2 = self.tokens[self.pos + 2]
                            if t1.kind == "STR" and t2.kind == "OP" and t2.value == ":":
                                is_dict = True
                        if is_dict:
                            expr = self.parse_expr()
                            else_body = AxBlock(statements=[], return_expr=expr)
                        else:
                            self.expect("OP", "{")
                            else_body = self.parse_block_with_assignments()
                            self.expect("OP", "}")
                    else:
                        # Else without braces — single expression
                        expr = self.parse_expr()
                        else_body = AxBlock(statements=[], return_expr=expr)
                return AxIfBlock(cond=cond, then_body=then_body, else_body=else_body)

            # Match: M(expr){pat:body,...}
            if t.value == "M" and self.pos + 1 < len(self.tokens) and self.tokens[self.pos + 1].kind == "OP" and self.tokens[self.pos + 1].value == "(":
                self.advance()
                self.expect("OP", "(")
                expr = self.parse_expr()
                self.expect("OP", ")")
                self.expect("OP", "{")
                arms = []
                while not (self.peek() and self.peek().kind == "OP" and self.peek().value == "}"):
                    if arms:
                        self.expect("OP", ",")
                    pat = self.parse_expr()
                    self.expect("OP", ":")
                    # Arm body: if starts with {, check dict vs block
                    if self.peek() and self.peek().kind == "OP" and self.peek().value == "{":
                        # Check if dict literal: {STR: or {ID: pattern
                        is_dict = False
                        if self.pos + 2 < len(self.tokens):
                            t1 = self.tokens[self.pos + 1]
                            t2 = self.tokens[self.pos + 2]
                            if t1.kind == "STR" and t2.kind == "OP" and t2.value == ":":
                                is_dict = True
                        if is_dict:
                            body = self.parse_block_with_assignments()
                        else:
                            self.advance()  # consume {
                            body = self.parse_block_with_assignments()
                            self.expect("OP", "}")
                    else:
                        body = self.parse_block_with_assignments()
                    arms.append((pat, body))
                self.expect("OP", "}")
                return AxMatch(expr=expr, arms=arms)

            # Error handling: E(try,catch)
            if t.value == "E" and self.pos + 1 < len(self.tokens) and self.tokens[self.pos + 1].kind == "OP" and self.tokens[self.pos + 1].value == "(":
                self.advance()
                self.expect("OP", "(")
                try_expr = self.parse_expr()
                self.expect("OP", ",")
                catch_expr = self.parse_expr()
                self.expect("OP", ")")
                return AxTryExpr(try_expr=try_expr, catch_expr=catch_expr)

            # Return: R expr
            if t.value == "R" and self.pos + 1 < len(self.tokens) and (
                    self.tokens[self.pos + 1].kind != "OP"
                    or self.tokens[self.pos + 1].value in ("{", "[", "(", "!", "-", "@", "\\")):

                self.advance()
                value = self.parse_expr()
                return AxReturn(value=value)

        return self.parse_atom()

    def parse_atom(self) -> object:
        t = self.peek()
        if t is None:
            raise AxParseError("Unexpected end of expression")

        # String literal
        if t.kind == "STR":
            self.advance()
            return AxLiteral(value=t.value, kind="str")

        # Number literal
        if t.kind == "NUM":
            self.advance()
            return AxLiteral(value=t.value, kind="num")

        # List literal: [a, b, c]
        if t.kind == "OP" and t.value == "[":
            self.advance()
            elements = []
            if not (self.peek() and self.peek().kind == "OP" and self.peek().value == "]"):
                elements.append(self.parse_expr())
                while self.match("OP", ","):
                    elements.append(self.parse_expr())
            self.expect("OP", "]")
            return AxListLiteral(elements=elements)

        # Dict literal: {k:v, k2:v2}
        if t.kind == "OP" and t.value == "{":
            # Try to detect dict literal vs block by looking ahead
            # Dict has pattern: { expr : expr , ... }
            saved = self.pos
            try:
                self.advance()  # consume {
                # Empty dict
                if self.peek() and self.peek().kind == "OP" and self.peek().value == "}":
                    self.advance()
                    return AxDictLiteral(pairs=[])
                # Try parsing as dict
                key = self.parse_expr()
                if self.peek() and self.peek().kind == "OP" and self.peek().value == ":":
                    self.advance()
                    val = self.parse_expr()
                    pairs = [(key, val)]
                    while self.match("OP", ","):
                        k = self.parse_expr()
                        self.expect("OP", ":")
                        v = self.parse_expr()
                        pairs.append((k, v))
                    self.expect("OP", "}")
                    return AxDictLiteral(pairs=pairs)
                else:
                    # Not a dict, restore and fall through
                    self.pos = saved
            except AxParseError:
                self.pos = saved

        # Parenthesized expression
        if t.kind == "OP" and t.value == "(":
            self.advance()
            expr = self.parse_expr()
            self.expect("OP", ")")
            return expr

        # Parameter ref (a0, a1, ...) or variable
        if t.kind == "ID":
            name = t.value
            # Check for aN pattern
            if len(name) >= 2 and name[0] == 'a' and name[1:].isdigit():
                self.advance()
                return AxRef(index=int(name[1:]))
            # Boolean literals
            if name in ("true", "false"):
                self.advance()
                return AxLiteral(value=name, kind="bool")
            # Variable reference
            self.advance()
            return AxVar(name=name)

        raise AxParseError(f"Unexpected token: {t}", t.pos)

    def _parse_args(self) -> list:
        """Parse (arg, arg, ...) argument list."""
        self.expect("OP", "(")
        args: list = []
        if not (self.peek() and self.peek().kind == "OP" and self.peek().value == ")"):
            args.append(self.parse_expr())
            while self.match("OP", ","):
                args.append(self.parse_expr())
        self.expect("OP", ")")
        return args

    # ── Block parsing (statements + return expr) ─────────

    def parse_block(self) -> AxBlock:
        """Parse a block: stmt; stmt; ... expr"""
        statements: list = []

        while True:
            expr = self.parse_expr()

            # Check if semicolon follows -> this is a statement
            if self.match("OP", ";"):
                # Check if there's more to parse
                if self.peek() is None or (self.peek().kind == "OP" and self.peek().value == "}"):
                    # This was the last expression (with trailing semicolon)
                    return AxBlock(statements=statements, return_expr=expr)
                statements.append(expr)
                continue

            # No semicolon -> this is the return expression
            return AxBlock(statements=statements, return_expr=expr)

    def parse_block_with_assignments(self) -> AxBlock:
        """Parse block, detecting assignment patterns (var=expr;)."""
        statements: list = []

        while True:
            # Lookahead for assignment: ID = expr ;
            if (self.pos + 1 < len(self.tokens)
                    and self.tokens[self.pos].kind == "ID"
                    and self.tokens[self.pos + 1].kind == "OP"
                    and self.tokens[self.pos + 1].value == "="):
                name_tok = self.advance()
                self.advance()  # skip =
                value = self.parse_expr()
                assign = AxAssign(name=name_tok.value, value=value)

                if self.match("OP", ";"):
                    statements.append(assign)
                    if self.peek() is None or (self.peek().kind == "OP" and self.peek().value == "}"):
                        return AxBlock(statements=statements, return_expr=AxVar(name=name_tok.value))
                    continue
                else:
                    # assignment is the return expr (unusual but handle it)
                    return AxBlock(statements=statements, return_expr=assign)

            # Not an assignment, parse expression
            expr = self.parse_expr()

            if self.match("OP", ";"):
                if self.peek() is None or (self.peek().kind == "OP" and self.peek().value == "}"):
                    return AxBlock(statements=statements, return_expr=expr)
                statements.append(expr)
                continue

            return AxBlock(statements=statements, return_expr=expr)


# ── String Table (#S) preprocessor ───────────────────────

_STRING_TABLE_RE = re.compile(r'(\d+)="((?:[^"\\]|\\.)*)"')
_STREF_RE = re.compile(r'\$(\d+)')


class AxStringTableError(Exception):
    pass


def preprocess_string_table(source: str) -> str:
    """Expand #S string table headers at the top of an .ax file.

    Lines starting with ``#S `` at the top of the file define index=string
    pairs.  All occurrences of ``$N`` (where N is an integer) in the remaining
    source are replaced with the quoted string value, but NOT inside existing
    string literals.
    """
    lines = source.split('\n')
    table: dict[int, str] = {}
    first_non_header = 0

    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith('#S '):
            rest = stripped[3:]
            for m in _STRING_TABLE_RE.finditer(rest):
                idx = int(m.group(1))
                val = m.group(2)
                if idx in table:
                    raise AxStringTableError(
                        f"Duplicate string table index {idx}"
                    )
                table[idx] = val
            first_non_header = i + 1
        elif stripped.startswith('#D ') or stripped == '' or stripped.startswith('#'):
            if not table and stripped.startswith('#') and not stripped.startswith('#D') and not stripped.startswith('#S'):
                break
            first_non_header = i + 1
        else:
            break

    if not table:
        return source

    # Rebuild source: keep #D lines, remove #S lines
    kept_header_lines = []
    for i in range(first_non_header):
        stripped = lines[i].strip()
        if not stripped.startswith('#S '):
            kept_header_lines.append(lines[i])

    remaining_lines = lines[first_non_header:]
    remaining = '\n'.join(remaining_lines)

    # Replace $N references outside string literals
    remaining = _replace_stref_outside_strings(remaining, table)

    result_lines = kept_header_lines + [remaining] if remaining else kept_header_lines
    return '\n'.join(result_lines)


def _replace_stref_outside_strings(source: str, table: dict[int, str]) -> str:
    """Replace $N with quoted string values, only outside string literals."""
    segments: list[str] = []
    i = 0
    n = len(source)
    while i < n:
        if source[i] == '"':
            # Consume entire string literal unchanged
            j = i + 1
            while j < n and source[j] != '"':
                if source[j] == '\\':
                    j += 1
                j += 1
            segments.append(source[i:j + 1])
            i = j + 1
        else:
            start = i
            while i < n and source[i] != '"':
                i += 1
            chunk = source[start:i]
            # Replace $N references in this non-string chunk
            def _repl(m: re.Match) -> str:
                idx = int(m.group(1))
                if idx in table:
                    return f'"{table[idx]}"'
                return m.group(0)
            segments.append(_STREF_RE.sub(_repl, chunk))
    return ''.join(segments)


# ── Dynamic Dictionary (#D) preprocessor ────────────────

# Reserved single-char keywords that cannot be used as aliases
_RESERVED_KEYWORDS = frozenset("FISLWCMERNOJB")

# Alias must be 1-2 chars: first uppercase, optional second uppercase or lowercase
_ALIAS_RE = re.compile(r'^[A-Z][A-Za-z]?$')


class AxDictError(Exception):
    pass


def preprocess_dictionaries(source: str) -> str:
    """Expand #D dictionary headers at the top of an .ax file.

    Lines starting with ``#D `` at the top of the file define alias=expansion
    pairs (space-separated).  All occurrences of each alias in the remaining
    source are replaced (word-boundary aware) with its expansion.  Longer
    aliases are replaced first so that e.g. ``Ab`` is not partially replaced
    by ``A``.
    """
    lines = source.split('\n')
    aliases: dict[str, str] = {}
    first_non_d = 0

    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith('#D '):
            # Parse alias=expansion pairs
            rest = stripped[3:]
            for pair in _split_d_pairs(rest):
                if '=' not in pair:
                    continue
                eq_idx = pair.index('=')
                alias = pair[:eq_idx]
                expansion = pair[eq_idx + 1:]
                if not _ALIAS_RE.match(alias):
                    raise AxDictError(
                        f"Invalid alias '{alias}': must be 1-2 uppercase characters"
                    )
                if alias in _RESERVED_KEYWORDS:
                    raise AxDictError(
                        f"Alias '{alias}' is a reserved Axion keyword"
                    )
                aliases[alias] = expansion
            first_non_d = i + 1
        elif stripped.startswith('#S '):
            # Skip #S lines (already processed by preprocess_string_table)
            first_non_d = i + 1
        elif stripped == '' or stripped.startswith('#'):
            # Allow blank lines and regular comments between #D lines at the top
            if not aliases and stripped.startswith('#') and not stripped.startswith('#D') and not stripped.startswith('#S'):
                # Regular comment before any #D — stop looking for #D
                break
            first_non_d = i + 1
        else:
            break

    if not aliases:
        return source

    # Build the remaining source (without #D lines)
    remaining_lines = lines[first_non_d:]
    remaining = '\n'.join(remaining_lines)

    # Replace aliases, longest first, only outside string literals
    sorted_aliases = sorted(aliases.keys(), key=len, reverse=True)
    for alias in sorted_aliases:
        remaining = _replace_outside_strings(
            remaining, alias, aliases[alias]
        )

    return remaining


def _replace_outside_strings(source: str, alias: str, expansion: str) -> str:
    """Replace alias with expansion only outside of string literals."""
    pattern = re.compile(
        r'(?<![A-Za-z0-9_.])' + re.escape(alias) + r'(?![A-Za-z0-9_.])'
    )
    segments: list[str] = []
    i = 0
    n = len(source)
    while i < n:
        if source[i] == '"':
            # Consume entire string literal unchanged
            j = i + 1
            while j < n and source[j] != '"':
                if source[j] == '\\':
                    j += 1  # skip escaped char
                j += 1
            segments.append(source[i:j + 1])
            i = j + 1
        else:
            # Collect non-string content
            start = i
            while i < n and source[i] != '"':
                i += 1
            segments.append(pattern.sub(expansion, source[start:i]))
    return ''.join(segments)


def _split_d_pairs(rest: str) -> list[str]:
    """Split a #D line into alias=expansion pairs.

    Pairs are space-separated, but the expansion itself may contain spaces
    inside balanced parentheses/braces.  We split on spaces that are not
    inside parens/braces/brackets.
    """
    pairs: list[str] = []
    current: list[str] = []
    depth = 0
    for ch in rest:
        if ch in '({[':
            depth += 1
            current.append(ch)
        elif ch in ')}]':
            depth = max(0, depth - 1)
            current.append(ch)
        elif ch == ' ' and depth == 0:
            if current:
                pairs.append(''.join(current))
                current = []
        else:
            current.append(ch)
    if current:
        pairs.append(''.join(current))
    return pairs


# ── Top-level .ax parser ────────────────────────────────

def parse_ax(source: str, filename: str = "") -> AxModule:
    """Parse a .ax file into an AxModule."""
    # Expand #S string table headers before #D dictionary headers
    source = preprocess_string_table(source)
    # Expand #D dictionary headers before parsing
    source = preprocess_dictionaries(source)

    imports: list[AxImport] = []
    structs: dict[str, AxStructDef] = {}
    externs: dict[str, AxExternDecl] = {}
    functions: dict[str, AxFnDef] = {}
    lines = source.strip().splitlines()

    i = 0
    while i < len(lines):
        line = lines[i].strip()

        if not line or line.startswith("#"):
            i += 1
            continue

        # Import: I module_name or I module_name.ref1.ref2
        if line.startswith("I "):
            parts = line[2:].strip().split(".")
            module = parts[0]
            refs = parts[1:] if len(parts) > 1 else []
            imports.append(AxImport(module=module, refs=refs))
            i += 1
            continue

        if line.startswith("@"):
            ref = line[1:].strip()

            # Extern declaration: @extern <name>
            if ref.startswith("extern "):
                extern_name = ref[7:].strip()
                i += 1
                if i >= len(lines):
                    raise AxParseError(f"Expected X(...) declaration after @extern {extern_name}",
                                       source=source, filename=filename)
                x_line = lines[i].strip()
                if not x_line.startswith("X("):
                    raise AxParseError(f"Expected X(...) declaration for @extern {extern_name}, got: {x_line!r}",
                                       source=source, filename=filename)
                # Parse X(param_types)->return_type
                paren_close = x_line.index(")")
                param_str = x_line[2:paren_close]
                variadic = False
                if param_str.strip().endswith("..."):
                    variadic = True
                    param_str = param_str.rsplit("...", 1)[0].rstrip(",").rstrip()
                param_types = [t.strip() for t in param_str.split(",") if t.strip()] if param_str.strip() else []
                arrow_idx = x_line.index("->", paren_close)
                return_type = x_line[arrow_idx + 2:].strip()
                externs[extern_name] = AxExternDecl(
                    ref=extern_name, param_types=param_types,
                    return_type=return_type, c_name=extern_name,
                    variadic=variadic,
                )
                i += 1
                continue

            # Raw C block: @raw_c
            if ref == "raw_c":
                i += 1
                # raw_c is handled via __C() in function bodies, skip this marker
                continue

            i += 1
            if i >= len(lines):
                raise AxParseError(f"Expected definition after @{ref}",
                                   source=source, filename=filename)

            fn_line = lines[i].strip()

            # Struct definition: S{fields}
            if fn_line.startswith("S{"):
                brace_close = fn_line.index("}")
                fields_str = fn_line[2:brace_close]
                field_types = [t.strip() for t in fields_str.split(",") if t.strip()]
                fields = [(f"f{j}", ft) for j, ft in enumerate(field_types)]
                structs[ref] = AxStructDef(ref=ref, fields=fields)
                i += 1
                continue

            # Function definition - may span multiple lines
            # Collect lines until braces balance
            combined = fn_line
            if fn_line.startswith("F("):
                depth = sum(1 if c == '{' else (-1 if c == '}' else 0) for c in combined)
                while depth > 0 and (i + 1) < len(lines):
                    i += 1
                    extra = lines[i].strip()
                    combined += extra
                    depth += sum(1 if c == '{' else (-1 if c == '}' else 0) for c in extra)
            fn_def = _parse_fn_def(ref, combined, source, filename)
            functions[ref] = fn_def
            i += 1
            continue

        raise AxParseError(f"Unexpected line: {line!r}", source=source, filename=filename)

    return AxModule(imports=imports, structs=structs, externs=externs, functions=functions)


def _parse_fn_def(ref: str, line: str, source: str = "", filename: str = "") -> AxFnDef:
    """Parse a single function: F(types)->rtype{body}"""
    if not line.startswith("F("):
        raise AxParseError(f"Expected F(...) definition for @{ref}, got: {line!r}",
                           source=source, filename=filename)

    # Find matching paren for param types
    paren_close = line.index(")")
    param_str = line[2:paren_close]
    param_types = [t.strip() for t in param_str.split(",") if t.strip()] if param_str.strip() else []

    # Find ->
    arrow_idx = line.index("->", paren_close)
    # Find {
    brace_open = line.index("{", arrow_idx)
    return_type = line[arrow_idx + 2:brace_open].strip()

    # Find matching closing brace by counting depth, skipping strings
    depth = 1
    j = brace_open + 1
    while j < len(line) and depth > 0:
        c = line[j]
        if c == '"':
            j += 1
            while j < len(line) and line[j] != '"':
                if line[j] == '\\':
                    j += 1
                j += 1
            # j now on closing quote
        elif c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
        if depth > 0:
            j += 1
    if depth != 0:
        raise AxParseError(f"Unbalanced braces in function @{ref}",
                           source=source, filename=filename)
    brace_close = j
    body_src = line[brace_open + 1:brace_close]

    # Tokenize and parse body
    tokens = tokenize(body_src)
    parser = Parser(tokens, source, filename)
    body = parser.parse_block_with_assignments()

    return AxFnDef(ref=ref, param_types=param_types, return_type=return_type, body=body)
