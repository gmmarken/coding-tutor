# SQL: counting and totals

**Why it matters:** "how many?" sounds simple, but how many *what*? Counting rows when the
question means customers is one of the most common wrong answers in an interview.

## The idea

An **aggregate** turns many rows into one number.

- `COUNT(*)` counts rows.
- `COUNT(column)` counts the rows where that column **isn't NULL**.
- `COUNT(DISTINCT column)` counts the **different** values, ignoring NULL.
- `SUM`, `AVG`, `MIN` and `MAX` also skip NULLs. `MAX` of a date is the latest one.
- `ROUND(x, 1)` rounds to one decimal place.

With no other columns in the `SELECT`, the whole result is **one row**. `WHERE` still runs
first, so you aggregate only the rows that passed the filter.

Before you count, finish this sentence: *one row in this table is one ___.* If that isn't what
the question counts, you probably need `DISTINCT`.

## Worked example

> For paid invoices: how many are there, how many customers do they cover, how many have a
> paid date, and what do they add up to?

Say the plan first: *one row is one invoice. Customers repeat, so count them DISTINCT. Some
paid dates are missing, so count that column.*

```sql
SELECT COUNT(*) AS invoices,
       COUNT(DISTINCT customer_id) AS customers,
       COUNT(paid_date) AS with_paid_date,
       SUM(amount_usd) AS total_usd
FROM invoices
WHERE status = 'paid'
```

There are 1271 invoices, but far fewer customers, and a few of the invoices have no paid date.

## Traps

- **`COUNT(customer_id)` for "how many customers":** it counts rows, repeats included. Use
  `COUNT(DISTINCT customer_id)`.
- **`AVG(COALESCE(seats, 0))`:** it treats unknown as zero and drags the average down.
- **`COUNT(*)` for "how many have a date":** it counts the rows without one too.
- **An aggregate inside `WHERE`:** that's an error, because `WHERE` runs before any counting.

## Check yourself

1. Seats are 10, NULL and 30. What are `COUNT(*)`, `COUNT(seats)` and `AVG(seats)`?
2. 80 tickets came from 25 customers. Which count gives 25?
3. How do you find the earliest signup date?

## Answers

1. 3, 2 and 20. The average is 40 divided by the 2 known values.
2. `COUNT(DISTINCT customer_id)`
3. `MIN(signup_date)`
