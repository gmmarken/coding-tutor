# SQL: labels with CASE

**Why it matters:** people ask for "small, medium and large", but tables hold numbers. `CASE`
turns values into labels, and it's easy to put the edge values in the wrong group.

## The idea

`CASE` is SQL's if / else. It makes a new column:

`CASE WHEN condition THEN value WHEN condition THEN value ELSE value END AS name`

- Each row is tested against the `WHEN` lines **from top to bottom. The first true one wins**,
  and the rest are ignored.
- `ELSE` catches every row that matched nothing. Leave it out and those rows get `NULL`.
- It ends with `END`, and you usually name the column with `AS`.

Because the first match wins, you don't need to repeat the lower edge. After
`WHEN amount_usd < 1000`, the next line only sees amounts of 1,000 or more.

**`NULL` matches no comparison**, so a missing value falls through to `ELSE`. If it should have
its own label, test `IS NULL` as the first `WHEN`.

## Worked example

> Label each void invoice: under $1,000 is 'small', from $1,000 up to but not including $5,000
> is 'medium', and $5,000 or more is 'large'.

Say the plan first: *keep void invoices, then test the amount from smallest to largest. Each
line says only its upper edge.*

```sql
SELECT invoice_id, amount_usd,
       CASE WHEN amount_usd < 1000 THEN 'small'
            WHEN amount_usd < 5000 THEN 'medium'
            ELSE 'large'
       END AS size_label
FROM invoices
WHERE status = 'void'
```

Check the edges by hand: 999.99 is small, 1000 isn't below 1000 so it's medium, and 5000 is large.

## Traps

- **Tests in the wrong order:** with `WHEN amount_usd < 5000` first, the small line never runs.
- **`ELSE` swallowing missing values:** unknown amounts would be labelled 'large' here.
- **The edge value:** "100 or more" is `>= 100`, so everything below it is `< 100`.
- **Forgetting `END`:** it's a syntax error, often reported on the line after.

## Check yourself

1. `CASE WHEN x > 0 THEN 'a' WHEN x > 10 THEN 'b' END`: what label does 50 get?
2. What does that expression give when x is -3?
3. x is NULL and the expression ends with `ELSE 'other'`. Which label does it get?

## Answers

1. `'a'`. The first true line wins, so the second one can never run.
2. `NULL`: nothing matched and there's no `ELSE`.
3. `'other'`. No comparison with NULL is true, so it falls through to `ELSE`.
