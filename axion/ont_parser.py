"""Parser for Axion .ont files."""
from __future__ import annotations

from .ast_nodes import Ontology, OntCategory, OntEntry


class OntParseError(Exception):
    def __init__(self, message: str, line_num: int = 0):
        self.line_num = line_num
        super().__init__(f"Line {line_num}: {message}" if line_num else message)


def parse_ont(source: str) -> Ontology:
    """Parse a .ont file into an Ontology."""
    lines = source.splitlines()
    categories: dict[str, OntCategory] = {}
    current_cat: OntCategory | None = None

    for i, raw_line in enumerate(lines, 1):
        line = raw_line.rstrip()
        stripped = line.strip()

        if not stripped or stripped.startswith("#"):
            continue

        if stripped.startswith("@"):
            cat_name = stripped[1:].strip()
            current_cat = OntCategory(name=cat_name)
            categories[cat_name] = current_cat
            continue

        if current_cat is None:
            raise OntParseError(f"Entry outside category: {stripped}", i)

        if ":" not in stripped:
            raise OntParseError(f"Expected 'short: expansion', got: {stripped}", i)

        short, expansion = stripped.split(":", 1)
        short = short.strip()
        expansion = expansion.strip()

        # Extract a callable signature from the expansion for transpilation
        signature = _extract_signature(expansion)

        entry = OntEntry(short=short, expansion=expansion, signature=signature)
        current_cat.entries[short] = entry

    return Ontology(categories=categories)


def _extract_signature(expansion: str) -> str:
    """Extract callable signature from expansion text.

    Examples:
        'stdout(str) -> void' -> 'stdout'
        'format(str, ..args) -> str' -> 'format'
        '(num, num) -> num' -> ''
    """
    expansion = expansion.strip()
    paren_idx = expansion.find("(")
    if paren_idx <= 0:
        return ""
    return expansion[:paren_idx].strip()
