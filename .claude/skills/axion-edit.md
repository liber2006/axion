---
name: axion-edit
description: Edit, modify, fix, or refactor existing Axion code. Use when asked to "fix", "change", "modify", "update", "refactor", or "add feature to" existing .ax files.
---

# Editing Existing Axion Code

## Step 1: Read the headers

Every .ax file starts with #S and #D headers. Read them FIRST:
```
#S 0="checkout_sessions" 1="Product not found"
#D A=O.http.ok D=O.db.find G=O.http.err
```
Now you know: `A` = `O.http.ok`, `D` = `O.db.find`, `$0` = `"checkout_sessions"`.

## Step 2: Find relevant code

### axion grep — #D-aware search
Normal `grep` misses `O.http.ok` if it's aliased as `A`. Use:
```
axion grep "O.http.ok" src/
```
Expands #D before searching, shows both compact and expanded forms.

### axion refs — find all callers
```
axion refs validate src/
```
Shows every file and line that calls `@validate`.

### axion index — alias map across project
```
axion index src/
```
Shows which aliases map to what in each file.

## Step 3: Make your edits

- Write in the SAME compressed style as the existing file
- Use the SAME #D aliases already defined in the file's header
- Use the SAME #S string references

## Step 4: Update headers if needed

### Adding new ontology calls
If you add `O.http.created` and it'll appear 3+ times, add to #D:
```
#D A=O.http.ok D=O.db.find G=O.http.err Y=O.http.created
```

### Adding new repeated strings
If a new string appears 2+ times and is 8+ chars, add to #S:
```
#S 0="checkout_sessions" 1="Product not found" 2="new string here"
```

### Removing aliases
If you remove all uses of an alias, remove it from the header to keep it clean.

## Step 5: Update the spec

If you changed a function's signature or behavior, update the .spec file:
- New parameters → add to spec
- Changed return type → update spec
- New function → add spec entry
- Removed function → remove from spec

## Step 6: Validate

```bash
axion check file.ax --spec file.spec        # type errors
axion validate file.ax --spec file.spec     # contract satisfaction
axion humanize file.ax --spec file.spec     # review readable output
```

## Common Edit Patterns

### Add a parameter to existing function
1. Update .spec: add new param
2. Update .ax: change `F(i)->J` to `F(i,s)->J`, use `a1` in body
3. Update .log: add `a1=new_param_name`
4. Find all callers (`axion refs funcname src/`) and update them

### Add error handling to existing function
Wrap risky expression with `E()`:
```
# Before
v=O.conv.atoi(a0);
# After
v=E(O.conv.atoi(a0),0);
```

### Extract repeated logic into new function
1. Identify repeated pattern
2. Create new @ref with the pattern
3. Replace occurrences with `@ref(args)`
4. Add spec entry and log entry
