---
name: axion-review
description: Review, validate, and check Axion code quality. Use when asked to "check", "validate", "review", "audit", "is this correct", or before submitting code.
---

# Reviewing Axion Code

## Type Checking

```bash
axion check file.ax --spec file.spec           # errors only
axion check file.ax --spec file.spec --strict   # errors + warnings
```

### What it catches:
- Wrong number of arguments in function calls
- Variables used before assignment
- Return type mismatches (warning)
- Unused variables (warning)
- Dead code after return (warning)
- Spec contract violations (param count, types)

### Common type errors:
- Calling `@update(id, field, value)` when @update is `F(s,J)->J` (2 params, not 3)
- Using a variable before assigning: `F(i)->i{v+a0}` — `v` undefined
- `C(cond){body}` doesn't return a value — use `cond?then:else` for expressions

## Spec Validation

```bash
axion validate file.ax --spec file.spec
```

Checks:
- Every spec function has an implementation in .ax
- Parameter counts match
- Return types match
- Reports missing implementations and extras

## Humanize — Read the Output

```bash
axion humanize file.ax --spec file.spec
```

Reverse-compiles to readable Python-like code with:
- Full function names from spec
- Named parameters (not a0, a1)
- Docstrings from spec descriptions
- Pre/postcondition comments
- Ontology calls expanded to Python equivalents

Review this output to verify the logic makes sense.

## Visualize — Check Architecture

```bash
axion visualize file.ax --spec spec --view calls --html  # call graph
axion visualize src/main.ax --view modules               # module deps
axion visualize file.ax --view flow --fn get_user         # data flow
```

## Pre-Submit Checklist

1. `axion check <file.ax> --spec <spec>` — no type errors
2. `axion validate <file.ax> --spec <spec>` — contracts satisfied
3. `axion humanize <file.ax> --spec <spec>` — readable output makes sense
4. `axion stats <file.ax>` — verify token efficiency

For multi-file projects:
5. `axion grep <key_function> src/` — cross-module calls resolve
6. `axion visualize src/main.ax --view modules` — architecture is correct

## Checklist

- [ ] Every .spec function has a @ref in .ax
- [ ] Every @ref in .ax has a .spec entry
- [ ] Parameter counts match
- [ ] Return types consistent
- [ ] All O.* calls exist in std.ont or custom .ont
- [ ] .log maps every aN to a readable name
- [ ] No comments in .ax files
- [ ] Single-char variables where possible
- [ ] #D aliases used for 3+ occurrence patterns
- [ ] #S entries used for repeated strings
