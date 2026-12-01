# SQL: joins that multiply rows

**Why it matters:** this bug runs, looks plausible and inflates revenue. Interviewers plant it on
purpose.

## The idea

A customer has several invoices *and* several tickets. Join both to the customer and you get
**every invoice paired with every ticket**: 10 invoices and 5 tickets make 50 rows. Each invoice
is now counted 5 times. This is called **fan-out**.

Before joining, say for each table: *how many rows per key?* If **two** tables have many, don't
join them directly. Two ways out:

- **Aggregate first, then join.** One CTE per table, each with one row per key. This works for
  sums and counts.
- **`COUNT(DISTINCT id)`.** It repairs a count, because the repeats share an id. It can't repair
  a `SUM`.

**Two numbers from one table don't need two joins.** Put a `CASE` inside the aggregate:
`COUNT(CASE WHEN status = 'open' THEN ticket_id END)` counts only the open ones, because the rest
are NULL and `COUNT` skips them. `SUM(CASE WHEN ... THEN amount END)` works the same way.

After joining, use `LEFT JOIN` from the table that has every key, and `COALESCE(x, 0)` for keys
with nothing on one side.

## Worked example

> For each enterprise customer, the number of deployments and the number of tickets, zeros included.

Say the plan first: *deployments and tickets are both many per customer. Count each in its own
step, then join both counts to customers.*

```sql
WITH deployment_counts AS (
    SELECT customer_id, COUNT(*) AS n FROM deployments GROUP BY customer_id
),
ticket_counts AS (
    SELECT customer_id, COUNT(*) AS n FROM tickets GROUP BY customer_id
)
SELECT c.customer_id,
       COALESCE(d.n, 0) AS deployment_count,
       COALESCE(t.n, 0) AS ticket_count
FROM customers AS c
LEFT JOIN deployment_counts AS d ON d.customer_id = c.customer_id
LEFT JOIN ticket_counts AS t ON t.customer_id = c.customer_id
WHERE c.plan_tier = 'enterprise'
```

Each step has one row per customer, so neither join can repeat a customer.

## Traps

- **Summing after a many-to-many join.** Check the total against the table on its own.
- **`SUM(DISTINCT amount)`:** it also removes two *different* invoices with the same amount.
- **`COUNT(*)` after the join:** it counts pairs.
- **Inner joins between the steps:** customers with nothing on one side disappear.

## Check yourself

1. 4 invoices and 3 tickets for a customer. How many rows does a direct join give?
2. Does `COUNT(DISTINCT t.ticket_id)` fix the ticket count? And `SUM(i.amount_usd)`?
3. How can you check a suspicious total?

## Answers

1. 12.
2. Yes for the count. No for the sum, where each amount is still added 3 times.
3. Run the same `SUM` on that one table, with no join, and compare.
