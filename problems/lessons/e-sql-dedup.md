# SQL: finding and removing duplicates

**Why it matters:** pipelines load things twice. If you don't check, every count is a bit too
high, and nobody can say why.

## The idea

First decide what makes two rows **the same thing**. That's the **business key**, and it's rarely
the id: a re-loaded event often gets a *new* id. For events it might be the deployment, the user,
the type and the time.

- **Find them:** `GROUP BY key HAVING COUNT(*) > 1`. Always look before you remove.
- **Remove them, keeping only the key:** `SELECT DISTINCT key columns`.
- **Remove them, keeping the whole row:** `ROW_NUMBER() OVER (PARTITION BY key ORDER BY id)` and
  keep number 1.

For names typed by hand, clean the key first: `LOWER(TRIM(company_name))`.

Then report both numbers, before and after. It shows you checked.

## Worked example

> For export events: how many rows are there, and how many real exports?

Say the plan first: *the key is deployment, user and time, since the type is fixed. Distinct keys
in a step, then count both.*

```sql
WITH exports AS (
    SELECT deployment_id, user_id, event_ts
    FROM usage_events
    WHERE event_type = 'export'
),
real_exports AS (
    SELECT DISTINCT deployment_id, user_id, event_ts FROM exports
)
SELECT (SELECT COUNT(*) FROM exports) AS raw_rows,
       (SELECT COUNT(*) FROM real_exports) AS real_exports
```

## Traps

- **`SELECT DISTINCT *`:** it only removes rows that are identical in *every* column, ids included.
- **`COUNT(DISTINCT event_id)`:** re-loaded events have new ids, so they survive.
- **A key that's too small:** two real events in different deployments look like one.
- **Not cleaning a typed key:** `' Acme'` and `'ACME'` stay apart.

## Check yourself

1. The same event is loaded twice with different ids. Does `SELECT DISTINCT *` remove it?
2. How do you keep the lowest id of each duplicate set, with every column?
3. What do you check before deleting anything?

## Answers

1. No. The ids differ, so the rows differ.
2. `ROW_NUMBER()` partitioned by the key and ordered by id, then keep 1.
3. How many there are, and a few of them by eye.
