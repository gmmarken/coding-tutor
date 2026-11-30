# Python: lists and loops

**Why it matters:** most Python questions hand you a list and ask for another list, or one
number from it. The loop is the part you'll write every time.

## The idea

A **list** holds values in order: `nums = [4, 9, 2]`.

- `nums[0]` is the first value and `nums[-1]` the last. `len(nums)` is how many there are.
- `nums.append(7)` adds one to the end. It changes the list and gives back `None`.

A **for loop** does something once for each value:

- `for n in nums:` sets `n` to 4, then 9, then 2. The indented lines run each time.
- `if n > 3:` runs its own indented lines only when the condition is true.
- Compare with `==`, `!=`, `<`, `<=`, `>`, `>=`. Combine with `and`, `or`, `not`.

Nearly every loop has three parts: **start** with something empty (a 0 or an empty list),
**update** it inside the loop, and **return** it after the loop.

Indentation decides what's inside. A line level with `for` runs once, when the loop is over.

## Worked example

> Write `total_paid(amounts)`: add up the amounts, ignoring negative ones (refunds).

Say the plan first: *start at 0, look at each amount, add it if it isn't negative, return the
total at the end.*

```python
def total_paid(amounts):
    total = 0                    # start
    for amount in amounts:
        if amount >= 0:
            total += amount      # update: short for total = total + amount
    return total                 # after the loop, level with "for"
```

Check it by hand: for `[10, -4, 5]` the total goes 10, then stays 10, then 15. For an empty
list the loop never runs, so it returns 0.

## Traps

- **`return` inside the loop:** the function stops at the first value.
- **The starting value inside the loop:** it's reset every time round.
- **`result = result.append(x)`:** `append` gives back `None`. Write `result.append(x)`.
- **Changing a list while looping over it** skips values. Build a new list.

## Check yourself

1. What is `[5, 8, 1][-1]`?
2. A loop has `return total` indented under the `if`. What happens?
3. What should a function that builds a list return when the input is empty?

## Answers

1. `1`, the last value.
2. It returns at the first value that passes the `if`.
3. An empty list, `[]`. Starting with an empty list gives you that for free.
