# SQL: running totals and moving averages

**Why it matters:** "cumulative revenue" and "smoothed trend" are in every dashboard, and they're
one clause apart.

## The idea

An `ORDER BY` inside the `OVER` makes an aggregate **grow row by row**:

`SUM(x) OVER (ORDER BY month)`: this row and everything before it. A running total.

A **frame** says which rows to include, counted from the current one:

`AVG(x) OVER (ORDER BY month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)`: this row and the two
before it. A 3-row moving average.

- "Last 3 months including this one" is **2** PRECEDING.
- The first rows have fewer than 3 to average. Include earlier months in the CTE, then filter
  them out at the end.
- Aggregate to one row per month first. The frame counts *rows*, so they have to be months.

Add `PARTITION BY` to restart for each group.

## Worked example

> Deployments gone live per month in 2025, with a running total through the year.

Say the plan first: *one row per month, then add up as we go.*

```sql
WITH monthly AS (
    SELECT CAST(date_trunc('month', went_live_at) AS DATE) AS month, COUNT(*) AS went_live
    FROM deployments
    WHERE went_live_at >= DATE '2025-01-01' AND went_live_at < DATE '2026-01-01'
    GROUP BY CAST(date_trunc('month', went_live_at) AS DATE)
)
SELECT month, went_live, SUM(went_live) OVER (ORDER BY month) AS total_so_far
FROM monthly
ORDER BY month
```

The last row's running total is the whole year, which is a quick check.

## Traps

- **`3 PRECEDING` for a 3-month average:** that's four rows.
- **No `ORDER BY` in the `OVER`:** you get the grand total on every row.
- **Filtering before the window:** the first months lose the rows they need.
- **A running total over raw rows** when you wanted one per month.

## Check yourself

1. Values 5, 3, 4. What is the running total?
2. Write the frame for a 7-day moving average over daily rows.
3. Which step decides when the running total starts?

## Answers

1. 5, 8, 12.
2. `ROWS BETWEEN 6 PRECEDING AND CURRENT ROW`
3. The filter in the CTE, because only its rows are added up.
