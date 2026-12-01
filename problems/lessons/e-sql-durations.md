# SQL: durations and moving cutoffs

**Why it matters:** "how long does it take" and "within 30 days of signing" are core
implementation metrics. The date that matters is different on every row.

## The idea

**Durations.** `later_date - earlier_date` gives whole days for two `DATE` columns.
`date_diff('day', a, b)` says it explicitly, and `'hour'` works on timestamps.

- For calendar days from timestamps, cast first: `CAST(opened_at AS DATE)`.
- If either end is NULL, the result is NULL, and `AVG` skips it. That may be right ("only those
  that finished"), but say so.
- Look for impossible values first. A negative duration is a data problem.

**Cutoffs that depend on the row.** "Before *its own* go-live" means comparing two columns. Join
to bring the second date onto the row, then compare: `e.event_ts < d.went_live_at`. For "within
30 days", add an interval: `c.signup_date + INTERVAL 30 DAY`.

**Pick the right date.** An invoice has the date it was sent and the date it was paid. Say which
one the question means.

## Worked example

> Customers who opened a ticket within 30 days of signing, with how many.

Say the plan first: *the cutoff is each customer's own signup date, so join tickets to customers
and compare the two columns. Half-open range.*

```sql
SELECT c.customer_id, COUNT(*) AS early_tickets
FROM customers AS c
JOIN tickets AS t ON t.customer_id = c.customer_id
WHERE t.opened_at >= c.signup_date
  AND t.opened_at < c.signup_date + INTERVAL 30 DAY
GROUP BY c.customer_id
```

## Traps

- **Subtracting the wrong way round:** negative days. Later minus earlier.
- **Treating NULL as today or as zero** without saying so.
- **One fixed date for everyone** when each row has its own.
- **Comparing against the wrong row's date:** check that the join key is the exact deployment,
  not just the customer.

## Check yourself

1. Starts are known for 10 deployments and 7 went live. What does the average cover?
2. Why cast to `DATE` before subtracting timestamps?
3. Write "opened before the customer signed".

## Answers

1. Only the 7. The others give NULL, which `AVG` skips.
2. Otherwise you measure elapsed time, not calendar days. 23:00 to 01:00 is 2 hours but 1 day.
3. `t.opened_at < c.signup_date`
