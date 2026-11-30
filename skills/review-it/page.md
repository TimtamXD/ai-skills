# The page

How you turn the proved findings into `review.json`, a page the user reads in two minutes and can act on. Explain it as you would to a bright child with ADHD: clever, new to this code, and gone the moment a sentence runs long, wanders or asks them to hold something in mind.

## The lesson

The page teaches the change before it lists what is wrong with it, so the reader understands the findings when they reach them. In the words rules below:

- **TL;DR**: one sentence of at most 15 words, then three or four steps with round numbers, in explain-it's [simple shape](../explain-it/SKILL.md#explain-anything-simply).
- **The problem**: what went wrong before this change, for whom, in one sentence, with one example from production and that record's admin `_link` from facts.md as `link`.
- **The solution**: what the change does about it, in one sentence, with the same example after.
- **How it works**: three to six steps from what triggers the code to what it stores, each a sentence and the `path:line` it happens at.
- **The ideas**: three to six that the reader needs, simplest first, each a name, a sentence of at most 12 words, an example of at most 15, and the entity, field or function that holds it in the code (`Backorder`, `Order.shipDate`).

## Shape

- **Headline.** One line: how many things to fix, how many questions, and what is at stake. "3 to fix (about $1,000 a week at stake) · 1 question".
- **Score.** The line `score.py` prints: each reviewer's track record from the results log.
- **Findings**, most serious first: `Breaking`, `Security`, `Risk`, `Question`, `Design`, `Nit`. At most eight; the rest go under "more", one line each. Each finding has:
  - **What goes wrong**: one sentence of at most 20 words, naming the bad outcome and who gets it.
  - **Example**: one tiny example with the real numbers from the evidence ("on 3 Mar, 5,000 orders waited on one lock"). When the sizing gives a record's admin `_link`, make the example that record and copy the link exactly as `link`: the page shows it as a Real example button.
  - **Fix**: at most 10 words, no code.
  - **Stake**: what leaving it costs against what fixing it costs, in real numbers ("$300 a week left alone; two hours to fix").
  - **When**: before merge, before deploy, soon after, or accept the risk. Within a tier, the best return on the fix goes first.
  - **Lenses**: the reviewer that raised it (`what breaks` or `design`), and its anchor (`path:line`), which is the only place code names appear.
  - **Status**: `ran` or `walked`, from your proof.
- **Questions** for the author or the business, one line each, with why the answer matters.
- **Clean**: one entry per thing a reviewer checked and found fine, `{"lens", "checked"}` ("admin-only, no personal data out").
- **Dropped**: one entry per finding your proof or the numbers killed, `{"lens", "what", "why"}`. It is how the reader learns what is fine.

## Words

- Write for a bright child with ADHD. The first line of every part says the point. Sentences of at most 12 words, one idea each; if a sentence needs a comma, try two.
- Anything with an order is a numbered list, and no list runs past five items.
- Every idea gets a concrete, everyday example with round numbers, and every finding ends with what to do.
- No tangents, history or caveats in the main text; they go under "more" or nowhere.
- Business words first, then the entity or field in brackets the first time it appears: "each order's ship date (`Order.shipDate`)", "the stock arrival (`StockArrival`)". The reader is learning the code, so the names are the bridge to it; never leave a name unexplained, and never use jargon for an idea that has no name in the code ("the payments wait their turn", not "row-level lock contention").
- Merge the same problem raised by both reviewers into one finding, keep the more serious tier, and name both.
- Never add a claim the findings do not carry, and never soften one the numbers proved.
- The reviewers worked to an expert standard and name their methods; the page keeps their rigour and drops their jargon. A low-confidence finding says so in plain words ("not sure yet: needs a check of …").
