# SQL dates

**Why it matters:** "per month", "in Q2", "how long until" are in most business questions,
and date mistakes are silent: off by a day, a month or a time zone.

## The idea

- **Half-open ranges:** `ts >= '2026-06-01' AND ts < '2026-07-01'` covers all of June,
  including June 30 at 23:59. `BETWEEN '2026-06-01' AND '2026-06-30'` stops at midnight on
  June 30 when `ts` is a timestamp.
- **Truncate to group by period:** `date_trunc('month', ts)` turns every timestamp into the
  first moment of its month. Cast to `DATE` if you want a clean date.
- **Differences:** in DuckDB, `date_b - date_a` gives whole days; `date_diff('day', a, b)`
  says it explicitly. Cast timestamps to `DATE` first if you mean calendar days.
- **Which date?** An invoice has an invoice date and a paid date. "Cash collected" groups by
  `paid_date`, "billed" by `invoice_date`. Say which one you're using.
- **Fixed dates in practice problems:** the dataset's "today" is 2026-06-30, so problems
  use fixed dates, never `CURRENT_DATE`.

## Worked example

> Tickets opened per month in 2025.

Plan: *filter to 2025 with a half-open range, truncate each opened_at to its month, count.*

```sql
SELECT CAST(date_trunc('month', opened_at) AS DATE) AS month, COUNT(*) AS tickets
FROM tickets
WHERE opened_at >= TIMESTAMP '2025-01-01' AND opened_at < TIMESTAMP '2026-01-01'
GROUP BY 1
ORDER BY 1
```

And average days from kickoff to go-live, only for deployments that went live:

```sql
SELECT product, ROUND(AVG(went_live_at - started_at), 1) AS avg_days_to_live
FROM deployments
WHERE went_live_at IS NOT NULL
GROUP BY product
```

## Traps

- **BETWEEN on timestamps** drops the last day.
- **Grouping by the raw timestamp** gives one group per second, not per month.
- **NULL end dates** (still open, never went live) need a decision: exclude them, or
  measure up to a cutoff. Don't let them vanish without saying so.
- **Data-quality dates:** check for "closed before opened" before you average durations.

## Check yourself

1. Write the filter for "all of Q2 2026" on a timestamp column.
2. Why might `AVG(closed_at - opened_at)` mislead without a check first?

## Answers

1. `ts >= TIMESTAMP '2026-04-01' AND ts < TIMESTAMP '2026-07-01'`.
2. Open tickets have a NULL `closed_at` and drop out silently, and a few bad rows with `closed_at` before `opened_at` give negative durations. Filter or flag both first.
