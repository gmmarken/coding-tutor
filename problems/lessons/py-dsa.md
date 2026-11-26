# Easy algorithms

**Why it matters:** an occasional online assessment includes one LeetCode-easy problem. The
bar is a correct, reasonably efficient answer and a clear explanation of its cost.

## The idea

- **Big-O is "how does the work grow?"** One pass over n items is O(n). A loop inside a loop
  is O(n squared): 10,000 items means 100 million steps.
- **Hash lookups are the main trick.** `x in a_set` and `a_dict[key]` take about the same time
  however big they are. Swapping an inner loop for a set or dict lookup turns O(n squared)
  into O(n).
- **Sort, then scan.** Sorting costs O(n log n), and afterwards neighbours are related: runs,
  overlaps and repeats sit next to each other.
- **Clean first.** Remove repeats with a set and convert strings to real types (dates,
  numbers) before the main logic.

## Worked example

> Return the first id that repeats while scanning left to right, or `None`.

Slow idea: for each id, look back through everything before it. That's O(n squared).
Better: remember what you've seen.

```python
def first_duplicate(ids):
    seen = set()
    for x in ids:            # one pass: O(n)
        if x in seen:        # instant lookup
            return x
        seen.add(x)
    return None
```

Say the complexity out loud: *one pass, O(n) time, and O(n) extra memory for the set.*

## Traps

- Returning too early, for example `return None` inside the loop.
- Forgetting the "nothing found" case.
- Comparing date *strings* when the gap between them matters. Convert with
  `date.fromisoformat` first.

## Check yourself

1. Two-sum: why a dict from value to index rather than a set?
2. What does sorting buy you for "longest streak of consecutive days"?

## Answers

1. You need to return *where* the partner was, not just whether it exists.
2. Consecutive days end up next to each other, so one pass that compares each day with the previous one finds every run.
