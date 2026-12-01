# pandas: gaps and repeats

**Why it matters:** the first ten minutes of a data case are spent finding missing values and
duplicate rows. Filling them carelessly changes the answer.

## The idea

**Find gaps.** `df.isna().sum()` counts the missing values in each column.

**Fill gaps.** `df["x"].fillna(value)`. The value can be a number, or a **Series** with a value for
each row. To fill with the *group's* middle value:

`df.groupby("g")["x"].transform("median")`

`transform` gives one value **per original row**, lined up with the table. `groupby(...).median()`
gives one per group, which doesn't line up.

**Find repeats.** `df.duplicated(subset=["a", "b"]).sum()`.

**Remove repeats.** `df.drop_duplicates(subset=["a", "b"], keep="first")`. `subset` is the business
key. **Sort first**, so that "first" is the row you want to keep. Then `.reset_index(drop=True)`
renumbers the rows.

Work on a copy, `out = df.copy()`, so you don't change the table you were given.

## Worked example

> Write `clean_readings(readings)`. Columns: reading_id, sensor, taken_at, temp. Keep the
> highest reading_id for each sensor and time, then fill missing temps with the sensor's mean.

Say the plan first: *sort so the one to keep is last, drop repeats on the key, then fill with a
transform.*

```python
import pandas as pd

def clean_readings(readings):
    out = readings.sort_values("reading_id")
    out = out.drop_duplicates(subset=["sensor", "taken_at"], keep="last").copy()
    sensor_mean = out.groupby("sensor")["temp"].transform("mean")
    out["temp"] = out["temp"].fillna(sensor_mean)
    return out.reset_index(drop=True)
```

## Traps

- **Filling with the overall middle value** when each group has its own.
- **`drop_duplicates()` with no subset:** different ids mean nothing is a repeat.
- **Not sorting before `keep="first"`:** you keep whichever row came first.
- **Not assigning the result:** `df.fillna(0)` alone changes nothing.

## Check yourself

1. What does `transform("median")` return that `.median()` doesn't?
2. How do you keep the latest row for each customer?
3. Is filling with 0 the same as leaving a gap out of an average?

## Answers

1. A value for every original row, in the same order.
2. Sort by date, then `drop_duplicates(subset=["customer_id"], keep="last")`.
3. No. Zeros pull the average down.
