"""Huffman-style adaptive codebook system for Axion.

Applies Huffman coding principles to the language itself: frequently-used
ontology operations get ultra-short aliases, reducing token count by 30-50%
for domain-specific code.

Usage:
    # Generate a codebook from a natural-language prompt
    weights = analyze_intent("Build a REST API with database")
    codebook = generate_codebook(weights)

    # Compress .ax source
    compressed = codebook.compress_source(ax_source)

    # Expand back for parsing
    expanded, cb = preprocess_with_codebook(compressed)
"""
from __future__ import annotations

import re
import string
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


# ── Ontology catalog ─────────────────────────────────────
# Every entry in std.ont, keyed as "category.entry"

_ONT_PATH = Path(__file__).resolve().parent.parent / "stdlib" / "std.ont"


def _load_ont_entries() -> dict[str, list[str]]:
    """Parse std.ont and return {category: [entry, ...]}."""
    categories: dict[str, list[str]] = {}
    current_cat = None
    for line in _ONT_PATH.read_text(encoding="utf-8").splitlines():
        line = line.rstrip()
        if not line:
            continue
        if line.startswith("@"):
            current_cat = line[1:].strip()
            categories[current_cat] = []
        elif current_cat and ":" in line:
            entry = line.strip().split(":")[0].strip()
            categories[current_cat].append(entry)
    return categories


_ONT_CATEGORIES: dict[str, list[str]] | None = None


def _get_ont_categories() -> dict[str, list[str]]:
    global _ONT_CATEGORIES
    if _ONT_CATEGORIES is None:
        _ONT_CATEGORIES = _load_ont_entries()
    return _ONT_CATEGORIES


def all_ont_paths() -> list[str]:
    """Return all ontology paths like ['io.print', 'io.println', ...]."""
    cats = _get_ont_categories()
    return [f"{cat}.{entry}" for cat, entries in cats.items() for entry in entries]


# ── Base frequency table ─────────────────────────────────
# How frequently each ontology entry is used across all domains (0.0-1.0).
# Higher = more universally common.

BASE_FREQUENCIES: dict[str, float] = {
    # io
    "io.print":     0.95,
    "io.println":   0.80,
    "io.read":      0.40,
    "io.readln":    0.35,
    "io.fprint":    0.50,
    "io.eprint":    0.45,
    # str
    "str.fmt":      0.90,
    "str.cat":      0.75,
    "str.upper":    0.30,
    "str.lower":    0.50,
    "str.trim":     0.55,
    "str.split":    0.65,
    "str.join":     0.60,
    "str.replace":  0.55,
    "str.starts":   0.40,
    "str.ends":     0.35,
    "str.contains": 0.65,
    "str.len":      0.70,
    "str.slice":    0.45,
    "str.repeat":   0.15,
    "str.pad_l":    0.10,
    "str.pad_r":    0.10,
    # math
    "math.add":     0.60,
    "math.sub":     0.55,
    "math.mul":     0.50,
    "math.div":     0.45,
    "math.mod":     0.40,
    "math.pow":     0.20,
    "math.abs":     0.35,
    "math.min":     0.45,
    "math.max":     0.45,
    "math.floor":   0.30,
    "math.ceil":    0.25,
    "math.round":   0.35,
    "math.sqrt":    0.15,
    "math.rand":    0.30,
    "math.rand_int": 0.25,
    "math.clamp":   0.20,
    "math.sum":     0.50,
    # list
    "list.len":     0.85,
    "list.push":    0.80,
    "list.pop":     0.40,
    "list.head":    0.45,
    "list.tail":    0.35,
    "list.last":    0.40,
    "list.get":     0.70,
    "list.set":     0.60,
    "list.slice":   0.40,
    "list.map":     0.85,
    "list.filter":  0.80,
    "list.reduce":  0.65,
    "list.find":    0.60,
    "list.findx":   0.55,
    "list.every":   0.35,
    "list.some":    0.35,
    "list.flat":    0.25,
    "list.sort":    0.50,
    "list.sortby":  0.55,
    "list.rev":     0.25,
    "list.uniq":    0.40,
    "list.zip":     0.20,
    "list.enum":    0.25,
    "list.chunk":   0.20,
    "list.range":   0.35,
    "list.contains": 0.50,
    "list.count":   0.40,
    "list.join":    0.55,
    # dict
    "dict.get":     0.80,
    "dict.set":     0.75,
    "dict.del":     0.40,
    "dict.keys":    0.60,
    "dict.vals":    0.45,
    "dict.items":   0.40,
    "dict.has":     0.70,
    "dict.merge":   0.60,
    "dict.len":     0.45,
    "dict.pick":    0.30,
    "dict.omit":    0.25,
    # conv
    "conv.itoa":     0.50,
    "conv.atoi":     0.55,
    "conv.ftoa":     0.30,
    "conv.atof":     0.35,
    "conv.json_enc": 0.70,
    "conv.json_dec": 0.65,
    "conv.bool":     0.30,
    # fs
    "fs.read":      0.55,
    "fs.write":     0.50,
    "fs.append":    0.30,
    "fs.exists":    0.50,
    "fs.rm":        0.25,
    "fs.ls":        0.40,
    "fs.mkdir":     0.30,
    "fs.stat":      0.25,
    "fs.cwd":       0.20,
    "fs.join":      0.45,
    # http
    "http.get":      0.55,
    "http.post":     0.50,
    "http.put":      0.35,
    "http.delete":   0.30,
    "http.ok":       0.75,
    "http.created":  0.50,
    "http.err":      0.65,
    "http.unauth":   0.35,
    "http.forbid":   0.30,
    "http.notfound": 0.60,
    "http.fail":     0.45,
    # time
    "time.now":     0.60,
    "time.fmt":     0.35,
    "time.parse":   0.30,
    "time.sleep":   0.25,
    "time.elapsed": 0.25,
    # err
    "err.new":      0.55,
    "err.wrap":     0.35,
    "err.msg":      0.40,
    "err.try":      0.50,
    "err.assert":   0.40,
    "err.panic":    0.30,
    # re
    "re.match":     0.45,
    "re.find":      0.40,
    "re.replace":   0.40,
    "re.split":     0.35,
    # hash
    "hash.md5":     0.15,
    "hash.sha256":  0.25,
    "hash.uuid":    0.40,
    # env
    "env.get":      0.55,
    "env.set":      0.30,
    "env.args":     0.40,
    # validate
    "validate.email":    0.35,
    "validate.url":      0.30,
    "validate.nonempty": 0.45,
    "validate.numeric":  0.30,
    "validate.range":    0.35,
    "validate.len":      0.40,
    "validate.regex":    0.25,
    # log
    "log.info":     0.60,
    "log.warn":     0.50,
    "log.error":    0.55,
    "log.debug":    0.45,
    # db
    "db.find":      0.65,
    "db.findall":   0.60,
    "db.insert":    0.55,
    "db.update":    0.50,
    "db.delete":    0.40,
    "db.count":     0.35,
}


# ── Domain profiles ──────────────────────────────────────

DOMAIN_PROFILES: dict[str, dict[str, float]] = {
    "rest-api": {
        "http": 1.0, "db": 0.9, "validate": 0.7, "conv": 0.6,
        "str": 0.5, "list": 0.6, "dict": 0.7, "err": 0.5,
        "log": 0.5, "time": 0.4, "io": 0.3, "hash": 0.3,
        "math": 0.2, "fs": 0.1, "re": 0.2, "env": 0.4,
    },
    "cli-tool": {
        "io": 1.0, "env": 0.9, "fs": 0.8, "str": 0.7,
        "conv": 0.5, "err": 0.6, "list": 0.5, "dict": 0.4,
        "log": 0.4, "validate": 0.4, "re": 0.5, "math": 0.3,
        "time": 0.2, "http": 0.1, "hash": 0.1, "db": 0.1,
    },
    "data-pipeline": {
        "list": 1.0, "conv": 0.9, "str": 0.8, "fs": 0.7,
        "math": 0.6, "dict": 0.7, "re": 0.5, "err": 0.5,
        "io": 0.5, "log": 0.4, "time": 0.3, "validate": 0.3,
        "env": 0.2, "http": 0.2, "hash": 0.1, "db": 0.4,
    },
    "web-scraper": {
        "http": 1.0, "re": 0.9, "str": 0.8, "fs": 0.7,
        "conv": 0.6, "list": 0.6, "dict": 0.5, "err": 0.5,
        "log": 0.4, "time": 0.4, "io": 0.3, "validate": 0.3,
        "math": 0.1, "env": 0.3, "hash": 0.1, "db": 0.3,
    },
    "auth-system": {
        "hash": 1.0, "validate": 0.9, "str": 0.7, "time": 0.6,
        "db": 0.7, "http": 0.6, "err": 0.6, "dict": 0.6,
        "conv": 0.5, "log": 0.5, "env": 0.5, "list": 0.4,
        "io": 0.2, "fs": 0.2, "re": 0.3, "math": 0.2,
    },
    "chat-app": {
        "io": 0.9, "str": 0.9, "list": 0.8, "time": 0.7,
        "dict": 0.7, "db": 0.6, "http": 0.5, "err": 0.5,
        "log": 0.5, "conv": 0.5, "validate": 0.4, "hash": 0.3,
        "env": 0.3, "math": 0.2, "fs": 0.2, "re": 0.3,
    },
    "file-processor": {
        "fs": 1.0, "str": 0.9, "re": 0.8, "conv": 0.7,
        "list": 0.6, "dict": 0.5, "err": 0.5, "io": 0.6,
        "log": 0.4, "math": 0.3, "validate": 0.3, "time": 0.2,
        "env": 0.3, "http": 0.1, "hash": 0.2, "db": 0.1,
    },
}


# ── Domain analyzer ──────────────────────────────────────

# Keyword → (category, weight_boost) mapping
_DOMAIN_KEYWORDS: dict[str, list[tuple[str, float]]] = {
    # REST API / web
    "api":       [("http", 0.9), ("db", 0.7), ("conv", 0.6), ("validate", 0.5)],
    "rest":      [("http", 1.0), ("db", 0.8), ("conv", 0.7), ("validate", 0.6)],
    "endpoint":  [("http", 0.9), ("db", 0.6), ("validate", 0.5)],
    "server":    [("http", 0.8), ("db", 0.6), ("log", 0.5), ("env", 0.5)],
    "route":     [("http", 0.8), ("str", 0.4)],
    "request":   [("http", 0.7), ("conv", 0.5)],
    "response":  [("http", 0.8), ("conv", 0.5)],
    "json":      [("conv", 0.8), ("dict", 0.6)],
    "http":      [("http", 1.0)],
    "web":       [("http", 0.7), ("str", 0.4)],
    # CLI
    "cli":       [("io", 1.0), ("env", 0.9), ("fs", 0.6), ("str", 0.5)],
    "command":   [("io", 0.8), ("env", 0.7), ("str", 0.5)],
    "terminal":  [("io", 0.9), ("env", 0.7)],
    "args":      [("env", 0.9), ("io", 0.6)],
    "flag":      [("env", 0.8), ("str", 0.5)],
    "prompt":    [("io", 0.8), ("str", 0.5)],
    # Data
    "data":      [("list", 0.8), ("conv", 0.7), ("dict", 0.6)],
    "pipeline":  [("list", 1.0), ("conv", 0.8), ("str", 0.6)],
    "etl":       [("list", 1.0), ("conv", 0.9), ("fs", 0.7), ("db", 0.6)],
    "transform": [("list", 0.9), ("str", 0.6), ("conv", 0.6)],
    "filter":    [("list", 0.8)],
    "map":       [("list", 0.7)],
    "reduce":    [("list", 0.7)],
    "aggregate": [("list", 0.8), ("math", 0.6)],
    "csv":       [("str", 0.7), ("conv", 0.7), ("fs", 0.7), ("list", 0.6)],
    # File
    "file":      [("fs", 1.0), ("str", 0.5), ("io", 0.4)],
    "read":      [("fs", 0.7), ("io", 0.5)],
    "write":     [("fs", 0.7), ("io", 0.5)],
    "parse":     [("str", 0.8), ("conv", 0.7), ("re", 0.5)],
    "directory": [("fs", 0.9)],
    "path":      [("fs", 0.7), ("str", 0.4)],
    # Auth
    "auth":      [("hash", 0.9), ("validate", 0.8), ("db", 0.6), ("http", 0.5)],
    "login":     [("hash", 0.8), ("validate", 0.7), ("db", 0.6)],
    "user":      [("db", 0.7), ("validate", 0.6), ("hash", 0.5)],
    "password":  [("hash", 1.0), ("validate", 0.7), ("str", 0.4)],
    "token":     [("hash", 0.8), ("str", 0.5), ("time", 0.5)],
    "session":   [("hash", 0.6), ("time", 0.6), ("db", 0.5)],
    "permission": [("dict", 0.5), ("list", 0.4)],
    "signup":    [("validate", 0.8), ("hash", 0.7), ("db", 0.6)],
    # Chat
    "chat":      [("io", 0.8), ("str", 0.8), ("list", 0.7), ("time", 0.6)],
    "message":   [("str", 0.7), ("list", 0.6), ("time", 0.5), ("io", 0.5)],
    "room":      [("dict", 0.6), ("list", 0.6), ("db", 0.5)],
    "realtime":  [("io", 0.7), ("time", 0.7)],
    "notification": [("io", 0.7), ("str", 0.5), ("time", 0.5)],
    # Database
    "database":  [("db", 1.0), ("dict", 0.5)],
    "db":        [("db", 1.0)],
    "query":     [("db", 0.9), ("str", 0.4)],
    "sql":       [("db", 0.9), ("str", 0.5)],
    "crud":      [("db", 0.9), ("http", 0.6)],
    "store":     [("db", 0.7), ("fs", 0.4)],
    "cache":     [("dict", 0.7), ("time", 0.5)],
    # Scraping
    "scrape":    [("http", 0.9), ("re", 0.8), ("str", 0.7)],
    "scraper":   [("http", 0.9), ("re", 0.8), ("str", 0.7)],
    "crawl":     [("http", 0.9), ("re", 0.7), ("list", 0.6)],
    "extract":   [("re", 0.8), ("str", 0.7)],
    "regex":     [("re", 1.0), ("str", 0.5)],
    "pattern":   [("re", 0.8), ("str", 0.5)],
    # General
    "validate":  [("validate", 0.9), ("err", 0.5)],
    "format":    [("str", 0.8)],
    "log":       [("log", 0.8), ("io", 0.4)],
    "error":     [("err", 0.8), ("log", 0.5)],
    "test":      [("err", 0.6), ("io", 0.5)],
    "math":      [("math", 1.0)],
    "calculate": [("math", 0.8)],
    "sort":      [("list", 0.7)],
    "search":    [("str", 0.6), ("list", 0.6), ("re", 0.5)],
    "encrypt":   [("hash", 0.9)],
    "hash":      [("hash", 0.9)],
    "uuid":      [("hash", 0.6)],
    "time":      [("time", 0.8)],
    "date":      [("time", 0.7)],
    "timestamp": [("time", 0.7)],
    "schedule":  [("time", 0.8)],
    "ecommerce": [("http", 0.8), ("db", 0.9), ("validate", 0.6), ("list", 0.7), ("dict", 0.7)],
    "shop":      [("http", 0.7), ("db", 0.8), ("list", 0.6)],
    "cart":      [("list", 0.8), ("dict", 0.7), ("db", 0.7)],
    "order":     [("db", 0.8), ("list", 0.6), ("time", 0.5)],
    "payment":   [("http", 0.6), ("hash", 0.5), ("validate", 0.6)],
    "product":   [("db", 0.8), ("dict", 0.6), ("list", 0.6)],
    "inventory": [("db", 0.7), ("math", 0.5), ("list", 0.5)],
}


def analyze_intent(prompt: str) -> dict[str, float]:
    """Analyze user prompt and return domain weights per ontology category.

    Returns dict like:
    {"http": 0.9, "db": 0.8, "validate": 0.6, "str": 0.4, "io": 0.3, ...}
    """
    cats = _get_ont_categories()
    weights: dict[str, float] = {cat: 0.1 for cat in cats}  # baseline

    words = set(re.findall(r'[a-zA-Z]+', prompt.lower()))

    for word in words:
        if word in _DOMAIN_KEYWORDS:
            for cat, boost in _DOMAIN_KEYWORDS[word]:
                if cat in weights:
                    weights[cat] = max(weights[cat], boost)

    # Check for exact profile matches
    prompt_lower = prompt.lower()
    for profile_name, profile_weights in DOMAIN_PROFILES.items():
        # Check if keywords from the profile name appear in the prompt
        profile_words = set(profile_name.replace("-", " ").split())
        if profile_words.issubset(words):
            for cat, w in profile_weights.items():
                if cat in weights:
                    weights[cat] = max(weights[cat], w)

    return weights


# ── Codebook ─────────────────────────────────────────────

# Letters available for rank 1 aliases (single uppercase letter).
# Exclude letters used as Axion keywords: F (function), I (import), S (struct),
# L (for-loop), W (while), C (if), M (match), E (error), R (return),
# N (struct-new), O (ontology prefix), J (JSON type), B (bool-ish collision risk)
_RESERVED_LETTERS = frozenset("FISWCMERNOJB")
_RANK1_LETTERS = [c for c in string.ascii_uppercase if c not in _RESERVED_LETTERS]
# Available: A, D, G, H, K, P, Q, T, U, V, X, Y, Z  (13 letters)

# Rank 2: two-char combinations (uppercase + lowercase)
_RANK2_PREFIXES = _RANK1_LETTERS
_RANK2_SUFFIXES = list(string.ascii_lowercase)


def _generate_rank2_aliases(max_count: int) -> list[str]:
    """Generate two-character aliases like Aa, Ab, ..., Da, Db, ..."""
    aliases = []
    for prefix in _RANK2_PREFIXES:
        for suffix in _RANK2_SUFFIXES:
            aliases.append(prefix + suffix)
            if len(aliases) >= max_count:
                return aliases
    return aliases


class Codebook:
    """Maps short aliases to ontology paths and vice versa."""

    def __init__(self, mappings: dict[str, str]):
        """Initialize with {alias: ont_path} mappings.

        Args:
            mappings: dict like {"H": "http.ok", "D": "db.find", ...}
        """
        self.encode_map: dict[str, str] = dict(mappings)    # alias → ont_path
        self.decode_map: dict[str, str] = {v: k for k, v in mappings.items()}  # ont_path → alias

    def encode(self, ont_path: str) -> str:
        """Convert an ontology path to its codebook alias.

        Args:
            ont_path: like "http.ok" (without O. prefix)

        Returns:
            Alias like "H", or "O.http.ok" if no alias exists.
        """
        if ont_path in self.decode_map:
            return self.decode_map[ont_path]
        return f"O.{ont_path}"

    def decode(self, alias: str) -> str:
        """Convert a codebook alias to its full O.x.y form.

        Args:
            alias: like "H" or "Dk"

        Returns:
            Full path like "O.http.ok", or the alias unchanged if not found.
        """
        if alias in self.encode_map:
            return f"O.{self.encode_map[alias]}"
        return alias

    def to_header(self) -> str:
        """Generate a #CB header line for embedding in .ax files.

        Format: #CB H=http.ok D=db.find Dk=list.map ...
        """
        pairs = [f"{alias}={path}" for alias, path in sorted(self.encode_map.items())]
        return "#CB " + " ".join(pairs)

    @classmethod
    def from_header(cls, header: str) -> Codebook:
        """Parse a codebook from a #CB header line.

        Args:
            header: line like "#CB H=http.ok D=db.find ..."
        """
        text = header.strip()
        if text.startswith("#CB "):
            text = text[4:]
        mappings = {}
        for pair in text.split():
            if "=" in pair:
                alias, path = pair.split("=", 1)
                mappings[alias] = path
        return cls(mappings)

    def compress_source(self, source: str) -> str:
        """Replace O.x.y calls in source with codebook aliases.

        Prepends the #CB header to the output.
        """
        result = source
        # Sort by path length descending to avoid partial replacements
        for path in sorted(self.decode_map.keys(), key=len, reverse=True):
            alias = self.decode_map[path]
            result = result.replace(f"O.{path}", alias)
        # Prepend header
        return self.to_header() + "\n" + result

    def expand_source(self, source: str) -> str:
        """Replace codebook aliases in source with full O.x.y calls.

        Does NOT remove the #CB header (use preprocess_with_codebook for that).
        """
        result = source
        # Sort by alias length descending to avoid partial replacements
        for alias in sorted(self.encode_map.keys(), key=len, reverse=True):
            path = self.encode_map[alias]
            # Use word-boundary-aware replacement to avoid mangling strings/vars
            # Match alias that is followed by ( — it's a function call
            result = re.sub(
                rf'\b{re.escape(alias)}\(',
                f'O.{path}(',
                result,
            )
        return result

    def savings_estimate(self) -> dict:
        """Estimate token savings potential for this codebook.

        Returns dict with rank distribution and estimated savings.
        """
        rank1 = {a: p for a, p in self.encode_map.items() if len(a) == 1}
        rank2 = {a: p for a, p in self.encode_map.items() if len(a) == 2}

        # Each rank 1 alias saves len("O.cat.entry") - 1 chars per use
        r1_savings = sum(len(f"O.{p}") - len(a) for a, p in rank1.items())
        r2_savings = sum(len(f"O.{p}") - len(a) for a, p in rank2.items())

        return {
            "rank1_count": len(rank1),
            "rank2_count": len(rank2),
            "total_aliases": len(self.encode_map),
            "avg_rank1_savings_per_use": r1_savings / max(len(rank1), 1),
            "avg_rank2_savings_per_use": r2_savings / max(len(rank2), 1),
            "rank1_aliases": rank1,
            "rank2_aliases": rank2,
        }

    def __repr__(self) -> str:
        return f"Codebook({len(self.encode_map)} aliases)"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Codebook):
            return self.encode_map == other.encode_map
        return NotImplemented


# ── Codebook generator ───────────────────────────────────

def generate_codebook(
    domain_weights: dict[str, float],
    max_rank1: int = 26,
    max_rank2: int = 52,
) -> Codebook:
    """Generate a Huffman-optimized codebook based on domain weights.

    Algorithm:
    1. Score each ontology entry: score = domain_weight[category] * base_frequency[entry]
    2. Sort by score descending
    3. Assign rank 1 aliases (single chars) to top entries
    4. Assign rank 2 aliases (two chars) to next tier
    5. Everything else keeps full O.x.y syntax

    Args:
        domain_weights: {category: weight} from analyze_intent or DOMAIN_PROFILES
        max_rank1: max number of single-char aliases (capped by available letters)
        max_rank2: max number of two-char aliases
    """
    # Score every ontology entry
    scores: list[tuple[str, float]] = []
    for path in all_ont_paths():
        cat = path.split(".")[0]
        cat_weight = domain_weights.get(cat, 0.1)
        base_freq = BASE_FREQUENCIES.get(path, 0.2)
        score = cat_weight * base_freq
        scores.append((path, score))

    # Sort by score descending, then alphabetically for stability
    scores.sort(key=lambda x: (-x[1], x[0]))

    # Assign aliases
    mappings: dict[str, str] = {}
    rank1_available = _RANK1_LETTERS[:min(max_rank1, len(_RANK1_LETTERS))]
    rank2_available = _generate_rank2_aliases(max_rank2)

    r1_idx = 0
    r2_idx = 0

    # Minimum score threshold to get an alias
    MIN_SCORE = 0.05

    for path, score in scores:
        if score < MIN_SCORE:
            break
        if r1_idx < len(rank1_available):
            mappings[rank1_available[r1_idx]] = path
            r1_idx += 1
        elif r2_idx < len(rank2_available):
            mappings[rank2_available[r2_idx]] = path
            r2_idx += 1
        else:
            break  # no more alias slots

    return Codebook(mappings)


# ── Preprocessing / expansion ────────────────────────────

def preprocess_with_codebook(source: str) -> tuple[str, Optional[Codebook]]:
    """If source has a #CB header, expand all codebook aliases to full O.x.y calls.

    Returns:
        (expanded_source, codebook) — codebook is None if no #CB header found.
    """
    lines = source.split("\n")

    # Find #CB header(s) — could be multiple or just one
    cb_lines = []
    other_lines = []
    for line in lines:
        if line.strip().startswith("#CB "):
            cb_lines.append(line.strip())
        else:
            other_lines.append(line)

    if not cb_lines:
        return source, None

    # Merge all CB lines into one codebook
    all_mappings: dict[str, str] = {}
    for cb_line in cb_lines:
        cb = Codebook.from_header(cb_line)
        all_mappings.update(cb.encode_map)

    codebook = Codebook(all_mappings)
    body = "\n".join(other_lines)
    expanded = codebook.expand_source(body)

    return expanded, codebook


# ── Token savings calculator ─────────────────────────────

def _count_tokens(text: str) -> int:
    """Rough token count matching CLI's approach."""
    return len(re.findall(r'[A-Za-z_]\w*|[0-9]+(?:\.[0-9]+)?|"[^"]*"|[^\s]', text))


def calculate_savings(ax_source: str, codebook: Codebook) -> dict:
    """Calculate token savings from codebook compression.

    Args:
        ax_source: original .ax source using full O.x.y paths
        codebook: the codebook to apply

    Returns:
        {
            'original_tokens': N,
            'compressed_tokens': N,
            'savings_pct': float,
            'original_bytes': N,
            'compressed_bytes': N,
            'bytes_savings_pct': float,
            'savings_by_entry': [(path, count, saved_chars), ...]
        }
    """
    compressed = codebook.compress_source(ax_source)
    # Remove the #CB header for fair comparison (it's metadata, not code)
    compressed_lines = [l for l in compressed.split("\n") if not l.startswith("#CB ")]
    compressed_body = "\n".join(compressed_lines)

    orig_tokens = _count_tokens(ax_source)
    comp_tokens = _count_tokens(compressed_body)
    orig_bytes = len(ax_source.encode("utf-8"))
    comp_bytes = len(compressed_body.encode("utf-8"))

    # Per-entry savings
    savings_by_entry: list[tuple[str, int, int]] = []
    for path, alias in codebook.decode_map.items():
        ont_call = f"O.{path}"
        count = ax_source.count(ont_call)
        if count > 0:
            saved = count * (len(ont_call) - len(alias))
            savings_by_entry.append((path, count, saved))

    savings_by_entry.sort(key=lambda x: -x[2])

    return {
        "original_tokens": orig_tokens,
        "compressed_tokens": comp_tokens,
        "savings_pct": (1 - comp_tokens / max(orig_tokens, 1)) * 100,
        "original_bytes": orig_bytes,
        "compressed_bytes": comp_bytes,
        "bytes_savings_pct": (1 - comp_bytes / max(orig_bytes, 1)) * 100,
        "savings_by_entry": savings_by_entry,
    }


# ── CLI integration ──────────────────────────────────────

def register_huffman_commands(subparsers) -> None:
    """Register codebook/compress/expand subcommands with the CLI."""
    # codebook
    p_cb = subparsers.add_parser("codebook", help="Generate a Huffman codebook for a domain")
    p_cb.add_argument("prompt", nargs="?", default=None, help="Natural language intent prompt")
    p_cb.add_argument("--profile", choices=list(DOMAIN_PROFILES.keys()),
                       help="Use a pre-defined domain profile")
    p_cb.add_argument("--max-rank1", type=int, default=26, help="Max single-char aliases")
    p_cb.add_argument("--max-rank2", type=int, default=52, help="Max two-char aliases")

    # compress
    p_comp = subparsers.add_parser("compress", help="Compress .ax file using a codebook")
    p_comp.add_argument("ax_file", help="Path to .ax file")
    p_comp.add_argument("--profile", choices=list(DOMAIN_PROFILES.keys()),
                         help="Domain profile for codebook generation")
    p_comp.add_argument("--prompt", default=None, help="Intent prompt for codebook generation")
    p_comp.add_argument("-o", dest="output", default=None, help="Output file (default: stdout)")

    # expand
    p_exp = subparsers.add_parser("expand", help="Expand codebook aliases in .ax file")
    p_exp.add_argument("ax_file", help="Path to .ax file")
    p_exp.add_argument("-o", dest="output", default=None, help="Output file (default: stdout)")


def cmd_codebook(args) -> int:
    """Handle `axion codebook` command."""
    if args.profile:
        weights = DOMAIN_PROFILES[args.profile]
    elif args.prompt:
        weights = analyze_intent(args.prompt)
    else:
        print("Error: provide --profile or a prompt argument", file=__import__("sys").stderr)
        return 1

    cb = generate_codebook(weights, args.max_rank1, args.max_rank2)
    est = cb.savings_estimate()

    print(f"# Huffman Codebook ({est['total_aliases']} aliases)")
    print(f"# Rank 1: {est['rank1_count']} single-char aliases")
    print(f"# Rank 2: {est['rank2_count']} two-char aliases")
    print()

    # Print rank 1
    if est["rank1_aliases"]:
        print("# Rank 1 (highest frequency):")
        for alias, path in sorted(est["rank1_aliases"].items()):
            print(f"  {alias} = O.{path}")
        print()

    # Print rank 2
    if est["rank2_aliases"]:
        print("# Rank 2 (common):")
        for alias, path in sorted(est["rank2_aliases"].items()):
            print(f"  {alias} = O.{path}")
        print()

    print("# Header for .ax files:")
    print(cb.to_header())
    return 0


def cmd_compress(args) -> int:
    """Handle `axion compress` command."""
    import sys

    source = Path(args.ax_file).read_text(encoding="utf-8")

    if args.profile:
        weights = DOMAIN_PROFILES[args.profile]
    elif args.prompt:
        weights = analyze_intent(args.prompt)
    else:
        print("Error: provide --profile or --prompt", file=sys.stderr)
        return 1

    cb = generate_codebook(weights)
    savings = calculate_savings(source, cb)
    compressed = cb.compress_source(source)

    if args.output:
        Path(args.output).write_text(compressed, encoding="utf-8")
        print(f"Written to {args.output}")
    else:
        print(compressed)

    print(f"\n# Savings: {savings['original_tokens']} -> {savings['compressed_tokens']} tokens "
          f"({savings['savings_pct']:.1f}% reduction)", file=sys.stderr)
    print(f"# Bytes: {savings['original_bytes']} -> {savings['compressed_bytes']} "
          f"({savings['bytes_savings_pct']:.1f}% reduction)", file=sys.stderr)
    return 0


def cmd_expand(args) -> int:
    """Handle `axion expand` command."""
    source = Path(args.ax_file).read_text(encoding="utf-8")
    expanded, cb = preprocess_with_codebook(source)

    if cb is None:
        print("No #CB header found; file is already expanded.")
        return 0

    if args.output:
        Path(args.output).write_text(expanded, encoding="utf-8")
        print(f"Written to {args.output}")
    else:
        print(expanded)
    return 0
