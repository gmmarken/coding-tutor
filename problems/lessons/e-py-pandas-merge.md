# pandas: joining tables (merge)

**Why it matters:** take-homes give you two or three files. `merge` is the SQL join of pandas,
with the same ways to go wrong.

## The idea

`left.merge(right, on="id", how="left")` joins on a column with the same name in both.

- `how="inner"` is the **default**: only matches. `"left"` keeps every row of the first table,
  and `"outer"` keeps both sides.
- Different names: `left_on="id", right_on="customer_id"`.
- Unmatched rows get missing values (`NaN`). Use `.fillna(0)` on a *count* column.
- `indicator=True` adds a `_merge` column: `"both"`, `"left_only"` or `"right_only"`. That's an
  easy anti-join.

**Fan-out is the same as in SQL.** If the key repeats on the right, left rows repeat. So
**aggregate the right table first**, to one row per key, then merge.

For "not in the other table" without a join: `df[~df["id"].isin(other["id"])]`.

## Worked example

> Write `store_totals(stores, orders)`: every store with its total sales, 0 if none. Columns
> store_id, city and total.

Say the plan first: *total per store first, left merge onto stores, fill the gaps with 0.*

```python
import pandas as pd

def store_totals(stores, orders):
    totals = orders.groupby("store_id")["amount"].sum().reset_index(name="total")
    out = stores.merge(totals, on="store_id", how="left")
    out["total"] = out["total"].fillna(0)
    return out[["store_id", "city", "total"]]
```

## Traps

- **Forgetting `how="left"`:** stores with no orders vanish.
- **Filling every column with 0:** a missing *city* isn't 0. Fill just the count column.
- **Merging before aggregating:** rows repeat, and later sums are inflated.
- **Columns in both tables with the same name** come back as `name_x` and `name_y`.

## Check yourself

1. What is the default for `how`?
2. 3 stores, and store 1 has 4 orders. How many rows does merging stores with raw orders (left) give?
3. How do you list customers with no orders?

## Answers

1. `"inner"`
2. 6: four for store 1, and one each for the other two.
3. `customers[~customers["id"].isin(orders["customer_id"])]`, or a left merge with `indicator=True`.
