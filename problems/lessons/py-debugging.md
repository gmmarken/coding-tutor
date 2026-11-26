# Reading and fixing code

**Why it matters:** some loops hand you someone else's code, or AI-written code, and ask
what's wrong. They grade how you investigate as much as the fix.

## The idea

Debug like an investigator, out loud:

1. **Reproduce** with the smallest input that shows the problem.
2. **Predict, then compare:** work out by hand what each line *should* produce and find the
   first line where reality differs.
3. **Check the assumptions:** types, `None`, empty inputs, signs, what's being divided by.
4. **Fix the cause, not the symptom,** then re-run the example *and* an edge case.

Bugs come in a few families: **off-by-one** (`range(len(x) - 1)`), **wrong order or sign**
(`a - b` vs `b - a`), **wrong denominator** (dividing by all rows instead of the ones you
summed), **missing edge case** (empty list leads to division by zero), and **hidden shared
state** (a mutable default argument like `def f(x, items=[])`).

## Worked example

```python
def average_days(rows):          # rows: [{"start": 1, "end": 11}, {"start": 1, "end": None}, ...]
    total = 0
    for r in rows:
        if r["end"] is None:
            continue
        total += r["start"] - r["end"]       # bug 1: backwards, gives negative days
    return total / len(rows)                 # bug 2: counts the skipped rows
                                             # bug 3: crashes on [] (divide by zero)
```

Talk it through on a two-row example: the first row adds `1 - 11 = -10` (negative: wrong
order). We skipped row two but still divide by 2 (wrong denominator). And with no rows we
divide by zero. The fix keeps the values we actually use:

```python
def average_days(rows):
    days = [r["end"] - r["start"] for r in rows if r["end"] is not None]
    return sum(days) / len(days) if days else None
```

## Traps

- Fixing the first bug you see and stopping. There's often more than one.
- Changing code without re-running the failing example.
- Not saying *why* it was wrong. The explanation is half the grade.

## Check yourself

1. Why does `def add(tag, tags=[])` leak tags between calls?
2. What's the first thing you do with a bug report?

## Answers

1. The default list is created once, when the function is defined, so every call shares and mutates it. Use `tags=None`, then `tags = [] if tags is None else list(tags)`.
2. Reproduce it with the smallest input you can, so you can see it fail before you change anything.
