# pandas: totals per group

**Why it matters:** this is `GROUP BY` in pandas. The numbers are easy. Returning them in the
right shape is where people get stuck.

## The idea

`df.groupby("plan")` makes one pile per plan. Then say which column and what to do with it:

- `df.groupby("plan")["amount"].sum()` adds up, and `.mean()`, `.max()`, `.min()` work the same way.
- `.count()` counts the values that aren't missing. `.nunique()` counts different values.
- `df.groupby("plan").size()` counts rows.

**The shape.** The result is a Series: the plan names become its **index** (the row labels), not
a column. To return a normal table, use `.reset_index(name="total")`. It turns the index back
into a column and names the numbers.

The full pattern is **filter, group, calculate, reset**:

`df.groupby("plan")["amount"].sum().reset_index(name="total")`

Group on two columns with a list: `df.groupby(["plan", "state"])`.

`groupby` leaves out rows whose key is missing, and `.sum()` skips missing numbers.

## Worked example

> Write `average_order(orders)`. orders has columns store and amount. Leave out refunds (negative
> amounts). Return a DataFrame with columns store and average.

Say the plan first: *keep amounts of zero or more, one pile per store, average, then back to a
table.*

```python
import pandas as pd

def average_order(orders):
    sales = orders[orders["amount"] >= 0]
    return sales.groupby("store")["amount"].mean().reset_index(name="average")
```

Check it by hand: for store A with 10, 20 and -5, the refund is dropped and the average is 15.

## Traps

- **Returning the Series:** without `.reset_index(...)` there's no `store` column.
- **`.count()` when you want a total,** or `.sum()` when you want how many.
- **Filtering after grouping:** the refunds are already inside the numbers by then.
- **Reading the numbers without a name:** pass `name="..."` so the column is called what was asked.

## Check yourself

1. What is the index of `df.groupby("city")["sales"].sum()`?
2. How do you count rows per city as a table with columns city and n?
3. A group's amounts are 10 and a missing value. What do `.sum()` and `.count()` give?

## Answers

1. The city names.
2. `df.groupby("city").size().reset_index(name="n")`
3. 10 and 1.
