# Axion Benchmark Results

> Built with [Claude Code](https://claude.com/claude-code) using **Claude Opus 4.6 (1M context)**.
> Platform: macOS 15, Apple Silicon ARM64, Apple clang 17.0.0, rustc stable.
> Reproduce: `python3 benchmarks/full_benchmark.py`

| Metric                    | Axion      | Python    | TypeScript | Rust      | C (gcc)   |
|---------------------------|------------|-----------|------------|-----------|-----------|
| Avg tokens (4 projects)   |       6479 |     12748 |      10630 |     14547 | N/A       |
| Avg lines (4 projects)    |        321 |      1105 |       1029 |      1400 | N/A       |
| Token ratio vs Axion      |       1.0x |      2.0x |       1.6x |      2.2x | N/A       |
| fib(42) runtime (ms)      |      387.9 |       N/A |        N/A |    481.24 |    449.99 |
| fib(42) vs gcc -O3        |     -13.8% |       N/A |        N/A |     +6.9% |  baseline |
| Binary size (fib42)       |    32.8 KB |       N/A |        N/A |  432.5 KB |   32.7 KB |
| Compile speed (parse+gen) |   78465 µs |    139 µs |        N/A |       N/A |       N/A |

## Charts

![chart_tokens.png](charts/chart_tokens.png)

![chart_lines.png](charts/chart_lines.png)

![chart_bytes.png](charts/chart_bytes.png)

![chart_tokens_avg.png](charts/chart_tokens_avg.png)

![chart_perf_fib.png](charts/chart_perf_fib.png)

![chart_binary_size.png](charts/chart_binary_size.png)

![chart_compile_speed.png](charts/chart_compile_speed.png)

![chart_compression_breakdown.png](charts/chart_compression_breakdown.png)

