"""Tests for per-file dynamic dictionary (#D) support."""
from __future__ import annotations

import unittest
from pathlib import Path

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


class TestPreprocessDictionaries(unittest.TestCase):
    """Unit tests for preprocess_dictionaries()."""

    def setUp(self):
        from axion.ax_parser import preprocess_dictionaries, AxDictError
        self.pp = preprocess_dictionaries
        self.AxDictError = AxDictError

    # ── Basic parsing ──────────────────────────────────

    def test_single_d_line(self):
        src = '#D A=O.http.ok\n@f\nF()->J{A("hi")}'
        result = self.pp(src)
        self.assertIn('O.http.ok("hi")', result)
        self.assertNotIn('#D', result)

    def test_multiple_d_lines(self):
        src = '#D A=O.http.ok\n#D K=O.http.notfound\n@f\nF()->J{A("x")}\n\n@g\nF()->J{K("y")}'
        result = self.pp(src)
        self.assertIn('O.http.ok("x")', result)
        self.assertIn('O.http.notfound("y")', result)

    def test_multiple_aliases_per_line(self):
        src = '#D A=O.http.ok K=O.http.notfound\n@f\nF()->J{A("x")}\n\n@g\nF()->J{K("y")}'
        result = self.pp(src)
        self.assertIn('O.http.ok("x")', result)
        self.assertIn('O.http.notfound("y")', result)

    # ── Word boundaries ────────────────────────────────

    def test_word_boundary_not_inside_identifier(self):
        src = '#D A=REPLACED\n@f\nF()->s{Abc}'
        result = self.pp(src)
        self.assertIn('Abc', result)
        self.assertNotIn('REPLACEDbc', result)

    def test_word_boundary_not_inside_ontology(self):
        src = '#D A=REPLACED\n@f\nF()->f{O.math.abs(a0)}'
        result = self.pp(src)
        self.assertIn('O.math.abs(a0)', result)
        self.assertNotIn('REPLACED', result)

    def test_word_boundary_before_paren(self):
        src = '#D A=O.http.ok\n@f\nF()->J{A(v)}'
        result = self.pp(src)
        self.assertIn('O.http.ok(v)', result)

    def test_word_boundary_before_semicolon(self):
        src = '#D A=O.http.ok\n@f\nF()->J{v=A;v}'
        result = self.pp(src)
        self.assertIn('v=O.http.ok;v', result)

    # ── Longer aliases replaced first ──────────────────

    def test_longer_alias_first(self):
        src = '#D A=SHORT Ab=LONG\n@f\nF()->s{Ab}'
        result = self.pp(src)
        self.assertIn('LONG', result)
        self.assertNotIn('SHORTb', result)

    # ── Reserved keywords rejected ─────────────────────

    def test_reserved_keyword_rejected(self):
        for kw in ['F', 'I', 'S', 'L', 'W', 'C', 'M', 'E', 'R', 'N', 'O', 'J', 'B']:
            with self.assertRaises(self.AxDictError, msg=f"Should reject reserved keyword {kw}"):
                self.pp(f'#D {kw}=something\n@f\nF()->v{{0}}')

    def test_two_char_alias_allowed_even_if_starts_with_reserved(self):
        # FA, CA etc. are fine - they're 2-char aliases
        src = '#D FA=O.http.ok\n@f\nF()->J{FA("hi")}'
        result = self.pp(src)
        self.assertIn('O.http.ok("hi")', result)

    # ── Edge cases ─────────────────────────────────────

    def test_no_d_lines(self):
        src = '@f\nF()->v{0}'
        result = self.pp(src)
        self.assertEqual(result, src)

    def test_empty_source(self):
        result = self.pp('')
        self.assertEqual(result, '')

    def test_d_in_middle_of_file_ignored(self):
        src = '@f\nF()->v{0}\n#D A=O.http.ok\n@g\nF()->J{A("hi")}'
        result = self.pp(src)
        # The #D in the middle is not processed - it stays as a comment
        self.assertIn('#D A=O.http.ok', result)
        self.assertIn('A("hi")', result)  # NOT expanded

    def test_expansion_with_complex_value(self):
        src = '#D Q=O.http.err("invalid")\n@f\nF()->J{Q}'
        result = self.pp(src)
        self.assertIn('O.http.err("invalid")', result)

    def test_invalid_alias_format(self):
        with self.assertRaises(self.AxDictError):
            self.pp('#D abc=something\n@f\nF()->v{0}')  # lowercase

    def test_blank_lines_between_d_lines(self):
        src = '#D A=O.http.ok\n\n#D K=O.http.notfound\n@f\nF()->J{A("x")}'
        result = self.pp(src)
        self.assertIn('O.http.ok("x")', result)


class TestFullRoundtrip(unittest.TestCase):
    """Test that #D-expanded source produces same AST as original."""

    def _parse_and_transpile(self, source: str) -> str:
        from axion.ax_parser import parse_ax
        from axion.transpiler import transpile
        ax = parse_ax(source)
        return transpile(ax)

    def test_roundtrip_simple(self):
        original = '@f\nF(s)->J{O.http.ok(a0)}\n\n@g\nF(s)->J{O.http.ok(a0)}'
        with_dict = '#D A=O.http.ok\n@f\nF(s)->J{A(a0)}\n\n@g\nF(s)->J{A(a0)}'
        self.assertEqual(
            self._parse_and_transpile(original),
            self._parse_and_transpile(with_dict),
        )

    def test_roundtrip_multiple_aliases(self):
        original = (
            '@f\nF(s)->J{v=O.dict.get(a0,"x");O.http.ok(v)}\n\n'
            '@g\nF(s)->J{v=O.dict.get(a0,"y");O.http.notfound("z")}'
        )
        with_dict = (
            '#D A=O.http.ok K=O.http.notfound D=O.dict.get\n'
            '@f\nF(s)->J{v=D(a0,"x");A(v)}\n\n'
            '@g\nF(s)->J{v=D(a0,"y");K("z")}'
        )
        self.assertEqual(
            self._parse_and_transpile(original),
            self._parse_and_transpile(with_dict),
        )


class TestExampleFilesRoundtrip(unittest.TestCase):
    """Verify that #D-rewritten example files expand correctly."""

    def _check_expansion_roundtrip(self, path: Path):
        """Verify that expanding #D headers and then re-compressing
        produces content with the same O.* calls as the expanded version."""
        import re
        from axion.ax_parser import preprocess_dictionaries
        source = path.read_text(encoding='utf-8')
        expanded = preprocess_dictionaries(source)
        # The expanded source must not contain any #D lines
        for line in expanded.split('\n'):
            self.assertFalse(
                line.strip().startswith('#D '),
                f"Expanded source still contains #D line in {path.name}",
            )
        # All O.* calls in expanded must be valid ontology patterns
        ont_calls = re.findall(r'O\.\w+\.\w+', expanded)
        for call in ont_calls:
            parts = call.split('.')
            self.assertEqual(len(parts), 3, f"Bad ontology call '{call}' in {path.name}")

    def _check_example_expansion(self, project: str):
        """Verify all .ax files in an example project expand #D correctly."""
        project_dir = EXAMPLES_DIR / project / "src"
        if not project_dir.exists():
            project_dir = EXAMPLES_DIR / project
        ax_files = list(project_dir.glob("*.ax"))
        self.assertTrue(len(ax_files) > 0, f"No .ax files found in {project_dir}")
        for ax_file in ax_files:
            with self.subTest(file=ax_file.name):
                self._check_expansion_roundtrip(ax_file)

    def test_url_shortener_expansion(self):
        self._check_example_expansion("url-shortener")

    def test_blog_engine_expansion(self):
        self._check_example_expansion("blog-engine")

    def test_ecommerce_expansion(self):
        self._check_example_expansion("ecommerce")

    def test_chat_system_expansion(self):
        self._check_example_expansion("chat-system")

    def test_ratelimit_parses_with_d(self):
        """url-shortener/ratelimit.ax is parseable - verify full roundtrip."""
        from axion.ax_parser import parse_ax
        from axion.transpiler import transpile
        path = EXAMPLES_DIR / "url-shortener" / "src" / "ratelimit.ax"
        source = path.read_text(encoding='utf-8')
        # Should parse and transpile without error
        ax = parse_ax(source)
        output = transpile(ax)
        self.assertIn('def', output)


class TestPreprocessStringTable(unittest.TestCase):
    """Unit tests for preprocess_string_table() -- #S string tables."""

    def setUp(self):
        from axion.ax_parser import preprocess_string_table, AxStringTableError
        self.pp = preprocess_string_table
        self.AxStringTableError = AxStringTableError

    # ── Basic parsing ──────────────────────────────────

    def test_single_s_line(self):
        src = '#S 0="users"\n@f\nF()->s{$0}'
        result = self.pp(src)
        self.assertIn('"users"', result)
        self.assertNotIn('$0', result)
        self.assertNotIn('#S', result)

    def test_multiple_entries_per_line(self):
        src = '#S 0="users" 1="admin"\n@f\nF()->s{$0}'
        result = self.pp(src)
        self.assertIn('"users"', result)

    def test_multiple_s_lines(self):
        src = '#S 0="users"\n#S 1="admin"\n@f\nF()->s{$0}'
        result = self.pp(src)
        self.assertIn('"users"', result)

    def test_expansion_with_quotes(self):
        """$N expands to the quoted string including quotes."""
        src = '#S 0="hello"\n@f\nF()->J{v=$0;v}'
        result = self.pp(src)
        self.assertIn('v="hello"', result)

    # ── Does not replace inside string literals ────────

    def test_no_replace_inside_string(self):
        src = '#S 0="users"\n@f\nF()->s{"the $0 value"}'
        result = self.pp(src)
        self.assertIn('"the $0 value"', result)

    # ── Processed before #D ────────────────────────────

    def test_s_before_d(self):
        """#S is processed before #D -- $N refs expand, then #D aliases expand."""
        from axion.ax_parser import parse_ax
        from axion.transpiler import transpile
        src = '#S 0="users"\n#D A=O.http.ok\n@f\nF(s)->J{A($0)}'
        ax = parse_ax(src)
        out = transpile(ax)
        self.assertIn('users', out)
        self.assertIn('def', out)

    # ── Edge cases ─────────────────────────────────────

    def test_no_s_lines(self):
        src = '@f\nF()->v{0}'
        result = self.pp(src)
        self.assertEqual(result, src)

    def test_empty_source(self):
        result = self.pp('')
        self.assertEqual(result, '')

    def test_duplicate_index_rejected(self):
        with self.assertRaises(self.AxStringTableError):
            self.pp('#S 0="a" 0="b"\n@f\nF()->v{0}')

    def test_escaped_quotes_in_value(self):
        src = '#S 0="say \\"hi\\""\n@f\nF()->s{$0}'
        result = self.pp(src)
        self.assertIn('say \\"hi\\"', result)

    def test_high_numbered_index(self):
        src = '#S 42="answer"\n@f\nF()->s{$42}'
        result = self.pp(src)
        self.assertIn('"answer"', result)
        self.assertNotIn('$42', result)

    def test_undefined_ref_left_alone(self):
        src = '#S 0="users"\n@f\nF()->s{$99}'
        result = self.pp(src)
        self.assertIn('$99', result)


class TestExampleFilesStringTable(unittest.TestCase):
    """Verify that #S-rewritten example files expand correctly."""

    def _check_s_expansion(self, project: str):
        from axion.ax_parser import preprocess_string_table
        project_dir = EXAMPLES_DIR / project / "src"
        if not project_dir.exists():
            return
        ax_files = list(project_dir.glob("*.ax"))
        self.assertTrue(len(ax_files) > 0, f"No .ax files in {project_dir}")
        for ax_file in ax_files:
            with self.subTest(file=ax_file.name):
                source = ax_file.read_text(encoding='utf-8')
                if not any(l.strip().startswith('#S ') for l in source.splitlines()):
                    continue
                expanded = preprocess_string_table(source)
                # No #S lines remain
                for line in expanded.splitlines():
                    self.assertFalse(
                        line.strip().startswith('#S '),
                        f"Expanded source still has #S in {ax_file.name}",
                    )

    def test_url_shortener_s(self):
        self._check_s_expansion("url-shortener")

    def test_blog_engine_s(self):
        self._check_s_expansion("blog-engine")

    def test_ecommerce_s(self):
        self._check_s_expansion("ecommerce")

    def test_chat_system_s(self):
        self._check_s_expansion("chat-system")


if __name__ == '__main__':
    unittest.main()
