# SQL: comparing two lists (FULL OUTER JOIN)

**Why it matters:** "the two systems don't agree, find the differences" is everyday work in
customer-facing data jobs.

## The idea

A `FULL OUTER JOIN` keeps **unmatched rows from both sides**. Where one side has no match, its
columns are NULL. So it answers three questions at once:

- both ids present: in both lists
- right id is NULL: only on the left
- left id is NULL: only on the right

Two habits make it safe:

- **One row per key on each side first.** Use a CTE with `DISTINCT` or `GROUP BY`, so nothing
  fans out.
- **`COALESCE(a.id, b.id)`** for the key. Either side's id can be NULL, but never both.

To keep only the differences: `WHERE a.id IS NULL OR b.id IS NULL`. Label them with `CASE`.

Put each list's own filters **in its CTE**. In the final `WHERE`, they'd remove the very rows
you're looking for.

## Worked example

> Customers with a prod deployment or a staging deployment, but not both.

Say the plan first: *two lists of customers, one row each. Full join, keep those missing on one
side, and label which.*

```sql
WITH prod AS (
    SELECT DISTINCT customer_id FROM deployments WHERE environment = 'prod'
),
staging AS (
    SELECT DISTINCT customer_id FROM deployments WHERE environment = 'staging'
)
SELECT COALESCE(p.customer_id, s.customer_id) AS customer_id,
       CASE WHEN s.customer_id IS NULL THEN 'prod only' ELSE 'staging only' END AS issue
FROM prod AS p
FULL OUTER JOIN staging AS s ON s.customer_id = p.customer_id
WHERE p.customer_id IS NULL OR s.customer_id IS NULL
```

## Traps

- **A LEFT JOIN:** it finds only the left side's differences.
- **Selecting one side's id:** it's NULL for half the answer.
- **Repeats on either side:** the same id comes back several times.
- **A filter in the final `WHERE`,** such as `p.environment = 'prod'`, drops the rows where that
  side is NULL.

## Check yourself

1. 10 ids on the left, 8 on the right, 6 in common. How many rows does the full join give?
2. And how many differences?
3. Why do the filters go in the CTEs?

## Answers

1. 12: 6 matched, 4 only on the left, 2 only on the right.
2. 6.
3. They define each list. Afterwards, a missing side is NULL, and any comparison with it drops the row.
