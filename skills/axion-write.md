---
name: axion-write
description: Write new Axion applications. Use when asked to "build", "create", "implement", or "write" something new in Axion. Covers syntax, #D/#S dictionaries, ontology, spec/ax/log file generation.
---

# Writing New Axion Code

Axion is an agent-optimized language. You write ultra-compact `.ax` code with per-file dictionaries. Humans read the `.spec` files and `axion humanize` output.

## Workflow

1. **Design the spec (.spec)** — human-readable contracts
2. **Define custom ontology (.ont)** if needed
3. **Plan #S string table** — list repeated strings, number by frequency
4. **Plan #D dictionary** — list repeated O.* calls, assign aliases
5. **Write implementation (.ax)** with #S + #D headers
6. **Run `axion check`** — fix type errors
7. **Write decision log (.log)**

## File Types

### .spec — Human-readable contract
```
@module users
@create
fn create_user(name: str, email: str) -> J
  pre: len(name) > 0 and "@" in email
  post: "id" in result
  desc: "Create user with validated email"
```

### .ax — Agent-optimized implementation
```
#S 0="users" 1="invalid email"
#D A=O.http.ok D=O.db.find G=O.http.err
@create
F(s,s)->J{O.validate.email(a1)?O.http.created(O.db.insert($0,{"name":a0,"email":a1})):G($1)}
```

### .log — Decision record
```
@create a0=name a1=email
  approach: validate_then_insert
  alt: insert_then_validate rejected:db_write_before_check
```

## #S String Table (write FIRST)

Factor repeated strings into `$N` references:
```
#S 0="users" 1="Product not found" 2="product_id"
```
- 2+ occurrences AND 4+ chars → always alias
- 1 occurrence AND 15+ chars → alias
- Number by frequency: 0 = most common

## #D Ontology Dictionary (write SECOND)

Alias repeated O.* calls:
```
#D A=O.http.ok D=O.db.find G=O.http.err K=O.http.notfound
```
- 3+ occurrences AND 8+ chars → alias
- Available single-char: A, D, G, H, K, P, Q, T, U, V, X, Y, Z
- Reserved (cannot use): F, I, S, L, W, C, M, E, R, N, O, J, B

### Quick templates:
**REST API:** `#D A=O.http.ok D=O.db.find H=O.db.findall K=O.http.notfound G=O.http.err`
**CLI/File:** `#D A=O.io.print D=O.fs.read H=O.fs.write K=O.str.fmt G=O.env.get`
**Data:** `#D A=O.list.map D=O.list.filter H=O.list.reduce K=O.str.fmt`

## Syntax Quick Reference

| Construct | Syntax | Example |
|-----------|--------|---------|
| Function | `F(types)->ret{body}` | `F(i,i)->i{a0+a1}` |
| If/Else | `C(cond){then}:{else}` | `C(a0>0){a0}:{0}` |
| For loop | `L(var,iter){body}` | `L(x,a0){O.io.print(x)}` |
| Match | `M(expr){pat:res,...}` | `M(a0){0:"zero",_:"other"}` |
| Try/Catch | `E(expr,fallback)` | `E(O.conv.atoi(a0),0)` |
| Return | `R expr` | `R O.http.err("fail")` |
| Lambda | `\N{body}` | `\1{a0*2}` |
| Pipe | `expr\|>fn` | `a0\|>O.list.sort` |
| Ternary | `cond?then:else` | `a0>0?a0:-a0` |
| Import | `I module` | `I store` |
| Extern | `@extern name` / `X(types)->ret` | `@extern puts` / `X(s)->i` |

Types: `s`=str, `i`=int, `f`=float, `b`=bool, `v`=void, `J`=dict, `L`=list

## Token Efficiency Rules

1. Use ontology over raw implementation: `O.list.map` > manual loop
2. Ternary for single expressions: `a0>0?a0:-a0`
3. Pipe chains for transforms: `a0|>f1|>f2|>f3`
4. Single-char variables: `v`, `w`, `x`
5. No comments in .ax — rationale in .log
6. Prefer functional patterns (map/filter/reduce)
7. Use `E()` for error handling
8. Use `M()` over chained ternaries for 3+ values
9. Inline simple logic — don't create helpers for one-liners

## Common Patterns

| Pattern | Code |
|---------|------|
| DB lookup or 404 | `v=D(c,id);v?A(v):K(c)` |
| Validate then act | `O.validate.email(a0)?action:G("bad")` |
| Safe parse | `E(O.conv.atoi(a0),0)` |
| List transform | `a0\|>O.list.filter(\1{a0>0})\|>O.list.map(\1{a0*2})` |
| Accumulator loop | `v=0;L(x,a0){v=v+x};v` |
| JSON file read | `O.conv.json_dec(O.fs.read(path))` |
| JSON file write | `O.fs.write(path,O.conv.json_enc(data))` |
