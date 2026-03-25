#!/usr/bin/env python3
"""Fair token benchmark: Axion (ax + spec) vs Python (with docs).

Compares agent output fairly by including all artifacts:
  1. Implementation only: .ax vs .py (stripped of comments/docstrings)
  2. Full agent output: .ax + .spec vs .py (with all docs)
  3. Implementation with #D+#S: .ax (with #D+#S) vs .py (stripped)
  4. Implementation with #D only: .ax (with #D) vs .py (stripped)

Also measures #D and #S overhead per file.
"""
import ast
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
PROJECTS = ["url-shortener", "blog-engine", "ecommerce", "chat-system"]

sys.path.insert(0, str(BASE))


def collect_files(directory: Path, ext: str) -> list[Path]:
    if not directory.exists():
        return []
    return sorted(directory.rglob(f"*{ext}"))


def estimate_tokens(text: str) -> int:
    """~3.5 bytes per token."""
    return max(1, len(text.encode("utf-8")) * 10 // 35)


def strip_python_docs(source: str) -> str:
    """Strip docstrings and comments from Python source."""
    # Remove comments
    lines = []
    for line in source.splitlines():
        s = line.strip()
        if s.startswith("#"):
            continue
        # Remove inline comments (crude but effective)
        in_str = False
        str_char = None
        result = []
        i = 0
        while i < len(line):
            ch = line[i]
            if in_str:
                result.append(ch)
                if ch == "\\" and i + 1 < len(line):
                    result.append(line[i + 1])
                    i += 2
                    continue
                if ch == str_char:
                    in_str = False
            else:
                if ch in ('"', "'"):
                    # Check for triple quote
                    if line[i:i+3] in ('"""', "'''"):
                        in_str = True
                        str_char = line[i:i+3]
                        result.append(line[i:i+3])
                        i += 3
                        continue
                    in_str = True
                    str_char = ch
                    result.append(ch)
                elif ch == "#":
                    break
                else:
                    result.append(ch)
            i += 1
        lines.append("".join(result))

    text = "\n".join(lines)

    # Remove docstrings using AST
    try:
        tree = ast.parse(text)
        docstring_lines = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)):
                if (node.body and isinstance(node.body[0], ast.Expr)
                        and isinstance(node.body[0].value, (ast.Constant, ast.Str))):
                    ds = node.body[0]
                    for ln in range(ds.lineno, ds.end_lineno + 1):
                        docstring_lines.add(ln)
        if docstring_lines:
            src_lines = text.splitlines()
            text = "\n".join(
                line for i, line in enumerate(src_lines, 1)
                if i not in docstring_lines
            )
    except SyntaxError:
        pass

    # Remove blank lines
    return "\n".join(line for line in text.splitlines() if line.strip())


def measure_ax_tokens(project: str) -> dict:
    """Measure .ax tokens with and without #D/#S expansion."""
    from axion.ax_parser import preprocess_dictionaries, preprocess_string_table

    src_dir = BASE / "examples" / project / "src"
    files = collect_files(src_dir, ".ax")

    total_with_ds = 0
    total_with_d_only = 0
    total_without_d = 0
    per_file = []

    for f in files:
        text = f.read_text(errors="replace")
        # Full expansion: #S then #D
        s_expanded = preprocess_string_table(text)
        fully_expanded = preprocess_dictionaries(s_expanded)

        # #D-only: expand #S refs back to strings (no #S benefit), keep #D
        s_expanded_no_s_headers = "\n".join(
            l for l in s_expanded.splitlines()
            if not l.strip().startswith("#S ")
        )
        d_only_expanded = preprocess_dictionaries(s_expanded_no_s_headers)

        tok_with_ds = estimate_tokens(text)
        tok_with_d_only = estimate_tokens(s_expanded_no_s_headers)
        tok_without = estimate_tokens(fully_expanded)

        # #D header cost
        d_lines = [l for l in text.splitlines() if l.strip().startswith("#D ")]
        d_header_tokens = estimate_tokens("\n".join(d_lines)) if d_lines else 0

        # #S header cost
        s_lines = [l for l in text.splitlines() if l.strip().startswith("#S ")]
        s_header_tokens = estimate_tokens("\n".join(s_lines)) if s_lines else 0

        # Body savings = tokens saved by aliases in body
        body_orig = "\n".join(
            l for l in text.splitlines()
            if not l.strip().startswith("#D ") and not l.strip().startswith("#S ")
        )
        body_exp = "\n".join(
            l for l in fully_expanded.splitlines()
            if not l.strip().startswith("#D ") and not l.strip().startswith("#S ")
        )
        body_savings = estimate_tokens(body_exp) - estimate_tokens(body_orig)

        net = body_savings - d_header_tokens - s_header_tokens

        total_with_ds += tok_with_ds
        total_with_d_only += tok_with_d_only
        total_without_d += tok_without

        per_file.append({
            "file": f.name,
            "with_ds": tok_with_ds,
            "with_d_only": tok_with_d_only,
            "without_d": tok_without,
            "d_header_cost": d_header_tokens,
            "s_header_cost": s_header_tokens,
            "body_savings": body_savings,
            "net_savings": net,
        })

    return {
        "total_with_ds": total_with_ds,
        "total_with_d_only": total_with_d_only,
        "total_without_d": total_without_d,
        "files": per_file,
    }


def measure_spec_tokens(project: str) -> int:
    spec_dir = BASE / "examples" / project / "specs"
    total = 0
    for f in collect_files(spec_dir, ".spec"):
        total += estimate_tokens(f.read_text(errors="replace"))
    return total


def measure_log_tokens(project: str) -> int:
    # Logs may be in various places
    total = 0
    for subdir in [BASE / "examples" / project / "logs",
                   BASE / "examples" / project / "src",
                   BASE / "examples" / project]:
        for f in collect_files(subdir, ".log"):
            total += estimate_tokens(f.read_text(errors="replace"))
    return total


def measure_python(project: str) -> dict:
    py_dir = BASE / "comparisons" / project / "python"
    files = collect_files(py_dir, ".py")
    full_tokens = 0
    stripped_tokens = 0
    for f in files:
        text = f.read_text(errors="replace")
        full_tokens += estimate_tokens(text)
        stripped_tokens += estimate_tokens(strip_python_docs(text))
    return {"full": full_tokens, "stripped": stripped_tokens, "files": len(files)}


def main():
    w = 100
    print(f"\n{'=' * w}")
    print(f"{'FAIR TOKEN BENCHMARK':^{w}}")
    print(f"{'Axion (ax + spec) vs Python (with docs)':^{w}}")
    print(f"{'=' * w}")

    # Accumulators for grand totals
    grand = {
        "ax_impl_ds": 0, "ax_impl_d_only": 0, "ax_impl_no_d": 0,
        "ax_spec": 0, "py_full": 0, "py_stripped": 0,
    }

    all_file_details = []

    for project in PROJECTS:
        print(f"\n{'-' * w}")
        print(f" PROJECT: {project}")
        print(f"{'-' * w}")

        ax = measure_ax_tokens(project)
        spec_tok = measure_spec_tokens(project)
        py = measure_python(project)

        ax_impl_ds = ax["total_with_ds"]
        ax_impl_d_only = ax["total_with_d_only"]
        ax_impl_no_d = ax["total_without_d"]
        ax_full = ax_impl_ds + spec_tok
        py_full = py["full"]
        py_stripped = py["stripped"]

        grand["ax_impl_ds"] += ax_impl_ds
        grand["ax_impl_d_only"] += ax_impl_d_only
        grand["ax_impl_no_d"] += ax_impl_no_d
        grand["ax_spec"] += spec_tok
        grand["py_full"] += py_full
        grand["py_stripped"] += py_stripped

        # Comparisons
        ratio1 = py_stripped / ax_impl_ds if ax_impl_ds else 0
        ratio2 = py_full / ax_full if ax_full else 0
        ratio3 = py_stripped / ax_impl_no_d if ax_impl_no_d else 0
        ratio4 = py_stripped / ax_impl_d_only if ax_impl_d_only else 0

        print(f"\n {'Component':<40} {'Tokens':>10}")
        print(f" {'-'*40} {'-'*10}")
        print(f" {'Axion .ax (with #D+#S)':<40} {ax_impl_ds:>10}")
        print(f" {'Axion .ax (with #D only)':<40} {ax_impl_d_only:>10}")
        print(f" {'Axion .ax (expanded, no #D/#S)':<40} {ax_impl_no_d:>10}")
        print(f" {'Axion .spec':<40} {spec_tok:>10}")
        print(f" {'Axion FULL (ax+spec)':<40} {ax_full:>10}")
        print(f" {'Python (with docs/comments)':<40} {py_full:>10}")
        print(f" {'Python (stripped)':<40} {py_stripped:>10}")

        print(f"\n {'Comparison':<50} {'Ratio':>10} {'Meaning':>25}")
        print(f" {'-'*50} {'-'*10} {'-'*25}")
        print(f" {'1. .ax(#D+#S) vs .py(stripped)':<50} {ratio1:>9.2f}x {'Py is larger':>25}")
        print(f" {'2. ax+spec vs .py(full)':<50} {ratio2:>9.2f}x {'Py is larger':>25}")
        print(f" {'3. .ax(no #D/#S) vs .py(stripped)':<50} {ratio3:>9.2f}x {'Py is larger':>25}")
        print(f" {'4. .ax(#D only) vs .py(stripped)':<50} {ratio4:>9.2f}x {'Py is larger':>25}")

        # #D+#S overhead detail
        print(f"\n #D+#S Overhead per file:")
        print(f" {'File':<25} {'#D+#S':>8} {'#D only':>8} {'No D/S':>8} {'#D hdr':>7} {'#S hdr':>7} {'Net':>7}")
        print(f" {'-'*25} {'-'*8} {'-'*8} {'-'*8} {'-'*7} {'-'*7} {'-'*7}")
        for fd in ax["files"]:
            print(f" {fd['file']:<25} {fd['with_ds']:>8} {fd['with_d_only']:>8} "
                  f"{fd['without_d']:>8} {fd['d_header_cost']:>7} {fd['s_header_cost']:>7} {fd['net_savings']:>7}")
            all_file_details.append(fd)

    # Grand totals
    print(f"\n{'=' * w}")
    print(f"{'GRAND TOTALS (ALL PROJECTS)':^{w}}")
    print(f"{'=' * w}")

    ax_ds = grand["ax_impl_ds"]
    ax_d_only = grand["ax_impl_d_only"]
    ax_no_d = grand["ax_impl_no_d"]
    ax_full = ax_ds + grand["ax_spec"]
    py_full = grand["py_full"]
    py_stripped = grand["py_stripped"]

    print(f"\n {'Metric':<45} {'Tokens':>10}")
    print(f" {'-'*45} {'-'*10}")
    print(f" {'Axion .ax (with #D+#S)':<45} {ax_ds:>10}")
    print(f" {'Axion .ax (with #D only)':<45} {ax_d_only:>10}")
    print(f" {'Axion .ax (expanded)':<45} {ax_no_d:>10}")
    print(f" {'Axion .spec (all)':<45} {grand['ax_spec']:>10}")
    print(f" {'Axion FULL (ax+spec)':<45} {ax_full:>10}")
    print(f" {'Python (with docs)':<45} {py_full:>10}")
    print(f" {'Python (stripped)':<45} {py_stripped:>10}")

    r1 = py_stripped / ax_ds if ax_ds else 0
    r2 = py_full / ax_full if ax_full else 0
    r3 = py_stripped / ax_no_d if ax_no_d else 0
    r4 = py_stripped / ax_d_only if ax_d_only else 0
    ds_savings = (1 - ax_ds / ax_no_d) * 100 if ax_no_d else 0
    d_only_savings = (1 - ax_d_only / ax_no_d) * 100 if ax_no_d else 0
    s_incremental = ds_savings - d_only_savings

    print(f"\n {'Comparison':<45} {'Ratio':>10}")
    print(f" {'-'*45} {'-'*10}")
    print(f" {'1. Impl: .ax(#D+#S) vs .py(stripped)':<45} {r1:>9.2f}x")
    print(f" {'2. Full: ax+spec vs .py(full)':<45} {r2:>9.2f}x")
    print(f" {'3. Impl: .ax(no #D/#S) vs .py(stripped)':<45} {r3:>9.2f}x")
    print(f" {'4. Impl: .ax(#D only) vs .py(stripped)':<45} {r4:>9.2f}x")
    print(f" {'#D+#S combined savings':<45} {ds_savings:>8.1f}%")
    print(f" {'#D only savings':<45} {d_only_savings:>8.1f}%")
    print(f" {'#S incremental savings':<45} {s_incremental:>8.1f}%")

    print(f"\n Interpretation:")
    print(f"   Comparison 1: Apples-to-apples with both #D and #S compression.")
    print(f"   Comparison 2: Full agent output (ax+spec) vs Python with all docs.")
    print(f"   Comparison 3: Without #D/#S savings, just syntactic compression.")
    print(f"   Comparison 4: With #D only, to isolate #S contribution.")

    # #D+#S net savings summary
    total_d_header = sum(f["d_header_cost"] for f in all_file_details)
    total_s_header = sum(f["s_header_cost"] for f in all_file_details)
    total_body_sav = sum(f["body_savings"] for f in all_file_details)
    total_net = sum(f["net_savings"] for f in all_file_details)
    print(f"\n #D+#S Analysis:")
    print(f"   Total #D header cost:   {total_d_header:>6} tokens")
    print(f"   Total #S header cost:   {total_s_header:>6} tokens")
    print(f"   Total body savings:     {total_body_sav:>6} tokens")
    print(f"   Net savings:            {total_net:>6} tokens")
    if ax_no_d > 0:
        print(f"   Net savings as %:       {total_net / ax_no_d * 100:>5.1f}%")

    print(f"\n{'=' * w}")


if __name__ == "__main__":
    main()
