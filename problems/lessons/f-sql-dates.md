# SQL: dates and months

**Why it matters:** "per month" and "in the second quarter" are in most business questions.
Losing the last day is easy, and the result looks fine.

## The idea

A `DATE` is a day. A `TIMESTAMP` is a day **and a time**. Check which one your column is.

**Use a half-open range:** from the first day, up to *but not including* the day after the last.

`opened_at >= TIMESTAMP '2026-06-01' AND opened_at < TIMESTAMP '2026-07-01'`

It covers all of June, to the last second, and it works for both types. You never need to know
how many days the month has.

`BETWEEN '2026-06-01' AND '2026-06-30'` is risky: for a timestamp the end means *midnight at the
start* of June 30, so nearly all of that day is lost.

**To group by month,** round each date down to the first of its month:
`date_trunc('month', opened_at)`. Every June value becomes June 1. `CAST(... AS DATE)` removes
the time from the result.

## Worked example

> Deployments that went live in the first quarter of 2026, counted per month.

Say the plan first: *half-open range for January to March, round each date to its month, one
group per month, count.*

```sql
SELECT CAST(date_trunc('month', went_live_at) AS DATE) AS month,
       COUNT(*) AS went_live
FROM deployments
WHERE went_live_at >= DATE '2026-01-01' AND went_live_at < DATE '2026-04-01'
GROUP BY CAST(date_trunc('month', went_live_at) AS DATE)
ORDER BY month
```

Three months, so 3 rows, with 2026-01-01 first.

## Traps

- **`BETWEEN` on a timestamp** loses the last day.
- **`<=` the first day of the next month** lets in a row from exactly midnight.
- **Grouping by the raw timestamp** gives nearly one group per row.
- **The wrong date column:** tickets have `opened_at` and `closed_at`. Read which one is asked for.

## Check yourself

1. Write a filter for all of February 2026 on the timestamp `event_ts`.
2. What does `date_trunc('month', TIMESTAMP '2026-05-17 09:30:00')` give?
3. A row is stamped 2026-06-30 14:00. Does `BETWEEN '2026-06-01' AND '2026-06-30'` keep it?

## Answers

1. `event_ts >= TIMESTAMP '2026-02-01' AND event_ts < TIMESTAMP '2026-03-01'`
2. 2026-05-01 at midnight.
3. No. The end of that range is 2026-06-30 at 00:00.
