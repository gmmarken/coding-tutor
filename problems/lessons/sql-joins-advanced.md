# SQL joins, advanced

**Why it matters:** the basic joins get you a result. These are the cases where the result
is quietly wrong: rows doubled, rows missing, or a filter that empties the table.

## The idea

- **FULL OUTER JOIN** keeps unmatched rows from *both* sides. Use it to reconcile two
  systems ("in the CRM but not billed", "billed but not in the CRM"). `COALESCE(a.id, b.id)`
  gives you one id column.
- **Fan-out:** joining two "many" tables to the same parent multiplies rows. A customer with
  10 invoices and 5 tickets becomes 50 rows, so every invoice gets summed 5 times. Fix it by
  **aggregating each table to one row per key first**, then joining the summaries.
- **NOT IN and NULL:** `x NOT IN (subquery)` returns *nothing* if the subquery contains a
  NULL, because "x is not equal to unknown" is unknown. Use `NOT EXISTS`, or filter the NULLs out.
- **Per-row cutoffs:** when the limit differs per row ("events before *this deployment's*
  go-live"), it has to come from a join, compared in `WHERE` or `ON`.

## Worked example

> Each customer's paid revenue and number of deployments, side by side.

Plan out loud: *invoices and deployments are both "many per customer", so a direct join fans
out. I'll get one row per customer from each, then join.*

```sql
WITH paid AS (
    SELECT customer_id, SUM(amount_usd) AS paid_revenue
    FROM invoices WHERE status = 'paid'
    GROUP BY customer_id
),
deployment_counts AS (
    SELECT customer_id, COUNT(*) AS deployments
    FROM deployments
    GROUP BY customer_id
)
SELECT p.customer_id, p.paid_revenue, d.deployments
FROM paid AS p
JOIN deployment_counts AS d ON d.customer_id = p.customer_id
```

And the NULL-safe "no ticket was ever filed against this deployment":

```sql
SELECT d.deployment_id
FROM deployments AS d
WHERE NOT EXISTS (SELECT 1 FROM tickets AS t WHERE t.deployment_id = d.deployment_id)
```

## Traps

- **Sanity-check row counts after every join.** If the count jumped, ask "one row per what?"
- **`COUNT(DISTINCT ...)` to patch over fan-out** can hide it for counts, but sums stay inflated.
- **NOT IN over a column that has NULLs** returns no rows and no error.
- **A FULL OUTER JOIN without COALESCE** leaves the id NULL on one side.

## Check yourself

1. A query sums invoice amounts after joining invoices to tickets. Revenue looks 4x too high. Why?
2. `WHERE deployment_id NOT IN (SELECT deployment_id FROM tickets)` returns 0 rows. What happened?

## Answers

1. Fan-out: each invoice row repeats once per ticket of the same customer. Aggregate invoices to one row per customer before joining.
2. `tickets.deployment_id` contains NULLs, so every `NOT IN` comparison is unknown. Use `NOT EXISTS`, or add `WHERE deployment_id IS NOT NULL` inside the subquery.
