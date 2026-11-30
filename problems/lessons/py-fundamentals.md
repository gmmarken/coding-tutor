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

> Count the customers at each email domain, from hand-typed addresses like
> `["ann@a.com", " Bo@A.com", "cy@b.org "]`, as `{"a.com": 2, "b.org": 1}`.

Say the plan first: *clean each address, take the part after the @, keep a running count.*

```python
def count_domains(emails):
    counts = {}                                      # domain -> how many
    for email in emails:
        domain = email.strip().lower().split("@")[-1]   # " Bo@A.com" -> "a.com"
        counts[domain] = counts.get(domain, 0) + 1
    return counts                                    # don't forget this line
```

Check it by hand on the example: the first address gives `a.com` 1, the second cleans to
`a.com` and gives 2, and the third gives `b.org` 1. Then an edge case: an empty list returns `{}`.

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
