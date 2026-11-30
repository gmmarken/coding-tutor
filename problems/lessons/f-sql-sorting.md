# SQL: sorting and top N

**Why it matters:** "show me the ten biggest" is one of the most common questions anyone asks
about data. And a top 10 that changes every time you run it looks broken.

## The idea

A table has no order of its own. If you don't ask for one, the rows can come back in any order.

- `ORDER BY column` sorts the result, smallest first. That's also called ascending, `ASC`.
- `ORDER BY column DESC` puts the largest, or the latest date, first.
- `LIMIT 10` keeps only the first 10 rows, **after** sorting.

The clauses go in this order: `SELECT`, `FROM`, `WHERE`, `ORDER BY`, `LIMIT`.

**Ties:** when two rows have the same value, SQL may put either one first. Add more columns
to say who wins: `ORDER BY amount DESC, name` sorts by amount, and *within equal amounts* by
name. Finish with something unique, such as an id, so the order is always the same.

**`DESC` belongs to one column.** In `ORDER BY a, b DESC`, only `b` is descending.

## Worked example

> The 6 newest enterprise customers: company_name and signup_date, newest first. If two
> signed on the same day, sort by company_name A to Z.

Say the plan first: *keep enterprise customers, latest date on top, name as the tie-breaker,
then cut to 6.*

```sql
SELECT company_name, signup_date
FROM customers
WHERE plan_tier = 'enterprise'
ORDER BY signup_date DESC, company_name
LIMIT 6
```

The top row is Juniper Analytics, which signed on 2026-04-30.

## Traps

- **Forgetting `DESC`:** "largest first" without it gives you the smallest.
- **`LIMIT` without `ORDER BY`:** you get some 10 rows, not *the* 10.
- **No tie-breaker:** the answer can change from run to run.
- **Thinking one `DESC` covers every column.** Write it after each column that needs it.
- **Missing values (`NULL`):** this database sorts them last. Others, such as PostgreSQL, put
  them first with `DESC`. The next lessons cover `NULL`.

## Check yourself

1. Does `ORDER BY region, signup_date DESC` put the newest signup on the first row?
2. Why end an `ORDER BY` with an id?
3. Which happens first, `ORDER BY` or `LIMIT`?

## Answers

1. Not necessarily. It sorts by region A to Z first, then newest first inside each region.
2. Ids are unique, so no two rows can tie and the order never changes.
3. `ORDER BY`. The rows are sorted, then `LIMIT` cuts the list.
