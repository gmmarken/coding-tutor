# SQL: a question you haven't seen

**Why it matters:** in the interview, the tables will be new and the question vaguer than any
practice problem. You won't recognise the exact problem, so what gets you through is a routine you
can run on anything, out loud. Interviewers grade that routine as much as the query.

## The idea

Six steps, in order. Say each one out loud.

1. **Clarify the ask.** Before any SQL, pin down the *measure* (a count, a share, an average?), the
   *period*, *who's in* (open ones? test data? staging?), the *edge cases* (ties, NULLs, zero), and
   the *output* (one row per what, which columns, what order). Say your assumptions and ask if
   they're right.
2. **Read the schema like a stranger.** For each table, finish the sentence *"one row is one
   ..."*: that's its **grain**. Then find the keys that join tables and the columns that look
   messy. Don't trust the column notes: check with a few quick queries.
3. **Sketch the answer's shape.** Write the output columns down, with what one row stands for.
4. **Name the pattern.** Most questions are a few known shapes in new clothes: a filtered count,
   a share of a group, the top one per group, compare with the row before, rows with no match, a
   running total. Say which one this is.
5. **Build it in steps.** One CTE per idea, and check each step's row count against what you
   expect, especially after a join.
6. **Sanity-check the result.** Do the parts add up to the total? Work one entity out by hand. Try
   the edge cases you named in step 1.

When you're stuck, go back a step. Most dead ends are a grain you didn't check or a question you
didn't pin down.

## Worked example

> "How much is the agent using the refund tool these days?"

**1 · Clarify.** *"Uses" meaning calls made, or conversations it was used in? Since when? Do failed
calls count?* Say you agree on: calls to `issue_refund` per month in 2026, each call once, failed
calls included, retries not.

**2 · Grain.** `agent_actions` should be one row per tool call. Check that rather than trusting it:

```sql
SELECT COUNT(*) AS row_count, COUNT(DISTINCT action_id) AS calls
FROM agent_actions
```

The two numbers differ, so some calls are logged twice. Next, what's in `status`?

```sql
SELECT status, COUNT(*) AS row_count
FROM agent_actions
GROUP BY status
```

The column notes say a `retried` row is a failed first try that was made again, so it isn't a
separate call.

**3 · Shape.** One row per month: `month, refund_calls`.

**4 · Pattern.** A filtered count per period: nothing exotic once the grain is settled.

**5 · Build.**

```sql
WITH calls AS (
    SELECT DISTINCT action_id, called_at
    FROM agent_actions
    WHERE tool = 'issue_refund' AND status <> 'retried'
)
SELECT CAST(date_trunc('month', called_at) AS DATE) AS month, COUNT(*) AS refund_calls
FROM calls
GROUP BY 1
ORDER BY 1
```

**6 · Check.** The months should sum to a count of distinct `issue_refund` calls without the
month split. If they don't, a row is being counted twice.

## Traps

- **Writing SQL before you know the question.** A perfect query for the wrong measure scores
  nothing.
- **Trusting a table's name for its grain.** A "labels" table can hold several labels per
  conversation. Count before you join.
- **Silent assumptions.** If you decide open conversations don't count, say so. Interviewers
  can't give credit for reasoning they can't hear.
- **Skipping the check.** A plausible number isn't a right one. Add it up another way.

## Check yourself

1. Name three things to clarify before writing SQL for "how is the agent doing?".
2. How do you find a table's grain without trusting its name?
3. You filtered to one quarter, but your query returns almost as many conversations as the
   whole table holds. What do you suspect?

## Answers

1. Any three of: the measure (resolution, escalation, CSAT, labels), the period, which
   conversations count (open ones?), the split (channel, customer), and the output shape.
2. Compare `COUNT(*)` with `COUNT(DISTINCT key)` for the candidate key, and look at a few rows
   for one entity.
3. The filter isn't working, or a join is multiplying rows. Check the row count after each step.
