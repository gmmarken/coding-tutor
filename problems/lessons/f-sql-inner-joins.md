# SQL: combining tables (JOIN)

**Why it matters:** the name is in one table and the numbers are in another. Joining on the
wrong column still runs, and gives you rows that look plausible and are wrong.

## The idea

Tables point at each other with ids. `tickets.customer_id` says which row of `customers` a
ticket belongs to.

- `JOIN other ON condition` pairs each row with the rows that satisfy the condition. Usually
  that's "this id equals that id".
- A plain `JOIN` is an **inner** join: rows with no partner, on either side, are left out.
- Give each table a short **alias** and put it before every column: `t.ticket_id`,
  `c.company_name`. When both tables have a column, SQL needs to know which one you mean.

**Find the key by asking what it identifies.** `deployments.deployment_id` is one deployment.
`deployments.customer_id` is shared by all of a customer's deployments. If you join a ticket to
deployments on `customer_id`, it pairs with *every* deployment that customer has, and the
ticket shows up several times.

After a join, ask: **one row is now one what?** And does the row count make sense?

## Worked example

> Open tickets from enterprise customers: ticket_id, company_name and opened_at.

Say the plan first: *start from tickets, join each one to its customer on customer_id, then
filter on both tables. One row is one ticket.*

```sql
SELECT t.ticket_id, c.company_name, t.opened_at
FROM tickets AS t
JOIN customers AS c ON c.customer_id = t.customer_id
WHERE t.status = 'open'
  AND c.plan_tier = 'enterprise'
```

Each ticket has one customer, so the join can't repeat a ticket.

## Traps

- **The wrong key:** joining on a shared id such as `customer_id` when the row names the exact
  `deployment_id`. The rows multiply.
- **Forgetting the `ON`,** or comparing two ids that identify different things.
- **Not noticing dropped rows:** an inner join leaves out a row whose partner is missing or
  whose id is NULL. Check that this is what the question wants.
- **Aliases:** once you write `tickets AS t`, use `t.`, not `tickets.`.

## Check yourself

1. 5 tickets belong to a customer with 3 deployments. How many rows do you get joining them on
   `customer_id`?
2. A ticket has no deployment_id. Is it in an inner join to deployments on `deployment_id`?
3. Why write `c.customer_id` and not just `customer_id` after joining?

## Answers

1. 15: each ticket pairs with all three deployments.
2. No. NULL matches nothing, so the inner join leaves it out.
3. Both tables have that column, so the bare name is ambiguous.
