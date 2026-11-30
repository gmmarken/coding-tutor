# SQL: one row per group (GROUP BY)

**Why it matters:** "per customer", "by region", "for each product" all mean `GROUP BY`. If the
groups are wrong, every number in the report is wrong.

## The idea

`GROUP BY` puts rows with the same value into one pile, and the aggregates then work on each
pile. You get **one row per group** instead of one row in total.

- Every column in the `SELECT` is either **in the `GROUP BY`** or **inside an aggregate**.
- `GROUP BY a, b` makes one group for each different *pair*.
- It comes after `WHERE` and before `ORDER BY`. The filter runs first, then the grouping.

**Clean the key first.** To SQL, `'NA'`, `'na'` and `'NA '` are three different values, so
hand-typed text splits into extra groups. `TRIM(x)` removes spaces from both ends and
`UPPER(x)` makes it upper case. Group by the cleaned value: `GROUP BY UPPER(TRIM(region))`.

## Worked example

> Live deployments for each product: how many, how many customers, and total seats.

Say the plan first: *keep live rows, one pile per product, then count and add inside each pile.*

```sql
SELECT product,
       COUNT(*) AS deployments,
       COUNT(DISTINCT customer_id) AS customers,
       SUM(seats) AS total_seats
FROM deployments
WHERE status = 'live'
GROUP BY product
ORDER BY product
```

Three products, so 3 rows. Now look at what happens with a hand-typed key:

```sql
SELECT region, COUNT(*) AS customers
FROM customers
GROUP BY region
```

There are 4 real regions, but this returns 9 rows.

## Traps

- **Grouping on a messy key.** Look at the different values before you group on them.
- **Cleaning in the `SELECT` but not in the `GROUP BY`:** you still get one row per messy
  value, and some labels appear twice.
- **An extra column in the `GROUP BY`** splits each group into smaller ones.
- **A selected column that isn't grouped or aggregated** is an error.

## Check yourself

1. 3 products and 2 environments, all combinations present. How many rows does
   `GROUP BY product, environment` give?
2. A column holds `'a'`, `'A'` and `'a '`. How many groups before and after cleaning?
3. In `SELECT region, company_name, COUNT(*) ... GROUP BY region`, what's wrong?

## Answers

1. 6, one for each pair.
2. Three before. One after `UPPER(TRIM(x))`.
3. `company_name` is neither in the `GROUP BY` nor inside an aggregate.
