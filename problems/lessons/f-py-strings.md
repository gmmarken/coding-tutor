# Python: functions and strings

**Why it matters:** every Python problem here asks for a function, and text typed by people
is messy. Cleaning a string and returning it is the smallest complete piece of work.

## The idea

A **function** takes inputs, does something, and hands back a result with `return`.

- `def shout(text):` starts a function called `shout` with one input, `text`.
- The indented lines under it are its body.
- `return` gives the answer back. Without it, the function gives back `None`.

A **string** is text in quotes. Strings have *methods*, which you call with a dot. Each one
returns a **new** string and leaves the original alone:

- `s.strip()` removes spaces from both ends.
- `s.lower()` and `s.upper()` change the case.
- `s.replace("a", "b")` swaps every `a` for `b`.
- You can chain them, left to right: `s.strip().lower()`.

To build text out of pieces, use an **f-string**: put `f` before the quote and any value
inside braces, such as `f"Hello, {name}"`.

## Worked example

> Write `file_name(title, year)` so that `file_name(" Q1 Report ", 2026)` gives
> `"q1_report_2026.csv"`.

Say the plan first: *trim the title, make it lower case, turn spaces into underscores, then
build the file name.*

```python
def file_name(title, year):
    clean = title.strip().lower().replace(" ", "_")   # " Q1 Report " -> "q1_report"
    return f"{clean}_{year}.csv"
```

Check it by hand: `" Q1 Report "` trims to `"Q1 Report"`, lowers to `"q1 report"`, and becomes
`"q1_report"`. Adding the year gives `"q1_report_2026.csv"`.

## Traps

- **`print` instead of `return`:** you see the answer on screen, but the caller gets `None`.
- **Calling a method and ignoring the result:** `title.strip()` alone changes nothing. Keep
  it: `title = title.strip()`.
- **Forgetting the parentheses:** `s.lower` is the method itself. `s.lower()` runs it.
- **Forgetting the `f`:** `"Hello, {name}"` is just text with braces in it.

## Check yourself

1. What is `" Hi ".strip().upper()`?
2. A function ends with `print(total)` and has no `return`. What does the caller get?
3. After `name = " Sam "` and then `name.strip()`, what is `name`?

## Answers

1. `"HI"`
2. `None`.
3. Still `" Sam "`. `strip()` returned a new string and nothing kept it.
