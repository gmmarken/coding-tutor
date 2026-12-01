# SQL: a group's number on every row (OVER)

**Why it matters:** "compared with its group's average" and "share of the total" need the detail
*and* the summary on one row. `GROUP BY` can't do that, because it collapses the rows.

## The idea

Put `OVER (...)` after an aggregate and it becomes a **window function**. It's calculated across
many rows, but **no rows are collapsed**.

- `AVG(seats) OVER (PARTITION BY product)`: the product's average, on every row.
- `SUM(x) OVER ()`: empty brackets mean *all* rows.
- `PARTITION BY` is like `GROUP BY`, without losing the rows.

**You can't use a window function in `WHERE`.** Windows are calculated after `WHERE`. Put it in a
CTE, then filter outside.

**Share of the total.** After a `GROUP BY`, a window works on the *grouped* rows:
`100.0 * COUNT(*) / SUM(COUNT(*)) OVER ()`. The inner `COUNT(*)` is the group's, and the window
adds all the groups up.

## Worked example

> Each enterprise customer with the number of enterprise customers in its (cleaned) region.

```sql
SELECT customer_id,
       UPPER(TRIM(region)) AS region,
       COUNT(*) OVER (PARTITION BY UPPER(TRIM(region))) AS in_region
FROM customers
WHERE plan_tier = 'enterprise'
```

> The share of deployments for each product, as a percentage with 1 decimal place.

```sql
SELECT product,
       COUNT(*) AS deployment_count,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct
FROM deployments
GROUP BY product
```

Say the plan for the second: *group first, then divide each group by the total of the groups.*

## Traps

- **`WHERE x > AVG(x) OVER (...)`:** an error. Use a CTE and filter outside.
- **Filtering first by accident:** rows removed by `WHERE` aren't in the average either.
- **Whole-number division** in some databases. Multiply by `100.0`.
- **`GROUP BY` when you need every row:** the detail is gone.

## Check yourself

1. 278 rows go in. How many come out of `AVG(seats) OVER (PARTITION BY product)`?
2. What do empty brackets, `OVER ()`, mean?
3. How do you keep only the rows above their group's average?

## Answers

1. 278.
2. The window is every row in the result.
3. Calculate the average in a CTE, then `WHERE seats > product_avg` in the query around it.
