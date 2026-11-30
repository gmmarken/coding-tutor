# Python: list comprehensions

**Why it matters:** "keep some, change them, return a list" is so common that Python has a
one-line form for it. You'll read it in everyone's code and be expected to write it.

## The idea

This loop:

```python
result = []
for n in [1, 5, 8]:
    if n > 3:
        result.append(n * 10)
```

is the same as this **list comprehension**:

```python
result = [n * 10 for n in [1, 5, 8] if n > 3]
```

Read it in three parts:

- **What goes in the list:** `n * 10`
- **Where the values come from:** `for n in ...`
- **Which ones to keep:** `if n > 3` (you can leave this out)

Say it as "n times 10, for each n, if n is above 3". The `if` tests the *original* value, before
it's changed. So if you clean a value, clean it in the test as well.

Use one when it fits on a line and does one thing. If you need several steps, write the loop.

## Worked example

> Write `austin_names(users)`. Each user is a dict with "name" and "city". Return the names, in
> upper case, of users whose city is Austin. The city was typed by hand, with stray spaces and
> mixed case.

Say the plan first: *for each user, keep it if the cleaned city is austin, and put the
upper-case name in the list.*

```python
def austin_names(users):
    return [u["name"].upper() for u in users if u["city"].strip().lower() == "austin"]
```

Check it by hand: a user with city `" AUSTIN"` cleans to `"austin"`, so they're kept.

## Traps

- **Testing the raw value:** `if u["city"] == "austin"` misses `"Austin "`.
- **The `if` in the wrong place:** a filter goes at the *end*.
- **Using one only for its side effects,** such as `[print(x) for x in xs]`. Use a loop.
- **`[total += n ...]`:** you can't assign inside. Use `sum(...)` or a loop.

## Check yourself

1. What is `[len(w) for w in ["hi", "there"]]`?
2. What is `[n for n in [3, 0, 7] if n]`?
3. Rewrite "the ids of rows whose amount is above 100" as a comprehension.

## Answers

1. `[2, 5]`
2. `[3, 7]`. Zero counts as false, so it's dropped.
3. `[row["id"] for row in rows if row["amount"] > 100]`
