"""Axion search tools: grep, refs, and index commands.

These tools understand #D dictionary headers, so searching for O.http.ok
will find files that alias it as T, A, etc.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path


def parse_d_headers(source: str) -> dict[str, str]:
    """Parse #D headers from source, returning {alias: expansion}."""
    aliases: dict[str, str] = {}
    for line in source.split("\n"):
        stripped = line.strip()
        if not stripped.startswith("#D "):
            if stripped and not stripped.startswith("#D"):
                break
            continue
        rest = stripped[3:]
        for pair in rest.split():
            if "=" not in pair:
                continue
            eq = pair.index("=")
            alias = pair[:eq]
            expansion = pair[eq + 1:]
            if alias and expansion:
                aliases[alias] = expansion
    return aliases


def expand_source(source: str, aliases: dict[str, str]) -> list[str]:
    """Expand aliases in source lines (skip #D lines). Returns expanded lines
    with same indexing as original (1:1 mapping)."""
    lines = source.split("\n")
    expanded = []
    # Sort by alias length descending to avoid partial replacements
    sorted_aliases = sorted(aliases.items(), key=lambda x: -len(x[0]))
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#D "):
            expanded.append(line)
            continue
        exp_line = line
        for alias, expansion in sorted_aliases:
            # Word-boundary aware replacement
            exp_line = re.sub(r'\b' + re.escape(alias) + r'\b', expansion, exp_line)
        expanded.append(exp_line)
    return expanded


def collect_ax_files(directory: Path) -> list[Path]:
    """Recursively find all .ax files."""
    if not directory.exists():
        return []
    return sorted(directory.rglob("*.ax"))


def grep_ax(pattern: str, directory: Path, fmt: str = "both") -> str:
    """Search expanded .ax sources for pattern, showing both compact and expanded forms."""
    files = collect_ax_files(directory)
    if not files:
        return f"No .ax files found in {directory}"

    regex = re.compile(pattern)
    output_parts = []

    for fpath in files:
        source = fpath.read_text(encoding="utf-8", errors="replace")
        aliases = parse_d_headers(source)
        orig_lines = source.split("\n")
        expanded_lines = expand_source(source, aliases)

        file_matches = []
        for i, (orig, exp) in enumerate(zip(orig_lines, expanded_lines)):
            lineno = i + 1
            stripped_orig = orig.strip()
            if stripped_orig.startswith("#D "):
                continue
            # Search in expanded line
            if regex.search(exp):
                file_matches.append((lineno, orig, exp))

        if not file_matches:
            continue

        rel = fpath.relative_to(directory) if fpath.is_relative_to(directory) else fpath
        parts = [f"\n{rel}:"]

        # Show relevant #D entries
        relevant_aliases = {}
        for alias, expansion in aliases.items():
            if regex.search(expansion):
                relevant_aliases[alias] = expansion
        if relevant_aliases:
            d_str = " ".join(f"{a}={e}" for a, e in relevant_aliases.items())
            parts.append(f"  #D: {d_str}")

        for lineno, orig, exp in file_matches:
            orig_s = orig.strip()
            exp_s = exp.strip()
            if fmt in ("compact", "both"):
                parts.append(f"  {lineno}: {orig_s}")
            if fmt in ("expanded", "both") and orig_s != exp_s:
                parts.append(f"     \u2192 {exp_s}")

        output_parts.append("\n".join(parts))

    if not output_parts:
        return f"No matches for '{pattern}' in {directory}"
    return "\n".join(output_parts)


def refs_ax(ref_name: str, directory: Path) -> str:
    """Find all references to @ref_name across .ax files."""
    files = collect_ax_files(directory)
    if not files:
        return f"No .ax files found in {directory}"

    # Normalize: ensure it starts with @
    if not ref_name.startswith("@"):
        ref_name = "@" + ref_name

    pattern = re.compile(re.escape(ref_name) + r'\b')
    output_parts = []

    for fpath in files:
        source = fpath.read_text(encoding="utf-8", errors="replace")
        lines = source.split("\n")
        file_matches = []

        for i, line in enumerate(lines):
            lineno = i + 1
            stripped = line.strip()
            # Skip definition lines (lines that start with the ref as a label)
            if stripped == ref_name:
                continue
            if pattern.search(line):
                file_matches.append((lineno, stripped))

        if not file_matches:
            continue

        rel = fpath.relative_to(directory) if fpath.is_relative_to(directory) else fpath
        parts = [f"\n{rel}:"]
        for lineno, text in file_matches:
            parts.append(f"  {lineno}: {text}")
        output_parts.append("\n".join(parts))

    if not output_parts:
        return f"No references to '{ref_name}' in {directory}"
    return "\n".join(output_parts)


def index_ax(directory: Path) -> str:
    """Build a reverse index: expansion -> [(file, alias)] across all .ax files."""
    files = collect_ax_files(directory)
    if not files:
        return f"No .ax files found in {directory}"

    # expansion -> list of (relative_path, alias)
    index: dict[str, list[tuple[str, str]]] = {}

    for fpath in files:
        source = fpath.read_text(encoding="utf-8", errors="replace")
        aliases = parse_d_headers(source)
        rel = str(fpath.relative_to(directory) if fpath.is_relative_to(directory) else fpath)
        for alias, expansion in aliases.items():
            index.setdefault(expansion, []).append((rel, alias))

    if not index:
        return f"No #D aliases found in {directory}"

    parts = []
    for expansion in sorted(index.keys()):
        entries = index[expansion]
        parts.append(f"\n{expansion}:")
        for rel_path, alias in sorted(entries):
            parts.append(f"  {rel_path:<40} \u2192 {alias}")

    return "\n".join(parts)


def register_search_commands(sub):
    """Register grep, refs, and index subcommands."""
    # -- grep --
    p_grep = sub.add_parser("grep", help="#D-aware code search across .ax files")
    p_grep.add_argument("pattern", help="Regex pattern to search for")
    p_grep.add_argument("directory", nargs="?", default=".", help="Directory to search (default: .)")
    p_grep.add_argument("--expanded", action="store_true", help="Show only expanded form")
    p_grep.add_argument("--format", dest="fmt", default="both",
                        choices=["compact", "expanded", "both"],
                        help="Output format (default: both)")

    # -- refs --
    p_refs = sub.add_parser("refs", help="Find all references to a function")
    p_refs.add_argument("ref_name", help="Reference name (e.g. @create)")
    p_refs.add_argument("directory", nargs="?", default=".", help="Directory to search (default: .)")

    # -- index --
    p_index = sub.add_parser("index", help="Show #D alias map across a project")
    p_index.add_argument("directory", nargs="?", default=".", help="Directory to index (default: .)")


def cmd_grep(args) -> int:
    fmt = getattr(args, "fmt", "both")
    if getattr(args, "expanded", False):
        fmt = "expanded"
    result = grep_ax(args.pattern, Path(args.directory), fmt=fmt)
    print(result)
    return 0


def cmd_refs(args) -> int:
    result = refs_ax(args.ref_name, Path(args.directory))
    print(result)
    return 0


def cmd_index(args) -> int:
    result = index_ax(Path(args.directory))
    print(result)
    return 0
