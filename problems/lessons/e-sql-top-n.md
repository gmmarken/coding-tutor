# SQL: top N in each group, and ties

**Why it matters:** "top 3 per region" adds one twist to the latest-per-group pattern: what
happens when two are equal? Asking that out loud is worth points.

## The idea

Three functions number rows. They differ **only on ties**. For 90, 90, 80:

| Function | Gives | Use when |
|---|---|---|
| `ROW_NUMBER()` | 1, 2, 3 | you want exactly N rows, with a tie-breaker |
| `RANK()` | 1, 1, 3 | ties share a place and the next place is skipped |
| `DENSE_RANK()` | 1, 1, 2 | ties share a place and nothing is skipped |

"The highest and second-highest *values*, ties included" is `DENSE_RANK`. "Exactly three" is
`ROW_NUMBER`.

You usually rank something you calculated, so there are three steps: **aggregate, rank, filter**.
One CTE for each of the first two.

## Worked example

> In each plan tier, the regions with the largest and second-largest number of customers, ties
> included. Clean the region.

Say the plan first: *count per tier and region, rank the counts inside each tier with
DENSE_RANK, keep 1 and 2.*

```sql
WITH counts AS (
    SELECT plan_tier, UPPER(TRIM(region)) AS region, COUNT(*) AS customer_count
    FROM customers
    GROUP BY plan_tier, UPPER(TRIM(region))
),
ranked AS (
    SELECT *, DENSE_RANK() OVER (PARTITION BY plan_tier ORDER BY customer_count DESC) AS place
    FROM counts
)
SELECT plan_tier, region, customer_count, place
FROM ranked
WHERE place <= 2
```

## Traps

- **`ROW_NUMBER` with "ties included":** it drops one of the tied rows at random.
- **`RANK` with "second-highest":** after a tie for first there's no number 2.
- **A tie-breaker inside `DENSE_RANK`'s `ORDER BY`:** it breaks the ties you wanted to keep.
- **`LIMIT 3`:** that's three rows in total, not three per group.

## Check yourself

1. Scores 10, 10, 10, 7. What are `RANK` and `DENSE_RANK` for the 7?
2. Can "place <= 2" return more than two rows per group?
3. Which function suits "exactly two per product, lower id wins"?

## Answers

1. 4 and 2.
2. Yes, with `RANK` or `DENSE_RANK` and ties.
3. `ROW_NUMBER`, with the id as the tie-breaker.
