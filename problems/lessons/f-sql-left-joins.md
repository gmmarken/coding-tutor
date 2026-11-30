# SQL: keeping rows with no match (LEFT JOIN)

**Why it matters:** "including customers with none" and "customers who have never" are asked
constantly. An inner join drops exactly the rows those questions are about.

## The idea

`LEFT JOIN` keeps **every row of the first table**. When there's no match, the second table's
columns are all NULL. That gives you two moves:

- **Count, including zero.** Group by the first table and use `COUNT(second.id)`. It skips the
  NULL, so "no match" counts as 0. `COUNT(*)` would count that row as 1.
- **Find the ones with no match** (an *anti-join*). Keep the rows where the second table's id
  `IS NULL`.

**Where the condition goes matters.** A condition on the *second* table belongs in the `ON`:
"match only open tickets". In the `WHERE` it runs after the join, and the rows with no match
have NULL there, so they're dropped again.

A condition on the *first* table belongs in the `WHERE`, as usual.

## Worked example

> Each Compass deployment in staging, with its number of closed tickets, including those with none.

Say the plan first: *every staging Compass deployment stays, so LEFT JOIN. "Closed" is about
the ticket, so it goes in the ON. Count ticket ids.*

```sql
SELECT d.deployment_id, COUNT(t.ticket_id) AS closed_tickets
FROM deployments AS d
LEFT JOIN tickets AS t
  ON t.deployment_id = d.deployment_id AND t.status = 'closed'
WHERE d.product = 'Compass' AND d.environment = 'staging'
GROUP BY d.deployment_id
```

And the ones that have **no** closed ticket at all:

```sql
SELECT d.deployment_id
FROM deployments AS d
LEFT JOIN tickets AS t
  ON t.deployment_id = d.deployment_id AND t.status = 'closed'
WHERE d.product = 'Compass' AND d.environment = 'staging'
  AND t.ticket_id IS NULL
```

The first returns 19 rows. The second returns the 7 whose count is 0.

## Traps

- **`COUNT(*)` after a LEFT JOIN** turns 0 into 1.
- **`WHERE t.status = 'closed'`** after a LEFT JOIN makes it an inner join again.
- **"Has no open ticket" isn't "has a ticket that isn't open".** `WHERE t.status <> 'open'`
  finds the second one.
- **The table order:** the one you want to keep whole comes first, after `FROM`.

## Check yourself

1. A customer has no tickets. What do `COUNT(*)` and `COUNT(t.ticket_id)` give after a LEFT JOIN?
2. Where does "only live deployments" go when you count deployments per customer, zeros included?
3. After the anti-join, which column do you test for NULL?

## Answers

1. 1 and 0.
2. In the `ON`: `AND d.status = 'live'`.
3. The second table's id, which is never NULL when there's a real match.
