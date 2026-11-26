# Explaining SQL to a client

**Why it matters:** the data case is graded half on the answer and half on the explanation
"like you would to a client". Technical skill that the client can't follow doesn't land.

## The idea

A reliable pattern for explaining any technical idea to a non-technical person:

1. **Start from their problem**, in their words ("your dashboard is missing customers").
2. **One concrete picture:** two lists, a spreadsheet, a filter. No jargon until the idea lands.
3. **The mechanism, in one or two sentences:** what the system actually does.
4. **Tie it back** to their problem and say what changes.
5. **Check understanding:** ask, don't assume. "Does that match the customers you've noticed missing?"

## Worked example

> "Explain inner vs left joins to a client whose dashboard is missing customers."

*Picture two lists: all your customers, and all the support tickets, each tagged with a
customer number. A join lines the lists up on that number. An inner join keeps only
customers who appear on both lists, so anyone who's never opened a ticket drops out. A left
join keeps your whole customer list and leaves the ticket details blank where there aren't
any. Your dashboard is almost certainly using the first kind, so quiet customers, often the
ones you most need to see, disappear. Switching to the second brings them back, showing
zero activity. Does that match the customers you've noticed are missing?*

Notice: no SQL keywords until the idea has landed, one picture, and a question at the end.

## Traps

- **Leading with definitions** ("an inner join returns the intersection...").
- **Several analogies at once.** Pick one and stay with it.
- **Not connecting to their problem.** The explanation exists to fix it.
- **Talking for three minutes without checking in.**

## Check yourself

1. What's the very first sentence of a good client explanation about?
2. How do you end it?

## Answers

1. Their problem, in their words, not the technical concept.
2. With a question that checks understanding and connects to what they've seen, such as "does that match...?"
