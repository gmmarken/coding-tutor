# Python: one pass with a lookup

**Why it matters:** the slow answer loops inside a loop. Replacing the inner loop with a dict or a
set is the most common improvement interviewers hope to hear.

## The idea

Searching a list checks every item. Looking in a **dict** or **set** takes about the same time
however big it is. So: **build a lookup in one pass, then use it in the next.**

- **Joining two lists:** build `{id: row}` from one, then look up each row of the other.
- **Seen before?** Keep a set as you go: check it, *then* add to it.
- **Find a partner:** for each number, ask whether the number you need has been seen.

Say the cost out loud. A loop inside a loop over n items is about n times n steps, written
**O(n²)**. Two separate passes are about 2n, written **O(n)**: 10,000 items is 20,000 steps
instead of 100 million.

Decide what a miss means: skip the row, use a default with `.get`, or let it fail.

## Worked example

> Write `add_country(people, cities)`. people are [name, city] pairs and cities are
> [city, country] pairs. Return [name, country], leaving out people whose city isn't listed.

Say the plan first: *build a city-to-country dict, then one pass over people.*

```python
def add_country(people, cities):
    country_of = {}
    for city, country in cities:         # one pass to build
        country_of[city] = country
    result = []
    for name, city in people:            # one pass to use
        if city in country_of:
            result.append([name, country_of[city]])
    return result
```

Say the complexity: *O(n + m) time, and O(m) memory for the dict.*

## Traps

- **Building the lookup inside the loop:** it's rebuilt for every row, and slow again.
- **Adding to the set before checking it:** everything looks like a repeat.
- **`d[key]` on a missing key:** a `KeyError`. Use `.get` or check first.
- **Repeated keys:** a dict keeps only the last value. If keys repeat, store lists.

## Check yourself

1. Why is `x in my_list` inside a loop slow?
2. Which do you do first when looking for a repeat: check or add?
3. Two lists of 1,000. About how many steps for nested loops, and for a lookup?

## Answers

1. Each check walks the list, so the total grows with n times n.
2. Check, then add.
3. A million, and about 2,000.
