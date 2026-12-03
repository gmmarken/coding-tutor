# SQL: checking a query someone else wrote

**Why it matters:** more and more SQL starts as an AI draft. It runs, it looks plausible and
it's often wrong in the same few ways. Some interviews ask exactly this: how do you check
AI-written code before you trust it?

## The idea

Don't read the query top to bottom hoping to spot a bug. Check it against the request:

1. **Restate the request as checks.** Who's in, which period, what's counted, one row per
   what, what happens to zero.
2. **Check the grain after every join.** One row per what, now? A join to a "many" table
   multiplies rows, and every `COUNT(*)`, `SUM` and `AVG` after it.
3. **Check where each filter sits.** After a `LEFT JOIN`, a condition on the right-hand table
   in `WHERE` drops the rows with no match. It belongs in the `ON`.
4. **Check the counting.** `COUNT(*)` counts rows, including a NULL row from a LEFT JOIN.
   `COUNT(col)` skips NULLs. Is anything logged twice?
5. **Check the dates.** `BETWEEN '…' AND '2026-06-30'` on a timestamp stops at midnight at the
   *start* of June 30. Use a half-open range.
6. **Check the values.** Look at the distinct values of every column the query filters on:
   case, spaces, status codes it didn't know about.
7. **Spot-check one entity by hand.** Pick one row of the output and work it out yourself.

Then fix the smallest thing that's wrong, and run the checks again. There may be more than one bug.

## Worked example

> The request: "P1 tickets opened in Q2 2026, by customer region."
> The AI wrote:

```sql
SELECT c.region, COUNT(*) AS p1_tickets
FROM tickets AS t
JOIN customers AS c ON c.customer_id = t.customer_id
WHERE t.priority = 'P1'
  AND t.opened_at BETWEEN '2026-04-01' AND '2026-06-30'
GROUP BY c.region
```

**Check the values** of the two columns it filters and groups on:

```sql
SELECT DISTINCT priority FROM tickets ORDER BY priority
```

```sql
SELECT DISTINCT region FROM customers ORDER BY region
```

`'p1'` and `'P1 '` exist, so `= 'P1'` misses tickets; regions have stray case and spaces too,
so one region splits into several rows. **Check the dates:** `BETWEEN` with a date drops
anything on June 30 after midnight. The join is fine: each ticket has one customer.

The fixed query:

```sql
SELECT UPPER(TRIM(c.region)) AS region, COUNT(*) AS p1_tickets
FROM tickets AS t
JOIN customers AS c ON c.customer_id = t.customer_id
WHERE UPPER(TRIM(t.priority)) = 'P1'
  AND t.opened_at >= TIMESTAMP '2026-04-01' AND t.opened_at < TIMESTAMP '2026-07-01'
GROUP BY 1
```

Three bugs, and none of them made the query fail.

## Traps

- **"It runs, so it's right."** Every bug above runs.
- **Fixing the first bug and stopping.** Run every check; AI drafts often have two or three.
- **Rewriting from scratch.** In an interview, say what's wrong and fix it in place. It shows
  you can review, which is the point.
- **Trusting the column names.** `status = 'error'` may not be the only failure status. Look.

## Check yourself

1. A LEFT JOIN query "including the ones with none" returns fewer rows than the left table.
   What do you look for first?
2. Why is `COUNT(*)` after a LEFT JOIN wrong for "how many, including zero"?
3. Name two checks that catch a fan-out.

## Answers

1. A condition on the right-hand table in `WHERE`, which drops the unmatched rows. Move it to
   the `ON`.
2. A left row with no match still produces one row (with NULLs), so it counts as 1. Count a
   column from the right-hand table instead.
3. Compare the row count before and after the join, and count one entity by hand. A total that
   is suspiciously large is another clue.
