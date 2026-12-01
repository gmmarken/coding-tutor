# Python: sorting and ranking

**Why it matters:** "top five customers" is counting, then sorting by the count. Sorting by
*part* of each item, with ties broken properly, is where most answers slip.

## The idea

`sorted(items)` gives a new sorted list. `key=` says **what to sort by**: a function that takes
one item and returns a value.

- `sorted(words, key=len)`: by length.
- `sorted(rows, key=lambda r: r["amount"])`: a `lambda` is a tiny function with no name.
- `reverse=True`: largest first.

**Ties: return a tuple.** Python compares the first parts, then the second if they're equal.

**Mixed directions:** "largest count first, then name A to Z" can't use `reverse`, which flips
both. Make the number negative instead: `key=lambda pair: (-pair[1], pair[0])`.

A dict's `.items()` gives (key, value) pairs, so counting then ranking is: count into a dict, sort
the pairs, and slice the first few with `[:n]`. A slice past the end is fine.

## Worked example

> Write `busiest_cities(visits, n)`: visits is a list of city names. Return the n most visited as
> [city, count] lists, most visits first, then A to Z.

Say the plan first: *count into a dict, sort by negative count then name, slice.*

```python
def busiest_cities(visits, n):
    counts = {}
    for city in visits:
        counts[city] = counts.get(city, 0) + 1
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    return [[city, count] for city, count in ranked[:n]]
```

Check it by hand on `["Rome", "Oslo", "Rome", "Lima"]` with n = 2: Rome has 2. Lima and Oslo tie
on 1, and Lima comes first, so the answer is `[["Rome", 2], ["Lima", 1]]`.

## Traps

- **`reverse=True` with a tie-breaker:** the names come out Z to A.
- **`items.sort()` returns `None`.** It sorts in place. `sorted(items)` returns the list.
- **Sorting the dict itself:** that gives you only the keys.
- **Slicing before sorting.**

## Check yourself

1. What is `sorted(["bb", "a", "ccc"], key=len, reverse=True)`?
2. Why `-pair[1]` and not `reverse=True`?
3. A list has 3 items. What is `items[:10]`?

## Answers

1. `["ccc", "bb", "a"]`
2. It reverses only the count. `reverse=True` would reverse the names too.
3. All three. No error.
