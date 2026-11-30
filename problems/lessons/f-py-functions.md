# Python: functions that handle awkward input

**Why it matters:** the first version usually works on the example. Interviewers then ask "what
if it's empty?" or "what if there's a missing value?" Handling that is the actual test.

## The idea

**Default values.** `def label(name, width=20):` lets the caller leave `width` out. Parameters
with a default come after the ones without.

**Early return.** Deal with the special case first and leave: `if not values: return None`. The
rest of the function can then assume normal input.

**None** is Python's "no value". Test it with `is None` or `is not None`.

**Truthiness.** In an `if`, these all count as false: `None`, `0`, `""`, `[]`, `{}`. So `if x:`
doesn't mean "x was given". It also throws away a real **zero**. When 0 is a valid value, write
`if x is not None:`.

Before coding, list the awkward inputs: empty, one value, missing, zero, all missing. Decide
what each should return.

## Worked example

> Write `longest(words, default="none")`: the longest word, ignoring `None`. If there's no word
> at all, return `default`.

Say the plan first: *keep the real words, return early if there are none, then find the longest.*

```python
def longest(words, default="none"):
    best = None
    for word in words:
        if word is None:
            continue                 # skip to the next word
        if best is None or len(word) > len(best):
            best = word
    if best is None:
        return default
    return best
```

Check the awkward inputs: `[]` and `[None]` both give `"none"`, and `["a", None, "abc"]` gives
`"abc"`. And `["", None]` gives `""`, which is a real word here, just a short one.

## Traps

- **`if not x` when 0 is a real value:** it treats zero as missing.
- **Dividing by a count that can be 0:** a `ZeroDivisionError` on empty input.
- **`== None`:** it usually works, but `is None` is the correct test.
- **A list or dict as a default** (`def f(items=[])`): it's shared between calls. Use `None`
  and create it inside.

## Check yourself

1. `def f(a, b=2): return a + b`. What is `f(5)`?
2. Which of these are false in an `if`: `0`, `"0"`, `[]`, `None`?
3. Half of a list is `None`. What do you divide by to average the known values?

## Answers

1. `7`
2. `0`, `[]` and `None`. `"0"` is text with something in it, so it's true.
3. The number of known values, and check that it isn't 0 first.
