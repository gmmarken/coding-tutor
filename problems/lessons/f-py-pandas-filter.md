# pandas: choosing rows and columns

**Why it matters:** take-homes hand you a CSV, and pandas is how Python reads it. Choosing rows
and columns is the first step of every answer, and its syntax catches everyone at first.

## The idea

A **DataFrame** is a table. One column of it is a **Series**.

- `df["plan"]` is one column. `df[["id", "plan"]]` is a table with two. Note the double brackets.
- `df["seats"] > 10` compares every row at once. It gives a Series of True and False, a **mask**.
- `df[mask]` keeps the rows where the mask is True.

Combine masks with **`&`** (and), **`|`** (or) and **`~`** (not), and put **each comparison in
parentheses**:

`df[(df["seats"] > 10) & (df["plan"] == "pro")]`

For "one of several values": `df["plan"].isin(["pro", "team"])`.

Text columns have the string methods under `.str`: `df["plan"].str.strip().str.lower()`.

Filtering doesn't change `df`. Keep the result: `small = df[df["seats"] < 5]`.

## Worked example

> Write `pro_in_texas(accounts)`: the accounts whose plan is pro or team and whose state is TX.
> Return the columns name and plan.

Say the plan first: *two masks joined with &, then the two columns.*

```python
import pandas as pd

def pro_in_texas(accounts):
    paying = accounts["plan"].isin(["pro", "team"])
    texas = accounts["state"] == "TX"
    return accounts[paying & texas][["name", "plan"]]
```

Naming the masks makes it easy to read aloud, and you don't need the parentheses.

## Traps

- **`and` / `or` between masks:** `ValueError: The truth value of a Series is ambiguous`. Use
  `&` and `|`.
- **Missing parentheses:** `&` is applied before `>` and `==`, so `a > 1 & b == 2` goes wrong.
- **Single brackets for one column** give a Series. `df[["name"]]` is a table.
- **`==` with a list:** `df["plan"] == ["pro", "team"]` isn't "one of". Use `.isin`.

## Check yourself

1. What's the difference between `df["a"]` and `df[["a"]]`?
2. Fix this: `df[df["x"] > 1 and df["y"] < 5]`
3. A column has missing values. What does `df["seats"] > 10` give for those rows?

## Answers

1. The first is a Series, the second a DataFrame with one column.
2. `df[(df["x"] > 1) & (df["y"] < 5)]`
3. False, so they're filtered out.
