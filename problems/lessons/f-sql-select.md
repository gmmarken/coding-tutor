# SQL: choosing rows and columns

**Why it matters:** every query starts here. If the filter is wrong, everything you build on
top of it is wrong too, and it usually still runs without an error.

## The idea

A table is a grid. A query picks some **columns** and some **rows** from it.

- `SELECT` lists the columns you want, separated by commas. `SELECT *` means all of them.
- `FROM` names the table.
- `WHERE` keeps only the rows where a condition is true.

Conditions compare a column with a value:

- `=` equal, `<>` not equal, `<`, `>`, and `<=`, `>=` ("or equal").
- Text goes in **single quotes** and must match exactly: `'prod'` isn't `'Prod'`. Numbers
  have no quotes: `seats > 5`.
- `AND` needs both sides to be true. `OR` needs at least one.
- `IN` is a short way to write several ORs on one column: `region IN ('NA', 'EMEA')`.

When you mix `AND` with `OR`, **`AND` goes first**, the way multiplication goes before
addition. Use parentheses, or `IN`, to say what you mean.

## Worked example

> Enterprise customers in healthcare or energy. Return company_name and industry.

Say the plan first: *one table, two columns. The plan must be enterprise, and the industry is
one of two values.*

```sql
SELECT company_name, industry
FROM customers
WHERE plan_tier = 'enterprise'
  AND industry IN ('healthcare', 'energy')
```

That returns 11 rows. Here is the same idea with the parentheses forgotten:

```sql
SELECT company_name, industry
FROM customers
WHERE industry = 'healthcare' OR industry = 'energy' AND plan_tier = 'enterprise'
```

This one returns 31 rows. It reads as "healthcare on *any* plan, or energy on enterprise".

## Traps

- **`AND` and `OR` without parentheses:** it runs, and quietly returns too many rows.
- **"At least 10" is `>= 10`, "more than 10" is `> 10`.** "At most" is `<=`.
- **Double quotes around text:** `"prod"` means a *column* called prod. Use `'prod'`.
- **`industry = 'healthcare' OR 'energy'`:** each side of `OR` needs a full condition.

## Check yourself

1. How would you write "region is NA or APAC" with `IN`?
2. Which rows does `a = 1 OR b = 2 AND c = 3` keep?
3. A deployment has exactly 50 seats. Does `seats > 50` keep it?

## Answers

1. `region IN ('NA', 'APAC')`
2. Rows where `a = 1`, whatever b and c are, plus rows where `b = 2` and `c = 3` are both true. `AND` goes first.
3. No. "50 or more" is `seats >= 50`.
