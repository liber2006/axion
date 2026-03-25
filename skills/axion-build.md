---
name: axion-build
description: Compile, run, and deploy Axion code. Use when asked to "compile", "run", "execute", "build binary", "deploy", or work with FFI/extern C functions.
---

# Compiling and Running Axion

## Quick Commands

```bash
# Development (interpreted via Python)
axion run file.ax                              # transpile + execute
axion run file.ax --spec s.spec --ont o.ont    # with spec and ontology

# Production (native binary)
axion compile file.ax -o binary                # via Python transpiler → C → clang
axionc build file.ax -o binary                 # via Rust compiler → C → clang (faster)
axionc build file.ax -o binary --time          # show compilation timing

# Inspect generated C
axion emit-c file.ax                           # Python transpiler output
axionc emit-c file.ax                          # Rust compiler output (more optimized)
```

## Compilation Backends

```
.ax source
    ├──→ Python (axion run)           — interpreted, for dev
    ├──→ C → clang -O3 (axion compile) — fastest runtime
    ├──→ LLVM IR → native             — no C compiler needed
    └──→ x86-64 direct               — zero dependencies (PoC)
```

Recommended for production: `axionc build` (Rust compiler → C → clang -O3)

## FFI — Calling C Functions

Declare external C functions:
```
@extern my_c_function
X(i,s)->i

@main
F()->v{v=@my_c_function(42,"hello");O.io.print(v)}
```

- `X(types)->ret` declares the signature
- Call with `@name(args)` — same as any function
- Variadic: `X(s,...)->i` (like printf)
- Standard libc (puts, strlen, atoi, malloc, etc.) auto-detected

### Inline C
```
__C("printf(\"raw C code here\\n\");")
```
Embeds raw C in the generated output.

## What the Rust compiler optimizes

The generated C includes annotations that beat gcc -O3:

| Annotation | Effect |
|---|---|
| `__attribute__((const))` | Pure function — enables CSE, hoisting |
| `__attribute__((pure))` | Read-only — enables redundant call elimination |
| `__builtin_expect` | Branch prediction on base cases |
| `__attribute__((always_inline))` | Force-inline small functions |
| `__attribute__((noinline))` | Prevent over-inlining recursive functions |
| `__restrict__` | No pointer aliasing — enables vectorization |
| `__attribute__((nonnull))` | Null-check elimination |

All functions in a single compilation unit → whole-program optimization.

## Compilation Speed

| Component | Time |
|---|---|
| axionc parse | ~35 µs |
| axionc codegen | ~6 µs |
| clang -O3 link | ~60 ms |
| Total | ~60 ms |
