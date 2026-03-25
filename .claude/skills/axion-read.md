---
name: axion-read
description: Understand and explain existing Axion code. Use when asked to "explain", "what does this do", "understand", "read", "decode", or "trace" Axion code.
---

# Reading Axion Code

## Decoding a .ax File

### 1. Read headers first
```
#S 0="users" 1="Product not found"     ← string table
#D A=O.http.ok D=O.db.find G=O.http.err ← ontology aliases
I store                                  ← imports
```

### 2. Expand mentally
When you see `D($0,a0)`, expand:
- `D` → `O.db.find` (from #D)
- `$0` → `"users"` (from #S)
- `a0` → first parameter
- Result: `O.db.find("users", first_param)`

### 3. Read the spec for names
The .spec tells you `a0` is actually `user_id` and the function is called `get_user`.

## Syntax Decoder

| You see | It means |
|---------|----------|
| `F(i,s)->J{...}` | Function taking int, string, returning dict |
| `a0`, `a1` | First and second parameters |
| `v=expr;` | Variable assignment |
| `O.x.y(args)` | Ontology call |
| `@name(args)` | Call another function |
| `cond?then:else` | Ternary / conditional |
| `C(cond){body}:{else}` | If/else block |
| `L(x,list){body}` | For loop |
| `W(cond){body}` | While loop |
| `M(expr){a:x,b:y,_:z}` | Match/switch |
| `E(try,fallback)` | Try/catch |
| `R expr` | Early return |
| `\1{a0*2}` | Lambda with 1 param |
| `expr\|>fn` | Pipe (fn(expr)) |
| `!expr` | Logical NOT |
| `&&` / `\|\|` | Logical AND / OR |

## Using Tools to Understand Code

### Humanize — get readable version
```bash
axion humanize file.ax --spec file.spec
```
Produces Python-like code with real names, docstrings, and comments.

### Visualize — see architecture
```bash
axion visualize file.ax --spec file.spec --view calls --html
```
Opens a Mermaid diagram showing function calls, with spec descriptions on each node.

### Grep — find patterns across files
```bash
axion grep "O.db.find" src/     # finds even through #D aliases
axion refs validate src/        # who calls @validate?
axion index src/                # what's aliased where?
```

## Reading Flow Example

Given:
```
#D A=O.http.ok D=O.db.find K=O.http.notfound
@get
F(s)->J{v=D("users",a0);v?A(v):K("user")}
```

Read as:
1. `F(s)->J` — takes a string, returns dict
2. `v=D("users",a0)` — query users table by first param → assign to v
3. `v?A(v):K("user")` — if found, return OK(v); else return 404("user")

With spec (`fn get_user(id: str) -> J, desc: "Fetch user by ID"`):
→ "Look up a user by ID in the users table. Return 200 with user data if found, 404 if not."

## Ontology Quick Reference

Most common calls you'll encounter:

| Call | Does |
|------|------|
| `O.io.print(x)` | Print to stdout |
| `O.str.fmt("{}",x)` | Format string |
| `O.list.map(l,fn)` | Map over list |
| `O.list.filter(l,fn)` | Filter list |
| `O.dict.get(d,k)` | Get dict value |
| `O.dict.set(d,k,v)` | Set dict value |
| `O.dict.has(d,k)` | Key exists? |
| `O.db.find(coll,q)` | DB find one |
| `O.db.findall(coll,q)` | DB find many |
| `O.http.ok(data)` | 200 response |
| `O.http.err(msg)` | 400 response |
| `O.http.notfound(msg)` | 404 response |
| `O.conv.json_enc(v)` | To JSON string |
| `O.conv.json_dec(s)` | From JSON string |
| `O.time.now()` | Current timestamp |
| `O.hash.uuid()` | Generate UUID |
| `O.validate.email(s)` | Valid email? |
