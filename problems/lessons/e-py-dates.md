# Python: dates

**Why it matters:** dates arrive as text. Subtracting them, or asking "within 30 days?", needs
real date objects.

## The idea

`from datetime import date, timedelta` gives you the two tools.

- `date.fromisoformat("2026-06-30")` turns text into a date.
- `later - earlier` gives a `timedelta`. Its `.days` is the whole number of days.
- `d + timedelta(days=30)` moves a date forward.
- Dates compare with `<` and `<=`. `d.isoformat()` turns one back into text.

ISO text (`YYYY-MM-DD`) happens to *sort* correctly as text. But you can't subtract it.

**Edges.** "Within 30 days, including the last day" is `today <= d <= today + timedelta(days=30)`.
Say which ends count.

**Missing dates.** An open ticket has no close date. Choose the value to use *before* you convert:
`end = row["closed"] or today_text`. `date.fromisoformat(None)` is an error.

## Worked example

> Write `days_overdue(invoices, today)`. Each invoice is a dict with "id" and "due" (text). Return
> a dict from id to days overdue, only for invoices past due.

Say the plan first: *convert today once, convert each due date, subtract, keep the positive ones.*

```python
from datetime import date

def days_overdue(invoices, today):
    now = date.fromisoformat(today)
    late = {}
    for inv in invoices:
        days = (now - date.fromisoformat(inv["due"])).days
        if days > 0:
            late[inv["id"]] = days
    return late
```

Check it by hand: due June 28 and today June 30 gives 2. Due today gives 0, which isn't overdue.

## Traps

- **Subtracting the wrong way round:** negative days.
- **Forgetting `.days`:** you return a `timedelta`, not a number.
- **Converting a missing date:** a `TypeError`. Handle `None` first.
- **Using the real today** when the function is given one.

## Check yourself

1. What is `(date(2026, 3, 1) - date(2026, 2, 27)).days`?
2. Does `"2026-9-5" < "2026-10-01"` work as text?
3. How do you get the date 14 days before `d`?

## Answers

1. 2. February 2026 has 28 days.
2. No. Without the zeros, `"9"` sorts after `"1"`. Convert to dates.
3. `d - timedelta(days=14)`
