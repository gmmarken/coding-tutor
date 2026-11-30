# SQL dedup, CTEs and client questions

**Why it matters:** real data has duplicates, and real questions are fuzzy ("which accounts
are at risk?"). Interviewers watch whether you define the question before writing SQL.

## The idea

- **CTEs (`WITH name AS (...)`)** are named steps. Build the answer in readable stages, one
  idea per CTE, and check each one's row count as you go.
- **Duplicates are defined by a business key, not an id.** A re-loaded event gets a new
  `event_id`, so "same deployment, user, type and timestamp" is the key. Then either
  `SELECT DISTINCT key_columns ...` or keep `ROW_NUMBER() OVER (PARTITION BY key ...) = 1`.
- **Entity duplicates** ("Acme Co" vs " ACME CO") need a normalized key,
  `LOWER(TRIM(name))`, before grouping.
- **Compare to a group:** put each row next to its group's number with
  `AVG(x) OVER (PARTITION BY group)` (or join to a CTE of group averages), then filter.
- **Turn a fuzzy question into a rule:** agree the definition, then build one CTE per
  condition and combine them (a FULL OUTER JOIN plus CASE to label which rule fired).

## Worked example

> Customers who have paid more than the average for their plan tier.

Plan: *total paid per customer first, then the tier average next to each, then filter.*

```sql
WITH paid AS (
    SELECT c.customer_id, c.plan_tier, SUM(i.amount_usd) AS paid_usd
    FROM customers AS c
    JOIN invoices AS i ON i.customer_id = c.customer_id
    WHERE i.status = 'paid'
    GROUP BY c.customer_id, c.plan_tier
)
SELECT customer_id, plan_tier, paid_usd
FROM (SELECT *, AVG(paid_usd) OVER (PARTITION BY plan_tier) AS tier_avg FROM paid)
WHERE paid_usd > tier_avg
```

And dedup on the business key:

```sql
SELECT event_type, COUNT(*) AS events
FROM (SELECT DISTINCT deployment_id, user_id, event_type, event_ts FROM usage_events) AS deduped
GROUP BY event_type
```

## Traps

- **Deduplicating on the id column**, which is already unique, so nothing changes.
- **One giant query** you can't check. Stage it in CTEs and look at each step.
- **Answering a fuzzy question with your own silent definition.** Say the rule out loud
  and confirm it before writing the SQL.

## Check yourself

1. An event was loaded twice with different `event_id`s. Does `SELECT DISTINCT *` remove it?
2. "Which accounts are at risk?" What do you do before writing SQL?

## Answers

1. No: the rows differ in `event_id`, so they aren't identical. Deduplicate on the business key (deployment, user, type, timestamp) instead.
2. Agree a definition with the asker, for example "usage dropped more than 30%, or 2+ P1 tickets this quarter". Then build one CTE per condition and combine them.
