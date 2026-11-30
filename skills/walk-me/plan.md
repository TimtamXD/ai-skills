# Plan format

`tour.py build` reads one JSON plan. Numbers in brackets are word limits; `tour.py` warns past them.

```json
{
  "title": "#15 Ship backorders when stock lands",
  "pitch": "[15] the TL;DR sentence",
  "example": ["[15] each of three or four steps, round numbers"],
  "diagram": "change.svg",
  "caption": "[15] what changes",
  "catch_up": {
    "familiar": false,
    "familiarity": "new to you: none of your commits touch the stock code",
    "diagram": "area.svg",
    "caption": "[15] how it works today",
    "concepts": [
      {"id": "backorder", "level": "new", "name": "Backorder", "says": "[12]", "example": "[15]", "code": "Backorder"}
    ],
    "history": [{"date": "2026-10-13", "pr": 12, "title": "PR title", "by": "Sam", "what": "[10]"}],
    "docs": [{"title": "Stock operations", "href": "https://github.com/…", "why": "the full design, long"}],
    "people": ["Sam: wrote all of it."]
  },
  "impact": [{"who": "Finance", "what": "[12]", "evidence": "a number and its source"}],
  "chapters": [
    {"title": "Arrival ships the backorder", "kind": "logic", "introduces": "backorder",
     "what": "[15]", "look": ["[10] a question to hold while reading"],
     "files": ["Backorders.kt:206-264", "BackordersTest.kt:69-100"],
     "notes": [{"at": "Backorders.kt:233", "text": "[15]"}],
     "runs": [{"name": "shipBackorder", "at": "StockArrivals.kt:180", "does": "[12] what this step does", "here": true}],
     "before": {"at": "Backorders.kt:-210", "words": "[25] what the old line did", "example": "[15] what went wrong, real numbers"},
     "steps": [{"at": "Backorders.kt:233-235", "words": "[25] what these lines do, same numbers"}],
     "ask": {"q": "[15]", "a": "[20]"}}
  ],
  "split": [{"title": "Ship", "chapters": [4], "why": "optional"}],
  "split_comment": "optional: replaces the generated review-body line",
  "review": "review.json",
  "concerns": [{"at": "StockArrivals.kt:301", "text": "[15]", "status": "unproven"}]
}
```

- **The page** opens on the TL;DR (`pitch`, `example`, `diagram`), then the ideas, who it affects, the chapters and "To settle". The split, the line map and `history`, `docs` and `people` sit folded at the end.
- **`familiar`** folds the ideas. Set it from `tour.py history`.
- **`level`** is `basics` (what exists and why, no code), `today` (the system before this PR) or `new` (what the PR adds). Cards show in that order, then plan order.
- **`kind`** is `shape`, `logic`, `wiring`, `ui`, `tests` or `docs`. `wiring` and `docs` default to `skim`, which reads at 60 lines a minute instead of 15.
- **`introduces`** names the one idea a chapter adds, by `id`.
- **`files`** entries are `path` (every hunk), `path#2,3` (hunks numbered as `tour.py hunks` lists them) or `path:120-240,300-310` (new-file line ranges; a deletion goes with the line after it). A path can be any unique suffix. A deleted file is listed whole. A changed line belongs to the first chapter that lists it; lines no chapter lists land in a last chapter, "Not yet placed".
- **`runs`, `before` and `steps`** explain the chapter in words before its diff. `runs` lists the path from what triggers the code down to the changed function, top first; `here` marks the step this chapter changes, and its `at` may name any file at the head commit, changed or not. `before` quotes the old line: use `path:-40` for a line the PR deletes, or `path:42` for an unchanged line that now behaves differently. Each step's `at` is `path:42` or `path:42-45` at the head commit, at most six lines, with added lines shown green. `tour.py` warns when a logic or shape chapter has no explanation.
- **`notes`** decide what a chapter shows first: each noted line with two lines either side. The rest of its code is folded.
- **`at`** is `path:42` for new line 42, or `path:-40` for old line 40 on a deleted line. A note must be on a line its chapter shows. A concern shows under its line in the chapter that holds that line.
- **Text** may use `` `code` `` and `[links](https://…)`. Link an idea with `#idea-<id>` and a chapter with `#ch<n>`.
- **`review`** names review-it's review, saved as JSON beside the plan, to review-it's [page brief](../review-it/page.md). `tour.py` warns when a finding's sentence runs past 20 words or its fix past 10.
- **`concerns`** are the user's own flags from the walk; **`status`** is `unproven`, `proved` or `dropped`.

## Diagrams

An SVG file beside the plan, drawn per the `artifact-diagramming` skill, with two or three words to a label. `tour.py` parses it and refuses any element or attribute off its allowlist: no scripts, styles, links out, images, animation or event handlers. Prefix marker ids with the file's name, since every diagram shares one page.

The page styles these classes in both themes, so use them instead of colours:

| For | Classes |
|---|---|
| Text | `title`, `muted`, `hl` (the new thing), `gone` (what is removed) |
| Boxes | `box`, `box-soft`, `box-new`, `box-gone` |
| Lines | `edge`, `edge-new`, `edge-gone`, `divider` |
| Arrowhead paths | `head`, `head-new`, `head-gone` |
