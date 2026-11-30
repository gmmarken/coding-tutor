# SQL: filtering groups (HAVING)

**Why it matters:** "customers with at least three open tickets" has two filters. One is about
each ticket and the other is about the count. Mixing them up is a classic live-coding slip.

## The idea

- `WHERE` filters **rows**, before grouping.
- `HAVING` filters **groups**, after grouping, so it can use `COUNT`, `SUM` and the others.

The order SQL works in: `FROM`, then `WHERE`, then `GROUP BY`, then `HAVING`, then `SELECT`,
then `ORDER BY`, then `LIMIT`. You write them in nearly the same order, with `SELECT` first.

To decide where a condition goes, ask: **could I check this by looking at one row on its own?**

- "The ticket is open": yes, so `WHERE`.
- "The customer has three of them": no, you need the whole group, so `HAVING`.

## Worked example

> Account managers with at least 27 customers, most customers first. Leave out customers with
> no manager. If two managers tie, sort by name.

Say the plan first: *"has a manager" is about one row, so WHERE. "At least 27" is about the
pile, so HAVING.*

```sql
SELECT account_manager, COUNT(*) AS customers
FROM customers
WHERE account_manager IS NOT NULL
GROUP BY account_manager
HAVING COUNT(*) >= 27
ORDER BY customers DESC, account_manager
```

That returns 3 rows. Without the `WHERE` there's a fourth: NULL forms a group of its own, and
27 customers happen to have no manager.

## Traps

- **`WHERE COUNT(*) >= 27`:** an error, because nothing has been counted yet.
- **A row filter on the wrong number:** "customers who owe at least $10,000" is about the
  *total*, so `HAVING SUM(amount_usd) >= 10000`. `WHERE amount_usd >= 10000` looks for single
  large invoices instead.
- **Leaving out the `WHERE`:** the groups then count every row, not just the ones you meant.
- **"More than 5" is `> 5`, "at least 5" is `>= 5`.**

## Check yourself

1. "Products with more than 40 live deployments": which part is `WHERE` and which is `HAVING`?
2. Can `HAVING` be used on a `SUM`?
3. NULL in the grouping column: do those rows disappear?

## Answers

1. `WHERE status = 'live'`, then `HAVING COUNT(*) > 40`.
2. Yes, on any aggregate.
3. No. They form one group whose key is NULL.
