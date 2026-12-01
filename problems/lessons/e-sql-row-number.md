# SQL: the latest one for each (ROW_NUMBER)

**Why it matters:** "each customer's most recent ticket" is probably the most asked medium SQL
question there is.

## The idea

`ROW_NUMBER() OVER (PARTITION BY group ORDER BY something)` numbers the rows **inside each
group**: 1, 2, 3, and starts again for the next group.

- `PARTITION BY`: who gets their own numbering.
- `ORDER BY` **inside** the `OVER`: which row is number 1.
- Add a tie-breaker, usually an id, so number 1 is always the same row.

The pattern has two parts: **number the rows in a CTE, then keep `rn = 1` outside.** You can't
filter on it in the same `SELECT`.

Why not `MAX(date)` with `GROUP BY`? That gives you the date, but not the rest of that row.

## Worked example

> Each account manager's most recently signed customer: manager, customer_id, signup_date. Lower
> customer_id first on a tie. Leave out customers with no manager.

Say the plan first: *number each manager's customers from newest to oldest, keep number 1.*

```sql
WITH numbered AS (
    SELECT account_manager, customer_id, signup_date,
           ROW_NUMBER() OVER (
               PARTITION BY account_manager
               ORDER BY signup_date DESC, customer_id
           ) AS rn
    FROM customers
    WHERE account_manager IS NOT NULL
)
SELECT account_manager, customer_id, signup_date
FROM numbered
WHERE rn = 1
```

## Traps

- **No `DESC`:** you get the *first* one, not the latest.
- **No tie-breaker:** the answer can change between runs.
- **`WHERE rn = 1` in the same `SELECT`:** it isn't calculated yet.
- **Filtering in the wrong place:** "their latest ticket, if it's open" filters outside, after
  numbering. "Their latest open ticket" filters inside, before.

## Check yourself

1. 5 managers with 8 customers each. How many rows have `rn = 1`?
2. What does leaving out `PARTITION BY` do?
3. "The latest invoice, only if it's unpaid": where does the unpaid filter go?

## Answers

1. 5, one each.
2. All the rows form one group, so only one row gets number 1.
3. Outside, next to `rn = 1`.
