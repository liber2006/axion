"""Tests for the Huffman-style adaptive codebook system.

Covers: domain analysis, codebook generation, serialization, compression,
expansion, round-trip correctness, token savings, and integration with
the .ax parser.
"""
from __future__ import annotations

import unittest
from pathlib import Path

from axion.huffman import (
    Codebook,
    DOMAIN_PROFILES,
    BASE_FREQUENCIES,
    all_ont_paths,
    analyze_intent,
    generate_codebook,
    preprocess_with_codebook,
    calculate_savings,
    _RESERVED_LETTERS,
    _RANK1_LETTERS,
)


EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def _read_example(project: str, filename: str) -> str:
    from axion.ax_parser import preprocess_dictionaries
    path = EXAMPLES_DIR / project / "src" / filename
    if not path.exists():
        path = EXAMPLES_DIR / project / filename
    source = path.read_text(encoding="utf-8")
    return preprocess_dictionaries(source)


# ── Ontology catalog ─────────────────────────────────────

class TestOntCatalog(unittest.TestCase):
    def test_all_ont_paths_populated(self):
        paths = all_ont_paths()
        self.assertGreater(len(paths), 100, "Should have 100+ ontology entries")

    def test_all_paths_have_base_frequency(self):
        paths = all_ont_paths()
        missing = [p for p in paths if p not in BASE_FREQUENCIES]
        self.assertEqual(missing, [], f"Missing base frequencies: {missing}")

    def test_base_frequencies_in_range(self):
        for path, freq in BASE_FREQUENCIES.items():
            self.assertGreaterEqual(freq, 0.0, f"{path} freq below 0")
            self.assertLessEqual(freq, 1.0, f"{path} freq above 1")

    def test_paths_have_two_parts(self):
        for path in all_ont_paths():
            parts = path.split(".")
            self.assertEqual(len(parts), 2, f"Bad path format: {path}")


# ── Domain analyzer ──────────────────────────────────────

class TestDomainAnalyzer(unittest.TestCase):
    def test_rest_api_prompt(self):
        weights = analyze_intent("Build a REST API with database")
        self.assertGreaterEqual(weights["http"], 0.8)
        self.assertGreaterEqual(weights["db"], 0.7)

    def test_cli_prompt(self):
        weights = analyze_intent("Build a CLI tool with terminal args")
        self.assertGreaterEqual(weights["io"], 0.8)
        self.assertGreaterEqual(weights["env"], 0.7)

    def test_data_pipeline_prompt(self):
        weights = analyze_intent("Data pipeline to transform and filter CSV")
        self.assertGreaterEqual(weights["list"], 0.8)
        self.assertGreaterEqual(weights["str"], 0.6)

    def test_auth_prompt(self):
        weights = analyze_intent("Authentication system with password hashing and login")
        self.assertGreaterEqual(weights["hash"], 0.8)
        self.assertGreaterEqual(weights["validate"], 0.7)

    def test_chat_prompt(self):
        weights = analyze_intent("Chat app with message rooms")
        self.assertGreaterEqual(weights["str"], 0.7)
        self.assertGreaterEqual(weights["list"], 0.6)

    def test_file_processing_prompt(self):
        weights = analyze_intent("File processor to read parse and write data")
        self.assertGreaterEqual(weights["fs"], 0.7)
        self.assertGreaterEqual(weights["str"], 0.6)

    def test_ecommerce_prompt(self):
        weights = analyze_intent("REST API with database and auth for ecommerce")
        self.assertGreaterEqual(weights["http"], 0.8)
        self.assertGreaterEqual(weights["db"], 0.8)
        self.assertGreaterEqual(weights["hash"], 0.5)

    def test_empty_prompt_returns_baseline(self):
        weights = analyze_intent("")
        for v in weights.values():
            self.assertGreaterEqual(v, 0.1)

    def test_all_categories_present(self):
        weights = analyze_intent("anything")
        from axion.huffman import _get_ont_categories
        for cat in _get_ont_categories():
            self.assertIn(cat, weights)


# ── Codebook generation ──────────────────────────────────

class TestCodebookGeneration(unittest.TestCase):
    def test_generate_produces_codebook(self):
        cb = generate_codebook(DOMAIN_PROFILES["rest-api"])
        self.assertIsInstance(cb, Codebook)
        self.assertGreater(len(cb.encode_map), 0)

    def test_rank1_aliases_are_single_chars(self):
        cb = generate_codebook(DOMAIN_PROFILES["rest-api"])
        rank1 = [a for a in cb.encode_map if len(a) == 1]
        self.assertGreater(len(rank1), 0)
        for a in rank1:
            self.assertTrue(a.isupper(), f"Rank 1 alias {a!r} not uppercase")

    def test_rank2_aliases_are_two_chars(self):
        cb = generate_codebook(DOMAIN_PROFILES["rest-api"])
        rank2 = [a for a in cb.encode_map if len(a) == 2]
        self.assertGreater(len(rank2), 0)
        for a in rank2:
            self.assertTrue(a[0].isupper() and a[1].islower(),
                            f"Rank 2 alias {a!r} has wrong format")

    def test_no_reserved_letters_used(self):
        cb = generate_codebook(DOMAIN_PROFILES["rest-api"])
        for alias in cb.encode_map:
            if len(alias) == 1:
                self.assertNotIn(alias, _RESERVED_LETTERS,
                                 f"Alias {alias!r} uses reserved letter")

    def test_rest_api_prioritizes_http_and_db(self):
        cb = generate_codebook(DOMAIN_PROFILES["rest-api"])
        # http.ok and db.find should be rank 1
        rank1_paths = {p for a, p in cb.encode_map.items() if len(a) == 1}
        self.assertIn("http.ok", rank1_paths)
        self.assertIn("db.find", rank1_paths)

    def test_cli_prioritizes_io(self):
        cb = generate_codebook(DOMAIN_PROFILES["cli-tool"])
        rank1_paths = {p for a, p in cb.encode_map.items() if len(a) == 1}
        self.assertIn("io.print", rank1_paths)

    def test_max_rank1_respected(self):
        cb = generate_codebook(DOMAIN_PROFILES["rest-api"], max_rank1=5)
        rank1 = [a for a in cb.encode_map if len(a) == 1]
        self.assertLessEqual(len(rank1), 5)

    def test_max_rank2_respected(self):
        cb = generate_codebook(DOMAIN_PROFILES["rest-api"], max_rank1=3, max_rank2=10)
        rank2 = [a for a in cb.encode_map if len(a) == 2]
        self.assertLessEqual(len(rank2), 10)

    def test_different_profiles_produce_different_codebooks(self):
        cb_rest = generate_codebook(DOMAIN_PROFILES["rest-api"])
        cb_cli = generate_codebook(DOMAIN_PROFILES["cli-tool"])
        # The top-ranked entries should differ
        rest_rank1 = {p for a, p in cb_rest.encode_map.items() if len(a) == 1}
        cli_rank1 = {p for a, p in cb_cli.encode_map.items() if len(a) == 1}
        self.assertNotEqual(rest_rank1, cli_rank1)

    def test_all_profiles_generate_valid_codebooks(self):
        for name, weights in DOMAIN_PROFILES.items():
            cb = generate_codebook(weights)
            self.assertGreater(len(cb.encode_map), 10,
                               f"Profile {name!r} produced too few aliases")
            # All paths should be valid ont paths
            valid_paths = set(all_ont_paths())
            for path in cb.encode_map.values():
                self.assertIn(path, valid_paths,
                              f"Profile {name!r}: invalid path {path!r}")


# ── Codebook serialization ───────────────────────────────

class TestCodebookSerialization(unittest.TestCase):
    def test_to_header_format(self):
        cb = Codebook({"H": "http.ok", "D": "db.find"})
        header = cb.to_header()
        self.assertTrue(header.startswith("#CB "))
        self.assertIn("H=http.ok", header)
        self.assertIn("D=db.find", header)

    def test_from_header_roundtrip(self):
        cb = Codebook({"H": "http.ok", "D": "db.find", "Ak": "list.map"})
        header = cb.to_header()
        cb2 = Codebook.from_header(header)
        self.assertEqual(cb.encode_map, cb2.encode_map)

    def test_from_header_large_codebook(self):
        cb = generate_codebook(DOMAIN_PROFILES["rest-api"])
        header = cb.to_header()
        cb2 = Codebook.from_header(header)
        self.assertEqual(cb.encode_map, cb2.encode_map)

    def test_encode_known_alias(self):
        cb = Codebook({"H": "http.ok"})
        self.assertEqual(cb.encode("http.ok"), "H")

    def test_encode_unknown_path(self):
        cb = Codebook({"H": "http.ok"})
        self.assertEqual(cb.encode("hash.sha256"), "O.hash.sha256")

    def test_decode_known_alias(self):
        cb = Codebook({"H": "http.ok"})
        self.assertEqual(cb.decode("H"), "O.http.ok")

    def test_decode_unknown_alias(self):
        cb = Codebook({"H": "http.ok"})
        self.assertEqual(cb.decode("xyz"), "xyz")

    def test_savings_estimate(self):
        cb = generate_codebook(DOMAIN_PROFILES["rest-api"])
        est = cb.savings_estimate()
        self.assertIn("rank1_count", est)
        self.assertIn("rank2_count", est)
        self.assertIn("total_aliases", est)
        self.assertEqual(est["total_aliases"],
                         est["rank1_count"] + est["rank2_count"])
        self.assertGreater(est["avg_rank1_savings_per_use"], 0)


# ── Source compression & expansion ───────────────────────

class TestCompressExpand(unittest.TestCase):
    def setUp(self):
        self.cb = Codebook({
            "H": "http.ok",
            "D": "db.find",
            "K": "http.notfound",
            "Ak": "list.filter",
            "Al": "list.map",
        })

    def test_compress_replaces_ont_calls(self):
        source = '@get\nF(s)->J{v=O.db.find("users",a0);v?O.http.ok(v):O.http.notfound("x")}'
        compressed = self.cb.compress_source(source)
        self.assertIn("#CB", compressed)
        self.assertIn('D("users",a0)', compressed)
        self.assertIn("H(v)", compressed)
        self.assertIn('K("x")', compressed)
        self.assertNotIn("O.db.find", compressed)
        self.assertNotIn("O.http.ok", compressed)

    def test_expand_restores_ont_calls(self):
        source = '#CB H=http.ok D=db.find K=http.notfound\n@get\nF(s)->J{v=D("users",a0);v?H(v):K("x")}'
        expanded, cb = preprocess_with_codebook(source)
        self.assertIsNotNone(cb)
        self.assertIn('O.db.find("users",a0)', expanded)
        self.assertIn("O.http.ok(v)", expanded)
        self.assertIn('O.http.notfound("x")', expanded)

    def test_roundtrip_compress_expand(self):
        original = '@get\nF(s)->J{v=O.db.find("users",a0);v?O.http.ok(v):O.http.notfound("x")}'
        compressed = self.cb.compress_source(original)
        expanded, _ = preprocess_with_codebook(compressed)
        # The expanded version should contain all original O.x.y calls
        self.assertIn("O.db.find", expanded)
        self.assertIn("O.http.ok", expanded)
        self.assertIn("O.http.notfound", expanded)

    def test_no_cb_header_returns_none(self):
        source = '@get\nF(s)->J{O.io.print("hi")}'
        expanded, cb = preprocess_with_codebook(source)
        self.assertIsNone(cb)
        self.assertEqual(expanded, source)

    def test_compress_preserves_non_ont_content(self):
        source = '@calc\nF(i,i)->i{a0+a1}'
        compressed = self.cb.compress_source(source)
        # Should have #CB header but body unchanged
        self.assertIn("a0+a1", compressed)


# ── Token savings calculator ─────────────────────────────

class TestTokenSavings(unittest.TestCase):
    def test_savings_positive_for_ont_heavy_code(self):
        source = '@f\nF(s)->J{v=O.db.find("u",a0);v?O.http.ok(v):O.http.notfound("x")}'
        cb = Codebook({"H": "http.ok", "D": "db.find", "K": "http.notfound"})
        savings = calculate_savings(source, cb)
        self.assertGreater(savings["savings_pct"], 0)
        self.assertGreater(savings["original_tokens"], savings["compressed_tokens"])

    def test_savings_zero_for_no_ont_code(self):
        source = "@f\nF(i,i)->i{a0+a1}"
        cb = Codebook({"H": "http.ok"})
        savings = calculate_savings(source, cb)
        self.assertEqual(savings["savings_pct"], 0)

    def test_savings_by_entry_sorted_descending(self):
        source = (
            "O.http.ok(1);O.http.ok(2);O.http.ok(3);"
            "O.db.find(4);"
            "O.http.notfound(5);O.http.notfound(6)"
        )
        cb = Codebook({"H": "http.ok", "D": "db.find", "K": "http.notfound"})
        savings = calculate_savings(source, cb)
        entries = savings["savings_by_entry"]
        self.assertGreater(len(entries), 0)
        # Should be sorted by saved chars descending
        saved_values = [e[2] for e in entries]
        self.assertEqual(saved_values, sorted(saved_values, reverse=True))

    def test_savings_counts_correct(self):
        source = "O.http.ok(1);O.http.ok(2);O.db.find(3)"
        cb = Codebook({"H": "http.ok", "D": "db.find"})
        savings = calculate_savings(source, cb)
        entry_map = {e[0]: e[1] for e in savings["savings_by_entry"]}
        self.assertEqual(entry_map["http.ok"], 2)
        self.assertEqual(entry_map["db.find"], 1)


# ── Integration with .ax parser ──────────────────────────

class TestParserIntegration(unittest.TestCase):
    """Verify that codebook-expanded source still parses correctly."""

    def test_simple_function_roundtrip(self):
        from axion.ax_parser import parse_ax
        from axion.ast_nodes import AxOntCall

        original = '@greet\nF(s)->s{O.str.fmt("Hello, {}",a0)}'
        cb = Codebook({"A": "str.fmt"})
        compressed = cb.compress_source(original)
        expanded, _ = preprocess_with_codebook(compressed)

        # Parse the expanded source
        module = parse_ax(expanded)
        self.assertIn("greet", module.functions)
        fn = module.functions["greet"]
        self.assertIsInstance(fn.body.return_expr, AxOntCall)
        self.assertEqual(fn.body.return_expr.path, "str.fmt")

    def test_multifunction_roundtrip(self):
        from axion.ax_parser import parse_ax

        original = (
            '@get\n'
            'F(s)->J{v=O.db.find("users",a0);v?O.http.ok(v):O.http.notfound("x")}\n'
            '\n'
            '@create\n'
            'F(J)->J{O.db.insert("users",a0)}'
        )
        cb = Codebook({
            "D": "db.find", "H": "http.ok", "K": "http.notfound",
            "Ak": "db.insert",
        })
        compressed = cb.compress_source(original)
        expanded, _ = preprocess_with_codebook(compressed)

        module = parse_ax(expanded)
        self.assertIn("get", module.functions)
        self.assertIn("create", module.functions)


# ── Full demo: ecommerce compression ─────────────────────

class TestEcommerceDemo(unittest.TestCase):
    """End-to-end test: compress the ecommerce products.ax with a codebook,
    verify expansion parses, and measure savings."""

    def test_ecommerce_products_compression(self):
        source = _read_example("ecommerce", "products.ax")
        weights = analyze_intent("REST API with database and authentication for ecommerce")
        cb = generate_codebook(weights)

        # Compress
        compressed = cb.compress_source(source)
        self.assertIn("#CB", compressed)

        # Calculate savings
        savings = calculate_savings(source, cb)
        self.assertGreater(savings["savings_pct"], 0,
                           "Codebook should reduce tokens for ecommerce code")

        # Expand roundtrip: all O.x.y calls should be restored
        expanded, _ = preprocess_with_codebook(compressed)
        for ont_call in ("O.http.ok", "O.http.notfound", "O.http.err",
                         "O.db.find", "O.dict.merge", "O.list.filter"):
            if ont_call in source:
                self.assertIn(ont_call, expanded,
                              f"{ont_call} lost after compress/expand")

    def test_ecommerce_cart_compression(self):
        source = _read_example("ecommerce", "cart.ax")
        weights = analyze_intent("REST API with database and authentication for ecommerce")
        cb = generate_codebook(weights)

        savings = calculate_savings(source, cb)
        self.assertGreater(savings["savings_pct"], 0)

        # Expand roundtrip: all O.x.y calls should be restored
        compressed = cb.compress_source(source)
        expanded, _ = preprocess_with_codebook(compressed)
        for ont_call in ("O.http.notfound", "O.list.filter", "O.list.map",
                         "O.dict.set", "O.time.now"):
            if ont_call in source:
                self.assertIn(ont_call, expanded,
                              f"{ont_call} lost after compress/expand")

    def test_savings_are_meaningful(self):
        """Combined ecommerce source should show 10%+ token savings."""
        sources = []
        for fname in ("products.ax", "cart.ax"):
            try:
                sources.append(_read_example("ecommerce", fname))
            except FileNotFoundError:
                pass

        combined = "\n\n".join(sources)
        weights = analyze_intent("REST API with database and authentication for ecommerce")
        cb = generate_codebook(weights)
        savings = calculate_savings(combined, cb)

        self.assertGreater(savings["savings_pct"], 10,
                           f"Expected >10% savings, got {savings['savings_pct']:.1f}%")


# ── Profile coverage ─────────────────────────────────────

class TestProfileCoverage(unittest.TestCase):
    def test_all_profiles_have_common_categories(self):
        """Every profile should reference the most common categories."""
        common = {"str", "list", "dict", "err"}
        for name, profile in DOMAIN_PROFILES.items():
            for cat in common:
                self.assertIn(cat, profile,
                              f"Profile {name!r} missing category {cat!r}")

    def test_profile_weights_in_range(self):
        for name, profile in DOMAIN_PROFILES.items():
            for cat, w in profile.items():
                self.assertGreaterEqual(w, 0.0, f"{name}.{cat}")
                self.assertLessEqual(w, 1.0, f"{name}.{cat}")

    def test_each_profile_has_at_least_one_max_weight(self):
        for name, profile in DOMAIN_PROFILES.items():
            max_w = max(profile.values())
            self.assertGreaterEqual(max_w, 0.9,
                                    f"Profile {name!r} max weight too low: {max_w}")


# ── Reserved letter safety ───────────────────────────────

class TestReservedLetters(unittest.TestCase):
    def test_reserved_letters_not_in_rank1(self):
        for letter in _RESERVED_LETTERS:
            self.assertNotIn(letter, _RANK1_LETTERS)

    def test_axion_keywords_are_reserved(self):
        # F=function, I=import, S=struct, L=for, W=while, C=if, M=match,
        # E=error, R=return, N=struct-new, O=ontology, J=JSON type
        for kw in "FISWCMERNOJB":
            self.assertIn(kw, _RESERVED_LETTERS)

    def test_rank1_letters_are_all_uppercase(self):
        for letter in _RANK1_LETTERS:
            self.assertTrue(letter.isupper())
            self.assertEqual(len(letter), 1)


if __name__ == "__main__":
    unittest.main()
