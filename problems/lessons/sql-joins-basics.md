# SQL joins, the basics

**Why it matters:** joins are the most-tested SQL topic in live rounds, and "explain inner
vs outer" comes up out loud. Most wrong answers are the wrong join or the wrong count.

## The idea

A join lines up rows from two tables on a shared key, such as `customer_id`.

- **INNER JOIN** keeps only rows that match on both sides. A customer with no deployment
  disappears.
- **LEFT JOIN** keeps every row from the left table. Where there's no match, the right
  side's columns come back as `NULL`.
- **Anti-join** ("rows with no match"): LEFT JOIN, then keep rows where the right side is
  `NULL`, or use `NOT EXISTS`.
- **Self-join:** the same table twice under two aliases, e.g. subsidiary and parent.
- **Counting after a LEFT JOIN:** `COUNT(*)` counts the NULL row as 1. `COUNT(t.ticket_id)`
  counts only real matches, so customers with none show 0.

Always ask: *what is one row after this join?* (one per customer? one per customer and ticket?)

## Worked example

> Every customer with no deployment at all.

Plan out loud: *start from customers, attach deployments, keep the customers where nothing
attached.*

```sql
SELECT c.customer_id, c.company_name
FROM customers AS c
LEFT JOIN deployments AS d ON d.customer_id = c.customer_id
WHERE d.deployment_id IS NULL
```

The same with `NOT EXISTS`, which reads as "customers for whom no deployment exists":

```sql
SELECT c.customer_id, c.company_name
FROM customers AS c
WHERE NOT EXISTS (SELECT 1 FROM deployments AS d WHERE d.customer_id = c.customer_id)
```

## Traps

- **An INNER JOIN when the question says "including those with none".**
- **`COUNT(*)` after a LEFT JOIN** turns 0 into 1.
- **Filtering the right table in `WHERE` after a LEFT JOIN** (e.g. `WHERE d.environment = 'prod'`)
  silently turns it back into an inner join. Put that condition in the `ON` clause instead.
- **Joining on the wrong key** (customer instead of deployment) multiplies rows.

## Check yourself

1. 208 customers, 42 with no deployment. How many customers does an INNER JOIN to deployments keep?
2. Why does `WHERE d.environment = 'prod'` break a LEFT JOIN?

## Answers

1. 166: only the customers that have at least one deployment (each appears once per deployment unless you deduplicate).
2. For unmatched customers `d.environment` is NULL, and `NULL = 'prod'` isn't true, so those rows are filtered out, exactly like an inner join.
