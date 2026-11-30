# SQL: missing values (NULL)

**Why it matters:** real tables have gaps. A filter that forgets them drops rows without any
error, so the count is wrong and nothing tells you.

## The idea

`NULL` means "we don't know". It isn't zero, and it isn't empty text.

Comparing anything with an unknown gives *unknown*, not true or false. `WHERE` keeps only the
rows where the condition is **true**, so a NULL row fails both of these:

- `seats < 10`: is an unknown number below 10? Unknown, so the row is dropped.
- `seats <> 10`: is it different from 10? Also unknown, so it's dropped too.

To ask about missing values directly:

- `seats IS NULL` keeps the rows with no value.
- `seats IS NOT NULL` keeps the rows with one.
- `seats = NULL` is **never** true.

To show something in place of a gap, use `COALESCE`. It returns the first value that isn't
NULL: `COALESCE(industry, 'unknown')` gives the industry, or `'unknown'` if there isn't one.

## Worked example

> Deployments whose seat count needs checking: fewer than 10 seats, or none recorded.

Say the plan first: *two ways to qualify, joined with OR. The second is a missing value, so it
needs IS NULL.*

```sql
SELECT deployment_id, product, seats
FROM deployments
WHERE seats < 10 OR seats IS NULL
```

That returns 52 rows. With `WHERE seats < 10` alone you get 45 rows: the 7 deployments with no
seat count vanish.

## Traps

- **`= NULL` or `<> NULL`:** these run and never match. Use `IS NULL` or `IS NOT NULL`.
- **"Everyone except X" written as `name <> 'X'`:** this also drops rows with no name. Decide
  whether they belong, and add `OR name IS NULL` if they do.
- **`AND` next to that `OR`:** put the `OR` in parentheses.
- **`COALESCE(seats, 0)`:** it turns "unknown" into "none", which may not be true.

## Check yourself

1. A row's region is NULL. Does `WHERE region <> 'NA'` keep it?
2. What does `COALESCE(NULL, 'none')` return?
3. How do you keep only the invoices that have a paid date?

## Answers

1. No. "Unknown is different from NA" is unknown, and `WHERE` keeps only true.
2. `'none'`, the first value that isn't NULL.
3. `WHERE paid_date IS NOT NULL`
