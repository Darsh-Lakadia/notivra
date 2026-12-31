# Formula language

A formula property computes a value for each row from the row's other properties. This document
is the specification: the parser, type checker and evaluator in
`apps/api/app/modules/databases/formula.py` follow it, and the function list is **frozen** for
Phase 7. Adding a function later means updating this document first.

## Values and types

| Type    | Written as                      | Comes from                                      |
| ------- | ------------------------------- | ----------------------------------------------- |
| number  | `3`, `2.5`, `1e3`               | number                                          |
| text    | `"text"`, with `\"` and `\\`    | title, text, URL, email, select (option name)   |
| boolean | `true`, `false`                 | checkbox                                        |
| date    | no literal; see `parseDate`     | date (its start)                                |
| list    | no literal                      | multi-select, person, relation (names, titles)  |

Rollups and other formulas give the type of their result. Every type can also be **empty**: a property without a value. Empty is not an error:

- Arithmetic and comparison with an empty value give empty: `prop("Price") * 2` stays empty
  while Price is empty.
- `if`, `empty`, `toNumber`, `concat`, `length`, `contains` and `format` accept empty values
  and treat them as described below.
- `&&`, `||` and `!` treat empty as false.

A result is stored with the row so that it can be filtered and sorted. A list result is stored as
text, joined with `, `.

## Syntax

```
prop("Name")                 the value of the property called Name
1 + 2 * 3                    7
"Hello, " + prop("Name")     text joins with +
prop("Done") and not prop("Blocked")
if(prop("Points") > 3, "Big", "Small")
```

Operators, from the loosest to the tightest:

| Operator                      | Meaning                                                    |
| ----------------------------- | ---------------------------------------------------------- |
| `\|\|`, `or`                  | either (booleans)                                          |
| `&&`, `and`                   | both (booleans)                                            |
| `==`, `!=`                    | equal, not equal (same type on both sides)                 |
| `<`, `<=`, `>`, `>=`          | order (numbers, texts, dates). Comparisons do not chain.   |
| `+`, `-`                      | add, subtract; `+` also joins texts                        |
| `*`, `/`, `%`                 | multiply, divide, remainder. Dividing by zero is an error. |
| `^`                           | power, right to left: `2 ^ 3 ^ 2` is `2 ^ 9`               |
| `-x`, `!x`, `not x`           | negative, not                                              |

Parentheses group. Names are case-sensitive. Whitespace and line breaks do not matter.

Property names are written inside `prop("…")`. When a property is renamed, every formula that
uses it is rewritten to the new name. When a property is deleted, formulas that used it show the
problem "There is no property called …" until they are changed.

## Functions

### Logic

| Function                 | Result            | Notes                                       |
| ------------------------ | ----------------- | ------------------------------------------- |
| `if(condition, a, b)`    | type of a and b   | a and b must have the same type             |
| `empty(value)`           | boolean           | true for an empty value, `""` and no items  |

### Numbers

| Function                 | Result | Notes                                                   |
| ------------------------ | ------ | ------------------------------------------------------- |
| `abs(n)`                 | number |                                                         |
| `ceil(n)`, `floor(n)`    | number |                                                         |
| `round(n)`, `round(n, d)`| number | half away from zero; d from 0 to 10 decimal places      |
| `sqrt(n)`                | number | n must not be negative                                  |
| `sign(n)`                | number | -1, 0 or 1                                              |
| `pow(base, exponent)`    | number | the same as `^`                                         |
| `min(n, …)`, `max(n, …)` | number | one or more numbers                                     |
| `toNumber(value)`        | number | text is read as a number; true is 1, false is 0; text that is not a number gives empty |

### Text

| Function                          | Result  | Notes                                       |
| --------------------------------- | ------- | ------------------------------------------- |
| `concat(value, …)`                | text    | joins any values; empty values add nothing  |
| `length(text or list)`            | number  | characters or items; empty is 0             |
| `lower(t)`, `upper(t)`, `trim(t)` | text    |                                             |
| `contains(text or list, part)`    | boolean | for a list: whether it has that item        |
| `startsWith(t, part)`, `endsWith(t, part)` | boolean |                                    |
| `replace(t, find, replacement)`   | text    | every occurrence                            |
| `slice(t, start)`, `slice(t, start, end)` | text | characters from start up to end; negative counts from the end |
| `format(value)`                   | text    | any value as text; numbers without trailing zeros |
| `join(list, separator)`           | text    |                                             |

### Dates

Units are `"years"`, `"months"`, `"weeks"`, `"days"`, `"hours"` and `"minutes"`. All dates are in
UTC. There is no `now()`: a stored result would be wrong a moment later, and a database would
have to be computed again all the time.

| Function                           | Result | Notes                                          |
| ---------------------------------- | ------ | ---------------------------------------------- |
| `dateAdd(date, amount, unit)`      | date   | months keep the day, or use the month's last   |
| `dateSubtract(date, amount, unit)` | date   |                                                |
| `dateBetween(end, start, unit)`    | number | whole units from start to end; negative when end is earlier |
| `formatDate(date, pattern)`        | text   | `YYYY`, `MMMM` (January), `MMM` (Jan), `MM`, `M`, `DD`, `D`, `HH`, `mm` |
| `parseDate(text)`                  | date   | ISO 8601 such as `2026-01-31` or `2026-01-31T09:30`; anything else gives empty |
| `year(d)`, `month(d)`, `day(d)`    | number | month from 1 to 12                             |
| `weekday(d)`                       | number | 1 is Monday, 7 is Sunday                       |
| `hour(d)`, `minute(d)`             | number |                                                |

## Limits

These keep a formula from slowing down the server or the database, whatever its author writes.

| Limit                         | Value  | When it is reached                         |
| ----------------------------- | ------ | ------------------------------------------ |
| Characters in a formula       | 2,000  | the formula is refused                     |
| Parts (nodes) in a formula    | 300    | the formula is refused                     |
| Nesting depth                 | 40     | the formula is refused                     |
| Steps for one row             | 10,000 | that row shows an error instead of a value |
| Characters in a text result   | 10,000 | that row shows an error instead of a value |

## Checks before saving

A formula is checked when it is saved: its syntax, the names of its properties and functions, the
number and types of the arguments, and whether formulas depend on each other in a circle
(`A` uses `B` and `B` uses `A`). Any of these gives `422 invalid_formula` with a message that says
what is wrong. Errors that depend on a row's values, such as dividing by zero, show in that row's
cell instead.

## When results change

A row's formulas are computed again when one of its values changes, and when a value changes in a
row that a rollup of this row reads (up to four relations away). Changing a formula computes every
row again: at once for databases of up to 1,000 rows, and in the background (`databases.recompute`)
for larger ones.
