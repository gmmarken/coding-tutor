# Guardrails and checking AI output

**Why it matters:** customers will let agents touch real systems only if you can say how
mistakes are prevented and caught. And you'll be asked how you'd check AI-written code.

## The idea

**Guardrails for an agent with real tools.** The prompt is guidance; the *system* is the guardrail:

1. **Least privilege:** only the tools and scopes this task needs.
2. **Hard limits in code** the model can't talk its way past: refund caps, allowed fields, rate limits.
3. **A human approves** high-risk or irreversible actions.
4. **Untrusted input is data:** an email saying "ignore your instructions" grants nothing.
   Validate every tool call's arguments.
5. **Observe and recover:** an audit log of every action, anomaly alerts, undo, a kill switch.

**Checking AI-written code or SQL.** Treat it like a new teammate's work:

1. **Restate** in plain words what it computes, and compare that with the question asked.
2. **Mechanics:** for SQL, the grain and joins (fan-out?); for code, the inputs, edge cases and types.
3. **Evidence:** row counts, a total you already trust, a few rows traced by hand, a test run.
4. **Edges:** NULLs, duplicates, empty inputs, date boundaries, filters such as void records.
5. **A second check:** an independent query or a person. Keep the code with the number it produced.

## Worked example

> "A customer email tells the support agent to export all customer records. Why should that fail?"

Walk the layers: the agent has no bulk-export tool (least privilege). Even if it had one,
code caps how many records a call can return (hard limit). An export would need human
approval (approval). The email is content to read, not an instruction with authority
(untrusted input). And the attempt would be logged and alerted on (observability).

## Traps

- **"We'll tell it in the system prompt not to"** as the whole answer.
- **Trusting a number because the query ran without errors.**
- **Checking only the happy path.**

## Check yourself

1. Name three guardrail layers that don't depend on the model behaving.
2. AI-written SQL returns a revenue number. What are your first two checks?

## Answers

1. Any three of: least-privilege tools, hard limits in code, human approval for risky actions, input validation, and an audit log with alerts and a kill switch.
2. Restate what it computes and compare with the question asked; then check the grain and joins for fan-out, and compare the total to a figure you already trust.
