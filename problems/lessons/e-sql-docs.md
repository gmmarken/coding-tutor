# SQL: learning syntax from the docs

**Why it matters:** some loops hand you a query language you've never seen, with its docs,
and grade the logic more than the syntax. Every tool you'll deploy has its own dialect too.
Learning from a doc card in a few minutes, while talking, is a skill you can practise.

## The idea

Read a doc card in four passes:

1. **What problem does it solve?** Find the one sentence that says what it's *for*. Usually it
   names something you already do the long way: "filters on a window function", "turns values
   into columns", "the closest earlier match".
2. **The shape.** Copy the syntax skeleton and label each slot in your own words: *"this is
   the column whose values become columns"*.
3. **The example.** Map the made-up example onto your tables, slot by slot.
4. **The fine print.** Rules about order, NULLs, what's dropped and what's required. They're
   in the last lines, and they're where the bugs hide.

Then **try it on something tiny** (a few rows, a LIMIT) and check it against the long way you
already know. If both agree, scale up.

Say all of this out loud. "This is a top-one-per-group, and QUALIFY replaces my subquery" is
exactly what the interviewer wants to hear.

## Worked example

> Docs card: **`arg_max(arg, val)`** returns `arg` from the row with the largest `val` in each
> group. It's an aggregate, so it goes with `GROUP BY`.

**1 · What for?** "The value from the row where something is biggest": the latest thing, the
top thing. I'd normally use `ROW_NUMBER()` and keep row 1.

**2 · Shape.** `arg_max(what I want back, what decides the winner)`.

**3 · The example on our tables:** the type of each user's most recent event, for one deployment.

```sql
SELECT user_id, arg_max(event_type, event_ts) AS last_event_type
FROM usage_events
WHERE deployment_id = 18
GROUP BY user_id
ORDER BY user_id
LIMIT 5
```

**4 · Fine print.** What if two rows tie on `val`? The card doesn't say, so assume either
could win. Where ties matter, add a tie-breaker the long way.

**Check it the long way** on the same rows:

```sql
WITH ranked AS (
    SELECT user_id, event_type,
           ROW_NUMBER() OVER (PARTITION BY user_id ORDER BY event_ts DESC) AS rn
    FROM usage_events
    WHERE deployment_id = 18
)
SELECT user_id, event_type AS last_event_type
FROM ranked
WHERE rn = 1
ORDER BY user_id
LIMIT 5
```

Same rows, so the new syntax does what you think.

## Traps

- **Skimming past the fine print.** "Left rows with no match are dropped" or "columns come
  out in this order" changes your answer.
- **Using it on everything at once.** Try it on a few rows first, where you can see what
  happened.
- **Translating word for word.** New syntax often replaces a whole step (a subquery, a set of
  CASEs). Map the idea, not the keywords.
- **Going quiet while you read.** Read out loud: "OK, so this slot is ...".

## Check yourself

1. What are the four passes over a doc card?
2. How do you know a new construct does what you think before you rely on it?
3. A card says "exactly one inequality condition is allowed". Why read that before you write
   the query?

## Answers

1. What it's for, the shape (label each slot), the example mapped to your tables, and the
   fine print.
2. Run it on a few rows and compare with the long way you already know.
3. Because it decides how you write the join: the other conditions have to be equalities, or
   go in a subquery.
