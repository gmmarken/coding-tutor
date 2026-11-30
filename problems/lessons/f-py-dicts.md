# Python: dictionaries

**Why it matters:** "total per customer" in Python means a dictionary. It
comes up in nearly every data round.

## The idea

A **dictionary** (dict) looks up a value by its key: `price = {"basic": 10, "pro": 25}`.

- `price["pro"]` gives 25. A key that isn't there raises a `KeyError`.
- `price["team"] = 40` adds a key, or replaces its value if the key exists.
- `price.get("free", 0)` gives the value, or 0 if the key is missing. No error.
- `"pro" in price` is true or false. `len(price)` counts the keys.
- `for name, cost in price.items():` loops over the pairs.

**The running-total pattern.** Start with an empty dict. For each row, take the old total (or
0 if this is the first time), add, and store it back:

`totals[key] = totals.get(key, 0) + amount`

A **row** is often a dict too: `{"id": 7, "city": "Austin"}`. Read its parts with `row["city"]`.
If each row is a pair, you can unpack it in the loop: `for city, amount in rows:`.

## Worked example

> Write `visits_by_city(visits)`. Each visit is a dict such as `{"city": "Austin", "day": "Mon"}`.
> Return how many visits each city had.

Say the plan first: *start with an empty dict, and for each visit add 1 to its city.*

```python
def visits_by_city(visits):
    counts = {}
    for visit in visits:
        city = visit["city"]
        counts[city] = counts.get(city, 0) + 1
    return counts
```

Check it by hand on Austin, Boise, Austin: the dict goes `{Austin: 1}`, then
`{Austin: 1, Boise: 1}`, then `{Austin: 2, Boise: 1}`.

## Traps

- **`counts[city] + 1` the first time:** `KeyError`, because the key isn't there yet.
- **`counts[city] = amount`:** this replaces the old value, so only the last row survives.
- **`counts = {}` inside the loop:** it starts over on every row.
- **Looping over a dict directly** gives you only the keys. Use `.items()` for both.

## Check yourself

1. `d = {"a": 1}`. What are `d.get("b", 0)` and `d["b"]`?
2. After `d["a"] = 5` on that dict, how many keys are there?
3. What does `totals.get(key, 0)` do the first time a key is seen?

## Answers

1. `0`, and a `KeyError`.
2. One. The value of `"a"` was replaced.
3. It gives 0, so the sum starts from zero.
