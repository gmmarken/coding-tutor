# SQL: comparing with the row before (LAG)

**Why it matters:** "change from last month" and "gap between orders" both look at a neighbouring
row. Without window functions they need an awkward self-join.

## The idea

- `LAG(x) OVER (ORDER BY month)` is the **previous** row's x.
- `LEAD(x) OVER (ORDER BY month)` is the **next** row's x.
- Add `PARTITION BY` to keep each customer's rows to themselves.

The first row has no previous one, so `LAG` gives NULL there. `LEAD` gives NULL on the last row.

Change since last month is `x - LAG(x) OVER (ORDER BY month)`. Build the months in a CTE first:
**aggregate, then compare.**

**Keep the row you compare with.** If the report starts in January and January needs December,
the CTE has to *include* December. Filter it out at the very end. If you filter first, January has
nothing to compare with.

## Worked example

> Deployments started per month, January to June 2026, with the change from the month before.

Say the plan first: *count per month from December, compare each with the one before, then drop
December.*

```sql
WITH monthly AS (
    SELECT CAST(date_trunc('month', started_at) AS DATE) AS month, COUNT(*) AS started
    FROM deployments
    WHERE started_at >= DATE '2025-12-01' AND started_at < DATE '2026-07-01'
    GROUP BY CAST(date_trunc('month', started_at) AS DATE)
),
compared AS (
    SELECT month, started, started - LAG(started) OVER (ORDER BY month) AS change
    FROM monthly
)
SELECT month, started, change
FROM compared
WHERE month >= DATE '2026-01-01'
ORDER BY month
```

## Traps

- **Filtering December out in the first step:** January's change is NULL.
- **Forgetting `PARTITION BY`:** one customer's first row is compared with another's last.
- **Months with no rows:** `LAG` takes the previous row that *exists*, which may be two months back.
- **The wrong sign:** this month minus last month.

## Check yourself

1. What does `LAG` give on the first row of each partition?
2. How do you find the longest gap between a customer's tickets?
3. Why not filter the report's months in the first CTE?

## Answers

1. NULL.
2. `LEAD` or `LAG` the date within each customer, subtract, then take the `MAX` outside.
3. The month before the first one is needed for its comparison.
