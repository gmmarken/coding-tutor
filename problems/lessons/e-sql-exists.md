# SQL: EXISTS, NOT EXISTS and the NOT IN trap

**Why it matters:** "which ones have no match" has a version that silently returns nothing.
Knowing why is a favourite follow-up question.

## The idea

`EXISTS (subquery)` is true if the subquery finds **at least one row**. The subquery refers to
the outer row, so it's checked once for each:

`WHERE EXISTS (SELECT 1 FROM tickets AS t WHERE t.customer_id = c.customer_id)`

- The `SELECT 1` doesn't matter. Only whether a row is found does.
- It never repeats the outer row, however many matches there are. A join would.
- `NOT EXISTS` keeps the rows with no match, like a LEFT JOIN with `IS NULL`.

**The `NOT IN` trap.** `x NOT IN (1, 2, NULL)` means "x isn't 1, and isn't 2, and isn't unknown".
The last part is never true, so **one NULL in the list makes it return no rows at all**. No error.

So use `NOT EXISTS`, or filter the NULLs out inside the subquery.

## Worked example

> Live prod deployments with no login since June 1, 2026.

Say the plan first: *start from deployments. Keep the ones for which no login event exists on or
after that date. The date belongs inside the subquery, because it's about the event.*

```sql
SELECT d.deployment_id, d.product
FROM deployments AS d
WHERE d.status = 'live'
  AND d.environment = 'prod'
  AND NOT EXISTS (
      SELECT 1
      FROM usage_events AS e
      WHERE e.deployment_id = d.deployment_id
        AND e.event_type = 'login'
        AND e.event_ts >= TIMESTAMP '2026-06-01'
  )
```

## Traps

- **`NOT IN` over a column that can be NULL.** `tickets.deployment_id` can be.
- **Forgetting the link to the outer row:** the subquery is then the same for every row, so you
  get all the rows or none.
- **A condition on the wrong side:** inside the subquery it describes the match. Outside, it
  describes the row you keep.
- **Joining to test for a match:** rows repeat, and people patch that with `DISTINCT`.

## Check yourself

1. What does `5 NOT IN (1, NULL)` give?
2. A customer has 4 tickets. How many times does `WHERE EXISTS (...)` return them?
3. Where does "no *open* ticket" put the open condition?

## Answers

1. Unknown, so the row is dropped.
2. Once.
3. Inside the subquery: no ticket exists that is theirs and open.
