"""Parser for Axion .spec files."""
from __future__ import annotations

from .ast_nodes import SpecModule, SpecFn, SpecParam


class SpecParseError(Exception):
    def __init__(self, message: str, line_num: int = 0):
        self.line_num = line_num
        super().__init__(f"Line {line_num}: {message}" if line_num else message)


def parse_spec(source: str) -> SpecModule:
    """Parse a .spec file into a SpecModule."""
    lines = source.splitlines()
    module_name = ""
    functions: dict[str, SpecFn] = {}

    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        stripped = line.strip()

        if not stripped or stripped.startswith("#"):
            i += 1
            continue

        if stripped.startswith("@module "):
            module_name = stripped[len("@module "):].strip()
            i += 1
            continue

        if stripped.startswith("@") and not stripped.startswith("@module"):
            ref = stripped[1:].strip()
            i += 1
            if i >= len(lines):
                raise SpecParseError(f"Expected fn declaration after @{ref}", i)

            fn_line = lines[i].strip()
            if not fn_line.startswith("fn "):
                raise SpecParseError(f"Expected 'fn' after @{ref}, got: {fn_line}", i + 1)

            fn = _parse_fn_sig(ref, fn_line, i + 1)

            i += 1
            # Parse optional pre/post/desc lines
            while i < len(lines):
                indent_line = lines[i].rstrip()
                s = indent_line.strip()
                if not s:
                    i += 1
                    continue
                if s.startswith("pre: "):
                    fn.preconditions.append(s[5:].strip())
                elif s.startswith("post: "):
                    fn.postconditions.append(s[6:].strip())
                elif s.startswith("desc: "):
                    desc = s[6:].strip()
                    if desc.startswith('"') and desc.endswith('"'):
                        desc = desc[1:-1]
                    fn.description = desc
                else:
                    break
                i += 1

            functions[ref] = fn
            continue

        raise SpecParseError(f"Unexpected line: {stripped}", i + 1)

    if not module_name:
        raise SpecParseError("Missing @module declaration")

    return SpecModule(name=module_name, functions=functions)


def _parse_fn_sig(ref: str, line: str, line_num: int) -> SpecFn:
    """Parse 'fn name(params) -> return_type'."""
    rest = line[3:].strip()

    try:
        paren_open = rest.index("(")
    except ValueError:
        raise SpecParseError(f"Missing '(' in fn signature: {line}", line_num)
    name = rest[:paren_open].strip()
    try:
        paren_close = rest.index(")")
    except ValueError:
        raise SpecParseError(f"Missing ')' in fn signature: {line}", line_num)
    params_str = rest[paren_open + 1:paren_close].strip()

    params: list[SpecParam] = []
    if params_str:
        for p in params_str.split(","):
            p = p.strip()
            if ":" not in p:
                raise SpecParseError(f"Invalid param '{p}' in fn {name}", line_num)
            pname, ptype = p.split(":", 1)
            params.append(SpecParam(name=pname.strip(), type=ptype.strip()))

    try:
        arrow_idx = rest.index("->", paren_close)
    except ValueError:
        raise SpecParseError(f"Missing '->' in fn signature: {line}", line_num)
    return_type = rest[arrow_idx + 2:].strip()

    return SpecFn(ref=ref, name=name, params=params, return_type=return_type)
