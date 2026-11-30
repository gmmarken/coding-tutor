# SQL window functions

**Why it matters:** "latest per customer", "top 3 per region", "change vs last month" and
"running total" are window functions, and they're the most common medium-level SQL ask.

## The idea

A window function computes a value *for each row* using other rows, **without collapsing
them** the way GROUP BY does.

```
function(...) OVER (PARTITION BY <group> ORDER BY <order> [frame])
```

- **PARTITION BY** restarts the calculation for each group (each customer, each region).
- **ORDER BY** sets the order inside the group.
- **Ranking:** `ROW_NUMBER()` gives 1, 2, 3 (ties broken arbitrarily); `RANK()` gives
  1, 1, 3; `DENSE_RANK()` gives 1, 1, 2.
- **Neighbours:** `LAG(x)` is the previous row's value, `LEAD(x)` the next one's.
- **Running and moving:** `SUM(x) OVER (ORDER BY month)` is a running total;
  `AVG(x) OVER (ORDER BY month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)` is a 3-row average.
- **You can't filter on a window in WHERE.** Compute it in a CTE or subquery, then filter outside.

## Worked example

> Each customer's most recently started deployment (higher deployment_id wins a tie).

Plan: *number each customer's deployments from newest to oldest, keep number 1.*

```sql
SELECT customer_id, deployment_id, started_at
FROM (
    SELECT customer_id, deployment_id, started_at,
           ROW_NUMBER() OVER (PARTITION BY customer_id
                              ORDER BY started_at DESC, deployment_id DESC) AS rn
    FROM deployments
) AS d
WHERE rn = 1
```

And month-over-month change, where the first month must compare with the one before:

```sql
WITH monthly AS (
    SELECT CAST(date_trunc('month', opened_at) AS DATE) AS month, COUNT(*) AS tickets
    FROM tickets
    WHERE opened_at >= TIMESTAMP '2025-12-01' AND opened_at < TIMESTAMP '2026-07-01'
    GROUP BY 1
)
SELECT month, tickets, tickets - LAG(tickets) OVER (ORDER BY month) AS change
FROM monthly
ORDER BY month
```

(Filter out December 2025 afterwards. Filtering it out first would leave January with no
previous month.)

## Traps

- **ROW_NUMBER when the question says "ties included":** use DENSE_RANK.
- **No tie-breaker in ORDER BY** gives results that can change between runs.
- **Filtering before the window** removes the rows LAG or a moving average needs.
- **Windows over raw rows when you meant per month:** aggregate in a CTE first.

## Check yourself

1. Scores 90, 90, 80. What do ROW_NUMBER, RANK and DENSE_RANK give?
2. Why can't you write `WHERE ROW_NUMBER() OVER (...) = 1`?

## Answers

1. ROW_NUMBER: 1, 2, 3 (the tied pair in either order). RANK: 1, 1, 3. DENSE_RANK: 1, 1, 2.
2. Window functions are computed after WHERE runs, so compute the number in a subquery or CTE and filter outside. DuckDB also offers `QUALIFY` for this.
