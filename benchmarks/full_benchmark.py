#!/usr/bin/env python3
"""Axion Full Benchmark Suite — collects metrics and generates bar chart PNGs.

Reproducibility:
  - Built with Claude Code using Claude Opus 4.6 (1M context)
  - Run: python3 benchmarks/full_benchmark.py
  - Outputs: benchmarks/charts/*.png (charts), benchmarks/benchmark_results.md (summary table)
  - Requires: matplotlib, clang/gcc, rustc (optional)
"""

import matplotlib
matplotlib.use('Agg')

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from statistics import median

import matplotlib.pyplot as plt
import numpy as np

BASE = Path(__file__).resolve().parent.parent
DOCS = BASE / "docs"
DOCS.mkdir(exist_ok=True)
CHARTS = DOCS / "charts"
CHARTS.mkdir(exist_ok=True)

PROJECTS = ["url-shortener", "blog-engine", "ecommerce", "chat-system"]

# ── Colours ──────────────────────────────────────────────────────────────────
COL_AX   = "#00E676"   # Axion (#D+#S)
COL_AXE  = "#69F0AE"   # Axion expanded
COL_PY   = "#42A5F5"   # Python
COL_TS   = "#26C6DA"   # TypeScript
COL_RS   = "#FF7043"   # Rust
COL_C    = "#EF5350"   # C (gcc)

LANG_COLORS = {
    "Axion (#D+#S)": COL_AX,
    "Axion (expanded)": COL_AXE,
    "Python": COL_PY,
    "TypeScript": COL_TS,
    "Rust": COL_RS,
    "C (gcc)": COL_C,
}

AXIONC = BASE / "compiler" / "target" / "release" / "axionc"

# ── Helpers ──────────────────────────────────────────────────────────────────

def collect_files(directory: Path, ext: str) -> list:
    if not directory.exists():
        return []
    exclude = {"node_modules", "dist", "target", "__pycache__", ".git"}
    return sorted(f for f in directory.rglob(f"*{ext}")
                  if not any(p in exclude for p in f.parts))


def strip_comments(text: str, lang: str = "ax") -> str:
    lines = []
    in_block = False
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        if lang in ("c", "rs", "ts") and "/*" in s:
            in_block = True
        if in_block:
            if "*/" in s:
                in_block = False
            continue
        if lang == "ax":
            if s.startswith("#") and not s.startswith("#D") and not s.startswith("#S"):
                continue
        elif lang == "py":
            if s.startswith("#"):
                continue
        elif lang in ("c", "rs", "ts"):
            if s.startswith("//"):
                continue
        lines.append(line)
    return "\n".join(lines)


def count_tokens(text: str, lang: str = "ax") -> int:
    code = strip_comments(text, lang)
    return max(1, len(code.encode("utf-8")) * 10 // 35)


def count_lines(text: str, lang: str = "ax") -> int:
    count = 0
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        if lang == "ax" and s.startswith("#") and not s.startswith("#D") and not s.startswith("#S"):
            continue
        if lang == "py" and s.startswith("#"):
            continue
        if lang in ("c", "rs", "ts") and (s.startswith("//") or s.startswith("/*") or s.startswith("*")):
            continue
        count += 1
    return count


def measure_dir(directory: Path, ext: str, lang: str) -> dict:
    files = collect_files(directory, ext)
    total_bytes = total_lines = total_tokens = 0
    for f in files:
        text = f.read_text(errors="replace")
        total_bytes += len(text.encode("utf-8"))
        total_lines += count_lines(text, lang)
        total_tokens += count_tokens(text, lang)
    return {"files": len(files), "lines": total_lines, "tokens": total_tokens, "bytes": total_bytes}


# ── Dark-themed chart helpers ────────────────────────────────────────────────

def setup_dark():
    plt.rcParams.update({
        "figure.facecolor": "#1e1e2e",
        "axes.facecolor": "#1e1e2e",
        "axes.edgecolor": "#585b70",
        "axes.labelcolor": "#cdd6f4",
        "text.color": "#cdd6f4",
        "xtick.color": "#cdd6f4",
        "ytick.color": "#cdd6f4",
        "grid.color": "#313244",
        "grid.alpha": 0.5,
        "legend.facecolor": "#313244",
        "legend.edgecolor": "#585b70",
        "legend.labelcolor": "#cdd6f4",
        "font.size": 11,
    })


def add_bar_labels(ax, bars, fmt="{:.0f}"):
    for bar in bars:
        h = bar.get_height()
        if h > 0:
            ax.text(bar.get_x() + bar.get_width() / 2, h, fmt.format(h),
                    ha="center", va="bottom", fontsize=8, color="#cdd6f4")


def save(fig, name):
    fig.tight_layout()
    path = CHARTS / name
    fig.savefig(path, dpi=150, facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"  Saved {path}")


# ═══════════════════════════════════════════════════════════════════════════════
# 1 – Code Metrics (tokens, lines, bytes) per project per language
# ═══════════════════════════════════════════════════════════════════════════════

def collect_code_metrics():
    sys.path.insert(0, str(BASE))
    from axion.ax_parser import preprocess_dictionaries

    data = {}  # project -> lang -> {tokens, lines, bytes}
    for proj in PROJECTS:
        d = {}
        # Axion with #D+#S (as written)
        d["Axion (#D+#S)"] = measure_dir(BASE / "examples" / proj / "src", ".ax", "ax")

        # Axion expanded
        src_dir = BASE / "examples" / proj / "src"
        files = collect_files(src_dir, ".ax")
        exp_tokens = exp_lines = exp_bytes = 0
        for f in files:
            text = f.read_text()
            expanded = preprocess_dictionaries(text)
            exp_tokens += count_tokens(expanded, "ax")
            exp_lines += count_lines(expanded, "ax")
            exp_bytes += len(expanded.encode("utf-8"))
        d["Axion (expanded)"] = {"tokens": exp_tokens, "lines": exp_lines, "bytes": exp_bytes}

        # Other languages
        d["Python"] = measure_dir(BASE / "comparisons" / proj / "python", ".py", "py")
        d["TypeScript"] = measure_dir(BASE / "comparisons" / proj / "typescript", ".ts", "ts")
        d["Rust"] = measure_dir(BASE / "comparisons" / proj / "rust" / "src", ".rs", "rs")
        data[proj] = d

    return data


# ═══════════════════════════════════════════════════════════════════════════════
# 2 – Performance benchmarks (fib42, hello)
# ═══════════════════════════════════════════════════════════════════════════════

FIB_AX = """\
@fib
F(i)->i{a0<=1?a0:@fib(a0-1)+@fib(a0-2)}

@main
F()->v{O.io.print(O.conv.itoa(@fib(42)))}
"""

FIB_C = """\
#include <stdio.h>
#include <stdint.h>
int64_t fib(int64_t n) { return n <= 1 ? n : fib(n-1) + fib(n-2); }
int main() { printf("%lld\\n", fib(42)); return 0; }
"""

FIB_RS = """\
fn fib(n: i64) -> i64 { if n <= 1 { n } else { fib(n-1) + fib(n-2) } }
fn main() { println!("{}", fib(42)); }
"""


def time_cmd(cmd, runs=5, timeout=120):
    """Run command `runs` times, return median wall-clock seconds."""
    times = []
    for _ in range(runs):
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
        elapsed = time.perf_counter() - t0
        if proc.returncode != 0:
            return None
        times.append(elapsed)
    return median(times)


def compile_and_bench_fib():
    results = {}
    tmpdir = tempfile.mkdtemp(prefix="axion_bench_")

    # ── Write source files ──
    ax_path = os.path.join(tmpdir, "fib.ax")
    c_path = os.path.join(tmpdir, "fib.c")
    rs_path = os.path.join(tmpdir, "fib.rs")
    with open(ax_path, "w") as f: f.write(FIB_AX)
    with open(c_path, "w") as f: f.write(FIB_C)
    with open(rs_path, "w") as f: f.write(FIB_RS)

    # ── Axion → C → clang -O3 ──
    ax_bin_clang = os.path.join(tmpdir, "fib_ax_clang")
    try:
        proc = subprocess.run(
            [str(AXIONC), "build", ax_path, "-o", ax_bin_clang, "-O", "3", "--cc", "clang"],
            capture_output=True, text=True, timeout=30)
        if proc.returncode == 0:
            results["axion_clang_binary"] = os.path.getsize(ax_bin_clang)
            t = time_cmd([ax_bin_clang], runs=5, timeout=60)
            if t is not None:
                results["axion_clang_ms"] = round(t * 1000, 2)
    except Exception as e:
        results["axion_clang_error"] = str(e)

    # ── Axion → C → gcc -O3 ──
    ax_bin_gcc = os.path.join(tmpdir, "fib_ax_gcc")
    try:
        proc = subprocess.run(
            [str(AXIONC), "build", ax_path, "-o", ax_bin_gcc, "-O", "3", "--cc", "gcc"],
            capture_output=True, text=True, timeout=30)
        if proc.returncode == 0:
            results["axion_gcc_binary"] = os.path.getsize(ax_bin_gcc)
            t = time_cmd([ax_bin_gcc], runs=5, timeout=60)
            if t is not None:
                results["axion_gcc_ms"] = round(t * 1000, 2)
    except Exception as e:
        results["axion_gcc_error"] = str(e)

    # ── gcc -O3 (plain C) ──
    c_bin_gcc = os.path.join(tmpdir, "fib_c_gcc")
    try:
        subprocess.run(["gcc", "-O3", "-o", c_bin_gcc, c_path, "-lm"],
                       capture_output=True, timeout=30, check=True)
        results["c_gcc_binary"] = os.path.getsize(c_bin_gcc)
        t = time_cmd([c_bin_gcc], runs=5, timeout=60)
        if t is not None:
            results["c_gcc_ms"] = round(t * 1000, 2)
    except Exception as e:
        results["c_gcc_error"] = str(e)

    # ── clang -O3 (plain C) ──
    c_bin_clang = os.path.join(tmpdir, "fib_c_clang")
    try:
        subprocess.run(["clang", "-O3", "-o", c_bin_clang, c_path, "-lm"],
                       capture_output=True, timeout=30, check=True)
        results["c_clang_binary"] = os.path.getsize(c_bin_clang)
        t = time_cmd([c_bin_clang], runs=5, timeout=60)
        if t is not None:
            results["c_clang_ms"] = round(t * 1000, 2)
    except Exception as e:
        results["c_clang_error"] = str(e)

    # ── Rust (rustc -O) ──
    rs_bin = os.path.join(tmpdir, "fib_rs")
    try:
        subprocess.run(["rustc", "-O", "-o", rs_bin, rs_path],
                       capture_output=True, timeout=60, check=True)
        results["rust_binary"] = os.path.getsize(rs_bin)
        t = time_cmd([rs_bin], runs=5, timeout=60)
        if t is not None:
            results["rust_ms"] = round(t * 1000, 2)
    except Exception as e:
        results["rust_error"] = str(e)

    # ── Python (interpreter) ──
    py_fib = os.path.join(tmpdir, "fib.py")
    with open(py_fib, "w") as f:
        f.write("import sys; sys.setrecursionlimit(100000)\n")
        f.write("def fib(n):\n  if n<=1: return n\n  return fib(n-1)+fib(n-2)\n")
        f.write("print(fib(42))\n")
    try:
        t = time_cmd([sys.executable, py_fib], runs=1, timeout=600)
        if t is not None:
            results["python_ms"] = round(t * 1000, 2)
    except Exception as e:
        results["python_error"] = str(e)

    # Cleanup
    import shutil
    shutil.rmtree(tmpdir, ignore_errors=True)

    return results


# ═══════════════════════════════════════════════════════════════════════════════
# 3 – Compiler speed
# ═══════════════════════════════════════════════════════════════════════════════

def bench_compiler_speed():
    results = {}
    tmpdir = tempfile.mkdtemp(prefix="axion_cspeed_")
    ax_path = os.path.join(tmpdir, "fib.ax")
    with open(ax_path, "w") as f: f.write(FIB_AX)

    # axionc --time
    try:
        proc = subprocess.run(
            [str(AXIONC), "build", ax_path, "-o", os.path.join(tmpdir, "out"), "--time"],
            capture_output=True, text=True, timeout=30)
        # Parse timing from output
        for line in (proc.stdout + proc.stderr).splitlines():
            if "parse" in line.lower():
                m = re.search(r"([\d.]+)\s*(µs|us|ms|s)", line)
                if m:
                    val = float(m.group(1))
                    unit = m.group(2)
                    if unit in ("ms",): val *= 1000
                    elif unit in ("s",): val *= 1_000_000
                    results["axionc_parse_us"] = val
            if "codegen" in line.lower() or "emit" in line.lower():
                m = re.search(r"([\d.]+)\s*(µs|us|ms|s)", line)
                if m:
                    val = float(m.group(1))
                    unit = m.group(2)
                    if unit in ("ms",): val *= 1000
                    elif unit in ("s",): val *= 1_000_000
                    results["axionc_codegen_us"] = val
            if "total" in line.lower():
                m = re.search(r"([\d.]+)\s*(µs|us|ms|s)", line)
                if m:
                    val = float(m.group(1))
                    unit = m.group(2)
                    if unit in ("ms",): val *= 1000
                    elif unit in ("s",): val *= 1_000_000
                    results["axionc_total_us"] = val
    except Exception as e:
        results["axionc_error"] = str(e)

    # Python transpiler speed
    try:
        sys.path.insert(0, str(BASE))
        from axion.ax_parser import parse_ax
        from axion.transpiler_c import transpile_c

        source = Path(ax_path).read_text()
        times = []
        for _ in range(20):
            t0 = time.perf_counter()
            ast = parse_ax(source)
            transpile_c(ast)
            times.append(time.perf_counter() - t0)
        results["python_transpiler_us"] = round(median(times) * 1_000_000, 1)
    except Exception as e:
        results["python_transpiler_error"] = str(e)

    # gcc compile time
    c_path = os.path.join(tmpdir, "fib.c")
    with open(c_path, "w") as f: f.write(FIB_C)
    try:
        times = []
        for _ in range(5):
            t0 = time.perf_counter()
            subprocess.run(["gcc", "-O3", "-o", os.path.join(tmpdir, "gcc_out"), c_path, "-lm"],
                           capture_output=True, timeout=30, check=True)
            times.append(time.perf_counter() - t0)
        results["gcc_compile_us"] = round(median(times) * 1_000_000, 1)
    except Exception as e:
        results["gcc_compile_error"] = str(e)

    # rustc compile time
    rs_path = os.path.join(tmpdir, "fib.rs")
    with open(rs_path, "w") as f: f.write(FIB_RS)
    try:
        times = []
        for _ in range(3):
            t0 = time.perf_counter()
            subprocess.run(["rustc", "-O", "-o", os.path.join(tmpdir, "rs_out"), rs_path],
                           capture_output=True, timeout=60, check=True)
            times.append(time.perf_counter() - t0)
        results["rustc_compile_us"] = round(median(times) * 1_000_000, 1)
    except Exception as e:
        results["rustc_compile_error"] = str(e)

    import shutil
    shutil.rmtree(tmpdir, ignore_errors=True)
    return results


# ═══════════════════════════════════════════════════════════════════════════════
# CHARTS
# ═══════════════════════════════════════════════════════════════════════════════

def chart_grouped_bars(data, metric, ylabel, title, filename, langs=None):
    """Grouped bar chart: X = projects, bars = languages."""
    setup_dark()
    if langs is None:
        langs = ["Axion (#D+#S)", "Python", "TypeScript", "Rust"]
    n_proj = len(PROJECTS)
    n_lang = len(langs)
    x = np.arange(n_proj)
    width = 0.8 / n_lang

    fig, ax = plt.subplots(figsize=(10, 6))
    for i, lang in enumerate(langs):
        vals = [data[p].get(lang, {}).get(metric, 0) for p in PROJECTS]
        bars = ax.bar(x + i * width - (n_lang - 1) * width / 2, vals, width,
                      label=lang, color=LANG_COLORS.get(lang, "#888888"))
        add_bar_labels(ax, bars)

    ax.set_xticks(x)
    ax.set_xticklabels([p.replace("-", "\n") for p in PROJECTS])
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontsize=14, fontweight="bold", pad=12)
    ax.legend(loc="upper left", framealpha=0.8)
    ax.grid(axis="y", linestyle="--")
    save(fig, filename)


def chart_token_avg(data):
    """Chart 4 — average token ratio."""
    setup_dark()
    langs = ["Python", "TypeScript", "Rust"]
    ratios = {}
    for lang in langs:
        r = []
        for p in PROJECTS:
            ax_tok = data[p]["Axion (#D+#S)"]["tokens"]
            lang_tok = data[p][lang]["tokens"]
            if ax_tok > 0:
                r.append(lang_tok / ax_tok)
        ratios[lang] = sum(r) / len(r) if r else 0

    fig, ax = plt.subplots(figsize=(10, 6))
    labels = [f"vs {l}" for l in langs]
    vals = [ratios[l] for l in langs]
    colors = [LANG_COLORS[l] for l in langs]
    bars = ax.bar(labels, vals, color=colors, width=0.5)
    add_bar_labels(ax, bars, fmt="{:.2f}x")
    ax.axhline(y=1.0, color="#cdd6f4", linestyle="--", linewidth=1, alpha=0.6)
    ax.text(len(langs) - 0.5, 1.02, "parity (1.0x)", color="#cdd6f4", fontsize=9, alpha=0.7)
    ax.set_ylabel("Ratio (higher = Axion more compact)")
    ax.set_title("Axion Token Efficiency — Average Compression Ratio",
                 fontsize=14, fontweight="bold", pad=12)
    ax.grid(axis="y", linestyle="--")
    save(fig, "chart_tokens_avg.png")
    return ratios


def chart_perf_fib(perf):
    """Chart 5 — runtime fib(42)."""
    setup_dark()
    entries = []
    labels_colors = [
        ("Axion\n(clang)", "axion_clang_ms", COL_AX),
        ("Axion\n(gcc)", "axion_gcc_ms", COL_AXE),
        ("C (gcc)", "c_gcc_ms", COL_C),
        ("C (clang)", "c_clang_ms", "#FF8A65"),
        ("Rust", "rust_ms", COL_RS),
    ]
    for label, key, col in labels_colors:
        if key in perf:
            entries.append((label, perf[key], col))

    if not entries:
        print("  [skip] chart_perf_fib — no data")
        return

    fig, ax = plt.subplots(figsize=(10, 6))
    labels = [e[0] for e in entries]
    vals = [e[1] for e in entries]
    colors = [e[2] for e in entries]
    bars = ax.bar(labels, vals, color=colors, width=0.5)

    # Percentage labels relative to gcc
    baseline = perf.get("c_gcc_ms")
    for bar, val in zip(bars, vals):
        h = bar.get_height()
        lbl = f"{h:.0f}ms"
        if baseline and baseline > 0:
            delta = (val - baseline) / baseline * 100
            sign = "+" if delta >= 0 else ""
            lbl += f"\n({sign}{delta:.1f}%)"
        ax.text(bar.get_x() + bar.get_width() / 2, h, lbl,
                ha="center", va="bottom", fontsize=9, color="#cdd6f4")

    ax.set_ylabel("Execution Time (ms, lower = better)")
    ax.set_title("Runtime Performance — fib(42)", fontsize=14, fontweight="bold", pad=12)
    ax.grid(axis="y", linestyle="--")
    save(fig, "chart_perf_fib.png")


def chart_binary_size(perf):
    """Chart 6 — binary sizes."""
    setup_dark()
    entries = []
    labels_colors = [
        ("Axion\n(clang)", "axion_clang_binary", COL_AX),
        ("Axion\n(gcc)", "axion_gcc_binary", COL_AXE),
        ("C (gcc)", "c_gcc_binary", COL_C),
        ("C (clang)", "c_clang_binary", "#FF8A65"),
        ("Rust", "rust_binary", COL_RS),
    ]
    for label, key, col in labels_colors:
        if key in perf:
            entries.append((label, perf[key], col))

    if not entries:
        print("  [skip] chart_binary_size — no data")
        return

    fig, ax = plt.subplots(figsize=(10, 6))
    labels = [e[0] for e in entries]
    vals = [e[1] / 1024 for e in entries]  # KB
    colors = [e[2] for e in entries]
    bars = ax.bar(labels, vals, color=colors, width=0.5)
    add_bar_labels(ax, bars, fmt="{:.1f} KB")
    ax.set_ylabel("Binary Size (KB)")
    ax.set_title("Binary Size — fib(42)", fontsize=14, fontweight="bold", pad=12)
    ax.grid(axis="y", linestyle="--")
    save(fig, "chart_binary_size.png")


def chart_compile_speed(cspeed):
    """Chart 7 — compiler speed."""
    setup_dark()
    entries = []
    if "axionc_total_us" in cspeed:
        entries.append(("axionc\n(Rust)", cspeed["axionc_total_us"], COL_AX))
    elif "axionc_parse_us" in cspeed and "axionc_codegen_us" in cspeed:
        entries.append(("axionc\n(Rust)", cspeed["axionc_parse_us"] + cspeed["axionc_codegen_us"], COL_AX))
    if "python_transpiler_us" in cspeed:
        entries.append(("Python\ntranspiler", cspeed["python_transpiler_us"], COL_PY))
    if "gcc_compile_us" in cspeed:
        entries.append(("gcc -O3", cspeed["gcc_compile_us"], COL_C))
    if "rustc_compile_us" in cspeed:
        entries.append(("rustc -O", cspeed["rustc_compile_us"], COL_RS))

    if not entries:
        print("  [skip] chart_compile_speed — no data")
        return

    fig, ax = plt.subplots(figsize=(10, 6))
    labels = [e[0] for e in entries]
    vals = [e[1] for e in entries]
    colors = [e[2] for e in entries]
    bars = ax.bar(labels, vals, color=colors, width=0.5)

    # Smart label: use ms if > 1000us
    for bar, val in zip(bars, vals):
        h = bar.get_height()
        lbl = f"{val:.0f} us" if val < 1000 else f"{val/1000:.1f} ms"
        ax.text(bar.get_x() + bar.get_width() / 2, h, lbl,
                ha="center", va="bottom", fontsize=9, color="#cdd6f4")

    ax.set_ylabel("Time (µs)")
    ax.set_title("Compiler Speed — Parse + Codegen", fontsize=14, fontweight="bold", pad=12)
    ax.grid(axis="y", linestyle="--")
    save(fig, "chart_compile_speed.png")


def chart_compression_breakdown(data):
    """Chart 8 — stacked bar showing where savings come from."""
    setup_dark()
    fig, ax = plt.subplots(figsize=(10, 6))

    x = np.arange(len(PROJECTS))
    width = 0.5

    expanded_vals = []
    dict_savings_vals = []
    final_vals = []

    for p in PROJECTS:
        exp = data[p]["Axion (expanded)"]["tokens"]
        final = data[p]["Axion (#D+#S)"]["tokens"]
        dict_save = exp - final
        expanded_vals.append(exp)
        dict_savings_vals.append(dict_save)
        final_vals.append(final)

    # Bottom: final tokens (base syntax compression)
    bars1 = ax.bar(x, final_vals, width, label="Base syntax (kept)", color=COL_AX)
    # Middle: #D/#S savings
    bars2 = ax.bar(x, dict_savings_vals, width, bottom=final_vals,
                   label="#D/#S dictionary savings", color=COL_AXE, alpha=0.7)

    # Add labels
    for i, (f, d, e) in enumerate(zip(final_vals, dict_savings_vals, expanded_vals)):
        ax.text(i, e + 5, f"total: {e}", ha="center", fontsize=8, color="#cdd6f4")
        if d > 0:
            pct = d / e * 100
            ax.text(i, f + d / 2, f"-{pct:.0f}%", ha="center", va="center",
                    fontsize=9, color="#1e1e2e", fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels([p.replace("-", "\n") for p in PROJECTS])
    ax.set_ylabel("Tokens")
    ax.set_title("Token Compression Breakdown", fontsize=14, fontweight="bold", pad=12)
    ax.legend(loc="upper left", framealpha=0.8)
    ax.grid(axis="y", linestyle="--")
    save(fig, "chart_compression_breakdown.png")


# ═══════════════════════════════════════════════════════════════════════════════
# Summary Table
# ═══════════════════════════════════════════════════════════════════════════════

def build_summary(data, perf, cspeed, ratios):
    def avg_metric(lang, metric):
        vals = [data[p].get(lang, {}).get(metric, 0) for p in PROJECTS]
        return sum(vals) / len(vals) if vals else 0

    ax_tok = avg_metric("Axion (#D+#S)", "tokens")
    py_tok = avg_metric("Python", "tokens")
    ts_tok = avg_metric("TypeScript", "tokens")
    rs_tok = avg_metric("Rust", "tokens")

    ax_lin = avg_metric("Axion (#D+#S)", "lines")
    py_lin = avg_metric("Python", "lines")
    ts_lin = avg_metric("TypeScript", "lines")
    rs_lin = avg_metric("Rust", "lines")

    def r(val, ref):
        return f"{val/ref:.1f}x" if ref > 0 else "N/A"

    fib_ax = perf.get("axion_clang_ms")
    fib_rs = perf.get("rust_ms")
    fib_gcc = perf.get("c_gcc_ms")

    def delta_gcc(val):
        if val is None or fib_gcc is None or fib_gcc == 0:
            return "N/A"
        d = (val - fib_gcc) / fib_gcc * 100
        return f"{d:+.1f}%"

    def kb(key):
        v = perf.get(key)
        return f"{v/1024:.1f} KB" if v else "N/A"

    axionc_us = cspeed.get("axionc_total_us")
    if axionc_us is None and "axionc_parse_us" in cspeed:
        axionc_us = cspeed.get("axionc_parse_us", 0) + cspeed.get("axionc_codegen_us", 0)
    py_trans_us = cspeed.get("python_transpiler_us")

    lines = []
    lines.append("| Metric                    | Axion      | Python    | TypeScript | Rust      | C (gcc)   |")
    lines.append("|---------------------------|------------|-----------|------------|-----------|-----------|")
    lines.append(f"| Avg tokens (4 projects)   | {ax_tok:>10.0f} | {py_tok:>9.0f} | {ts_tok:>10.0f} | {rs_tok:>9.0f} | N/A       |")
    lines.append(f"| Avg lines (4 projects)    | {ax_lin:>10.0f} | {py_lin:>9.0f} | {ts_lin:>10.0f} | {rs_lin:>9.0f} | N/A       |")
    lines.append(f"| Token ratio vs Axion      | {'1.0x':>10} | {r(py_tok,ax_tok):>9} | {r(ts_tok,ax_tok):>10} | {r(rs_tok,ax_tok):>9} | N/A       |")
    lines.append(f"| fib(42) runtime (ms)      | {fib_ax if fib_ax else 'N/A':>10} | {'N/A':>9} | {'N/A':>10} | {fib_rs if fib_rs else 'N/A':>9} | {fib_gcc if fib_gcc else 'N/A':>9} |")
    lines.append(f"| fib(42) vs gcc -O3        | {delta_gcc(fib_ax):>10} | {'N/A':>9} | {'N/A':>10} | {delta_gcc(fib_rs):>9} | {'baseline':>9} |")
    lines.append(f"| Binary size (fib42)       | {kb('axion_clang_binary'):>10} | {'N/A':>9} | {'N/A':>10} | {kb('rust_binary'):>9} | {kb('c_gcc_binary'):>9} |")
    cs_ax = f"{axionc_us:.0f} µs" if axionc_us else "N/A"
    cs_py = f"{py_trans_us:.0f} µs" if py_trans_us else "N/A"
    lines.append(f"| Compile speed (parse+gen) | {cs_ax:>10} | {cs_py:>9} | {'N/A':>10} | {'N/A':>9} | {'N/A':>9} |")

    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    print("=" * 70)
    print("  AXION FULL BENCHMARK SUITE")
    print("=" * 70)

    # 1 — Code metrics
    print("\n[1/4] Collecting code metrics (tokens, lines, bytes)...")
    data = collect_code_metrics()
    for p in PROJECTS:
        d = data[p]
        print(f"  {p}: Axion={d['Axion (#D+#S)']['tokens']}tok  "
              f"Py={d['Python']['tokens']}tok  "
              f"TS={d['TypeScript']['tokens']}tok  "
              f"Rs={d['Rust']['tokens']}tok")

    # 2 — Performance (fib42)
    print("\n[2/4] Benchmarking fib(42) — this may take a few minutes...")
    perf = compile_and_bench_fib()
    for k, v in sorted(perf.items()):
        if "error" not in k:
            print(f"  {k}: {v}")

    # 3 — Compiler speed
    print("\n[3/4] Benchmarking compiler speed...")
    cspeed = bench_compiler_speed()
    for k, v in sorted(cspeed.items()):
        if "error" not in k:
            print(f"  {k}: {v}")

    # 4 — Charts
    print("\n[4/4] Generating charts...")

    chart_grouped_bars(data, "tokens", "Tokens (fewer = better)",
                       "LLM Token Count — Agent Output per Project",
                       "chart_tokens.png")

    chart_grouped_bars(data, "lines", "Lines of Code",
                       "Lines of Code by Project",
                       "chart_lines.png")

    chart_grouped_bars(data, "bytes", "Bytes",
                       "Byte Size by Project",
                       "chart_bytes.png")

    ratios = chart_token_avg(data)
    chart_perf_fib(perf)
    chart_binary_size(perf)
    chart_compile_speed(cspeed)
    chart_compression_breakdown(data)

    # Summary table
    print("\n" + "=" * 70)
    print("  SUMMARY")
    print("=" * 70 + "\n")

    table = build_summary(data, perf, cspeed, ratios)
    print(table)

    # Save markdown
    md_path = DOCS / "benchmark_results.md"
    with open(md_path, "w") as f:
        f.write("# Axion Benchmark Results\n\n")
        f.write(table + "\n\n")
        f.write("## Charts\n\n")
        for chart in ["chart_tokens.png", "chart_lines.png", "chart_bytes.png",
                       "chart_tokens_avg.png", "chart_perf_fib.png",
                       "chart_binary_size.png", "chart_compile_speed.png",
                       "chart_compression_breakdown.png"]:
            f.write(f"![{chart}](charts/{chart})\n\n")
    print(f"\nSaved: {md_path}")

    # Save JSON
    json_path = BASE / "benchmarks" / "full_results.json"
    with open(json_path, "w") as f:
        json.dump({"code_metrics": {p: {l: v for l, v in d.items()} for p, d in data.items()},
                    "perf_fib42": perf, "compiler_speed": cspeed}, f, indent=2, default=str)
    print(f"Saved: {json_path}")


if __name__ == "__main__":
    main()
