# Python: sets

**Why it matters:** "which ones are new?" and "which are in both lists?" are set questions.
Answering them with lists is longer, slower, and tends to leave repeats in.

## The idea

A **set** holds values with **no repeats** and **no order**.

- `set([3, 1, 3])` gives `{1, 3}`. An empty set is `set()`, because `{}` is an empty dict.
- `s.add(x)` adds a value. Adding it again changes nothing.
- `x in s` is quick however big the set is. On a list, Python checks one value at a time.

Compare two sets in one step:

- `a & b`: in both.
- `a - b`: in `a` but not in `b`. The order matters here.
- `a | b`: in either.

A set has no order, so if the answer must be a list in a known order, finish with
`sorted(s)`. It returns a sorted **list**.

## Worked example

> Write `all_tags(first, second)`: the different tags found in either list, sorted.

Say the plan first: *turn both lists into sets, combine them, sort the result into a list.*

```python
def all_tags(first, second):
    return sorted(set(first) | set(second))
```

Check it by hand: `["b", "a", "b"]` and `["c", "a"]` become `{a, b}` and `{a, c}`. Combined
that's `{a, b, c}`, which sorts to `["a", "b", "c"]`.

## Traps

- **`b - a` in place of `a - b`:** say it aloud, "in a, but not in b".
- **Returning a set when a list is asked for,** or relying on the order of a set.
- **A loop with `not in`** can leave repeats from the first list. Sets can't.
- **`s = {}`** makes a dict. Write `set()`.

## Check yourself

1. What is `len(set([2, 2, 5]))`?
2. `a = {1, 2, 3}` and `b = {3, 4}`. What are `a - b` and `b - a`?
3. Why wrap a set in `sorted()` before returning it?

## Answers

1. `2`
2. `{1, 2}` and `{4}`.
3. Sets have no order. `sorted` gives a list that's the same every time.
