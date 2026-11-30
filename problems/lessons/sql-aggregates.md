# SQL grouping and aggregates

**Why it matters:** "how many, how much, per what" is the core of every business question.
GROUP BY mistakes are quiet: the query runs and the number is wrong.

## The idea

- **GROUP BY** collapses rows into one row per group. Every selected column is either a
  group key or inside an aggregate (`COUNT`, `SUM`, `AVG`, `MIN`, `MAX`).
- **WHERE** filters rows *before* grouping. **HAVING** filters groups *after*, so it can use
  aggregates (`HAVING COUNT(*) > 45`).
- **COUNT(DISTINCT x)** counts different values ("active users", not "events").
- **Conditional aggregation:** `SUM(CASE WHEN status = 'live' THEN 1 ELSE 0 END)` counts only
  matching rows, which turns statuses into columns.
- **NULLs:** `AVG`, `SUM` and `COUNT(col)` skip NULLs. `COUNT(*)` counts every row.
- **Clean the key before grouping:** `GROUP BY UPPER(TRIM(region))`, or 'NA' and 'na '
  become separate groups.

## Worked example

> Starter customers per region (regions were typed by hand), only regions with more than 20,
> largest first.

Plan: *keep starter customers, clean the region, group on the cleaned value, count, keep the big
groups, sort.*

```sql
SELECT UPPER(TRIM(region)) AS region, COUNT(*) AS starter_customers
FROM customers
WHERE plan_tier = 'starter'
GROUP BY UPPER(TRIM(region))
HAVING COUNT(*) > 20
ORDER BY starter_customers DESC
```

And one row per product with a count per status:

```sql
SELECT product,
       SUM(CASE WHEN status = 'live' THEN 1 ELSE 0 END)    AS live,
       SUM(CASE WHEN status = 'churned' THEN 1 ELSE 0 END) AS churned
FROM deployments
GROUP BY product
```

## Traps

- **An aggregate in `WHERE`:** an error, or the wrong idea. Use `HAVING`.
- **`COUNT(*)` when the question counts customers but rows are events:** use `COUNT(DISTINCT ...)`.
- **`AVG(COALESCE(x, 0))`** drags the average down. Missing isn't zero.
- **`BETWEEN '2026-06-01' AND '2026-06-30'` on a timestamp** misses June 30 after midnight.
  Use `>= '2026-06-01' AND < '2026-07-01'`.

## Check yourself

1. WHERE or HAVING for "only invoices that aren't void"? And for "only tiers billing over $1M"?
2. A product has seats 10, NULL, 30. What's `AVG(seats)`, and what's `COUNT(*) - COUNT(seats)`?

## Answers

1. WHERE for the invoice status (a row filter), HAVING for the tier total (a group filter).
2. `AVG` is 20 (the NULL is skipped), and `COUNT(*) - COUNT(seats)` is 1, the number of missing seat counts.
