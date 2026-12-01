# SQL: building in steps (CTEs)

**Why it matters:** real questions need two or three steps, such as "the average *per customer*".
Doing them in one tangled query is where people freeze in live rounds.

## The idea

A **CTE** is a named step. You write it first, then use it like a table:

`WITH step_one AS (SELECT ...) SELECT ... FROM step_one`

- Give each step a name that says what **one row** is: `customer_totals`, `monthly`.
- Add more steps with commas. A later one can use an earlier one. Write `WITH` only once.
- Run each step on its own while you build, and check its row count.

You need a step whenever you **aggregate twice**. "Average tickets per customer" is a count for
each customer, then an average of those counts. You can't put `AVG(COUNT(*))` in one `SELECT`
with one `GROUP BY`.

You also need one to **group by something you calculated**, such as a size band made from a total.

## Worked example

> For each plan tier, the average paid total per paying customer, rounded to 2 places.

Say the plan first: *step one, one row per customer with their paid total. Step two, join the
tier and average those totals.*

```sql
WITH customer_totals AS (
    SELECT customer_id, SUM(amount_usd) AS paid_usd
    FROM invoices
    WHERE status = 'paid'
    GROUP BY customer_id
)
SELECT c.plan_tier, ROUND(AVG(ct.paid_usd), 2) AS avg_paid_usd
FROM customer_totals AS ct
JOIN customers AS c ON c.customer_id = ct.customer_id
GROUP BY c.plan_tier
```

`AVG(amount_usd)` grouped by tier would be the average *invoice*, a different question.

## Traps

- **Averaging the raw rows** when the question says "per customer".
- **A second `WITH`:** it's `WITH a AS (...), b AS (...)`.
- **A comma after the last step,** just before the main `SELECT`.
- **Losing rows between steps:** a customer with nothing to count has no row in step one.
  Decide whether they belong in the average.

## Check yourself

1. Why can't `AVG(COUNT(*))` work here?
2. 3 customers have 1, 2 and 9 tickets. What is the average per customer?
3. Where does a filter on the per-customer total go?

## Answers

1. There's one `GROUP BY` and two levels of grouping: per customer, then per tier.
2. 4. That's 12 tickets over 3 customers.
3. In the second step's `WHERE`, or as `HAVING` in the first.
