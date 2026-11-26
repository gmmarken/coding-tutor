# Python fundamentals

**Why it matters:** live Python rounds for these roles are rarely clever algorithms. They're
"clean this data, count these things, return the right shape", done steadily and out loud.

## The idea

Most interview problems use five building blocks:

- **Strings:** `s.strip()` trims spaces, `s.lower()` / `s.upper()` change case,
  `s.split()` breaks on any whitespace, `" ".join(parts)` glues a list back together.
- **Lists:** ordered, can repeat. `items.append(x)`, `len(items)`, `items[0]`, `items[-1]`.
- **Dicts:** look up a value by key. `d.get(key, 0)` returns 0 when the key is missing, so
  `d[key] = d.get(key, 0) + 1` is the standard counter.
- **Sets:** no repeats, and `x in s` is instant. Use one to remember what you've seen.
- **Loops and comprehensions:** `for x in items:` walks a list. `[f(x) for x in items if test(x)]`
  builds a new list in one line. `sorted(items)` returns a sorted copy.

A function takes inputs and must `return` its answer. Forget the `return` and the caller
gets `None`.

## Worked example

> Count hand-typed priorities like `["P1", "p1", "P2 "]` as `{"P1": 2, "P2": 1}`.

Say the plan first: *clean each value, then keep a running count per cleaned value.*

```python
def count_priorities(priorities):
    counts = {}                          # cleaned priority -> how many
    for p in priorities:
        key = p.strip().upper()          # " p1" -> "P1"
        counts[key] = counts.get(key, 0) + 1
    return counts                        # don't forget this line
```

Check it by hand on the example: `"P1"` gives 1, `"p1"` cleans to `"P1"` and gives 2,
`"P2 "` cleans to `"P2"` and gives 1. Then check an edge case: an empty list returns `{}`.

## Traps

- **No `return`:** the function quietly returns `None`.
- **`=` vs `==`:** one assigns, the other compares.
- **Changing a list while looping over it:** build a new list instead.
- **`range(len(items) - 1)`:** misses the last item. Prefer `for item in items:`.
- **Forgetting edge cases:** empty input, one item, repeats, odd spacing or case.

## Check yourself

1. What does `" Acme   Co ".split()` return?
2. Why use `d.get(k, 0) + 1` instead of `d[k] + 1`?
3. You need to know whether you've already seen an id. List or set?

## Answers

1. `["Acme", "Co"]`: split with no argument splits on any run of whitespace and drops the empties.
2. `d[k]` raises a `KeyError` the first time you see `k`; `.get(k, 0)` starts it at 0.
3. A set: `x in my_set` is instant, while `x in my_list` checks every item.
