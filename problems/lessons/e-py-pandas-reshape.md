# pandas: turning values into columns

**Why it matters:** people want to read "one row per product, one column per status". Data comes
the other way round, one row per event.

## The idea

`pd.crosstab(df["row"], df["col"])` **counts** each combination. The first column's values become
the rows and the second's become the columns. Combinations that never occur get 0.

Two fixes turn it into an ordinary table:

- `.reset_index()` moves the row labels into a column.
- `table.columns.name = None` removes the leftover label over the columns.

**Choose the columns yourself.** A value that never appears gets no column. To guarantee the list
and its order: `.reindex(columns=["a", "b"], fill_value=0)`. It also drops values you didn't list.

For sums instead of counts:
`df.pivot_table(index="row", columns="col", values="amount", aggfunc="sum", fill_value=0)`

The other direction, columns into rows, is `melt`.

## Worked example

> Write `sizes_by_store(sales)`. sales has columns store and size. One row per store, with the
> columns S, M and L, always present, each a count.

Say the plan first: *cross-tabulate, fix the columns I want, then move store back to a column.*

```python
import pandas as pd

def sizes_by_store(sales):
    table = pd.crosstab(sales["store"], sales["size"])
    table = table.reindex(columns=["S", "M", "L"], fill_value=0)
    table.columns.name = None
    return table.reset_index()
```

## Traps

- **Forgetting `.reset_index()`:** the row names aren't a column.
- **Relying on a value being in the data:** use `reindex` for a fixed set of columns.
- **Messy values become extra columns:** clean the text first.
- **`pivot_table` averages by default.** Say `aggfunc="sum"`.

## Check yourself

1. Which argument of `crosstab` becomes the columns?
2. No sale was size L. Does `crosstab` make an L column?
3. What does `reindex(columns=[...])` do with a column you don't list?

## Answers

1. The second.
2. No. `reindex` with `fill_value=0` adds it.
3. It drops it.
