# pandas

**Why it matters:** take-homes and data cases often hand you a CSV and ask for a number or a
table. pandas is SQL-shaped thinking in Python: filter, group, join, reshape.

## The idea

A **DataFrame** is a table; each column is a **Series**. The moves you'll use most:

| You want | pandas | SQL twin |
|---|---|---|
| some columns | `df[["a", "b"]]` | `SELECT a, b` |
| some rows | `df[df["status"] != "void"]` | `WHERE` |
| clean text | `df["p"].str.strip().str.upper()` | `UPPER(TRIM(p))` |
| count per group | `df.groupby("tier").size()` | `GROUP BY ... COUNT(*)` |
| sum per group | `df.groupby("tier", as_index=False)["amount"].sum()` | `SUM(amount) ... GROUP BY` |
| join | `a.merge(b, on="id", how="left")` | `LEFT JOIN` |
| not in the other table | `~a["id"].isin(b["id"])` | anti-join |
| group value on every row | `df.groupby("g")["x"].transform("median")` | window function |
| statuses as columns | `pd.crosstab(df["product"], df["status"])` | `CASE WHEN` pivot |
| drop repeats | `df.drop_duplicates(subset=[...], keep="first")` | `ROW_NUMBER() = 1` |

**The index:** `groupby` puts the group key in the index and returns a Series.
`.reset_index()` turns it back into a normal column, which is usually what you want to return.

## Worked example

> Customers have a hand-typed `region`. Return a DataFrame with `region` (cleaned) and
> `customers` (the count).

```python
import pandas as pd

def customers_by_region(customers):
    clean = customers["region"].str.strip().str.upper()    # a Series
    counts = clean.value_counts()                            # Series: index = region
    return counts.rename_axis("region").reset_index(name="customers")
```

Say it out loud: *clean the column, count each value, then turn the counts (a Series) back
into a two-column table.*

## Traps

- **Returning a Series when a table is asked for:** add `.reset_index(...)`.
- **Filtering with `and` / `or`:** use `&` / `|` with brackets: `df[(df.a > 1) & (df.b == "x")]`.
- **Chained assignment** (`df[df.x > 1]["y"] = 0`) may not change `df`. Use `df.loc[mask, "y"] = 0`.
- **Merging on a column with repeats** multiplies rows (fan-out), same as SQL.

## Check yourself

1. `df.groupby("tier")["amount"].sum()` returns what shape?
2. How do you keep only customers that have no deployment?
3. When do you use `transform` instead of `agg`?

## Answers

1. A Series indexed by tier. Add `.reset_index()` for a two-column DataFrame.
2. `customers[~customers["customer_id"].isin(deployments["customer_id"])]`.
3. When you need the group's value on every original row (same length as the frame), e.g. to fill gaps or compare each row to its group.
