"""Parser for Axion .log files."""
from __future__ import annotations

import re

from .ast_nodes import LogModule, LogEntry


class LogParseError(Exception):
    def __init__(self, message: str, line_num: int = 0):
        self.line_num = line_num
        super().__init__(f"Line {line_num}: {message}" if line_num else message)


def parse_log(source: str) -> LogModule:
    """Parse a .log file into a LogModule."""
    lines = source.splitlines()
    entries: dict[str, LogEntry] = {}
    current: LogEntry | None = None

    for i, raw_line in enumerate(lines, 1):
        line = raw_line.rstrip()
        stripped = line.strip()

        if not stripped or stripped.startswith("#"):
            continue

        if stripped.startswith("@"):
            # Parse: @ref var=name var=name ...
            parts = stripped.split()
            ref = parts[0][1:]
            var_names: dict[str, str] = {}
            for part in parts[1:]:
                if "=" in part:
                    var, name = part.split("=", 1)
                    var_names[var.strip()] = name.strip()
            current = LogEntry(ref=ref, var_names=var_names)
            entries[ref] = current
            continue

        if current is None:
            raise LogParseError(f"Entry outside @ref block: {stripped}", i)

        if ":" not in stripped:
            raise LogParseError(f"Expected 'key: value', got: {stripped}", i)

        key, value = stripped.split(":", 1)
        key = key.strip()
        value = value.strip()

        if key == "approach":
            current.rationale = value
        elif key == "alt":
            current.alternatives.append(value)
        elif key == "note":
            # Append note to rationale
            if current.rationale:
                current.rationale += f" [{value}]"
            else:
                current.rationale = value
        else:
            raise LogParseError(f"Unknown key '{key}' in @{current.ref}", i)

    return LogModule(entries=entries)
