---
name: code-bubbles
description: Walk a reader through real code one move at a time, with a speech bubble over the line each move is about, the tokens it means outlined, and an optional panel (a receipt, a checklist, a state table) that fills in as the moves happen. Or walk them across a picture, such as a Figma design or a screenshot, field by field, with a spotlight box that slides to each field, a bubble saying the problem it solves, and a link to the line of code behind it. Back/Next buttons and arrow keys, light and dark, phone width. Use when asked for a bubble walkthrough, "explain this code visually", "make it fun", a step-through of a function on a page or artifact, or a walkthrough of a design's fields or every field on a card, even if the skill isn't named.
---

# Code bubbles

One `.bb` block per walkthrough: the real code, a bubble per move, and an optional panel under it. `scripts/bubbles.py` draws it. The page needs no libraries, so it publishes as an artifact as is.

When the thing to walk through is a picture rather than code, such as a design, a screen or a screenshot, use section 8 instead.

## 1. Open with the problem and the fix

When the walkthrough is about a PR, a ticket or any change, open the page with two short paragraphs before any code, so the reader knows why the code exists:

- **The problem:** who it hurts and what they see, or can't do, today, with one real example. "When support opens an order, the Delivery card shows sample dates, so they can't tell which orders are running late."
- **The fix:** what the change does about it, ending in what someone can now see or do. Name each figure by what it means to that person, never by its field name. Say what is left for later when the reader would otherwise assume it's done.

Then add one line per walkthrough: what it shows, and whose real data it uses. Take the problem from the ticket or the PR description, and check it against the code.

Not this: "The PR fills in Shipped, Due, Delay and Carrier on the order response, so the card can come off sample data." It lists fields and never says who had which problem.

## 2. Cut the code, never retype it

Slice the function from the real file with a script, so the walkthrough changes when the code does. Keep it to one function or one short call site, about 5 to 20 lines. Add the line that uses it when that is part of the story, such as `val late = order.isLate(today)`.

## 3. Plan the moves

3 to 7 moves. Each move is one idea about one line, in the order the code runs, named with one word for its dot: Read, Name, Add, Compare, Save.

- `line` is the start of that line, ignoring indent, or its index when two lines start the same way.
- `tokens` are the bits of that line to outline, such as `["by", "fromRecord"]`. Each is matched once, left to right.
- `tone` (optional) is `"good"` or `"bad"`, and colours the move's dot, outline and bubble. `tag` (optional) puts a short label at the start of its bubble. Use both to walk through pros and cons on the code: `"tone": "bad", "tag": "Against"`. A page can link a list of the points to the moves by clicking `.bb-dot[data-to="n"]`.

## 4. Write the bubbles like a person

One to three sentences each, in HTML: `<b>` for the token, `<code>` for code.

- Write it the way you'd explain it to a colleague sitting beside you. The people and the money are the subject: "they've paid **$1,240.00**", not "amountPaid sums the payments".
- Use everyday words, and the code's own name only in `<b>`, where the outline points at it: "the 3 parcels still to ship", not "pendingShipments".
- Keep sentences short, about 15 words at most, with one idea each. Contractions are fine.
- Word headings and panel labels the same way. A heading asks the question its walkthrough answers ("How late is this order?"). A panel row reads the way a person would say it ("Should have arrived by 18 Nov").
- Not "Takes the order's total from the cart: $310.00 of goods plus $12.50 shipping". Instead: "First, the bill: $310.00 of goods, plus $12.50 to ship it."
- Say what the line does and what it leads to, with the real value it handles: "reads **$310.00**", not "reads the total".
- Take every number and label from a real run or response, never typed by hand. A "what if" number is worked out from a real one in the script, such as the real total plus $300.
- One light touch per walkthrough is enough: a "fun fact", a "say new code later…". The fun is in the movement and the panel, not jokes.
- Follow the project's writing standard, and run the prose lint it names over the text when the page is for the team.

## 5. Add a panel, if one helps

The panel is what the code builds, filling in as the reader steps: a receipt, a checklist of checks passed, a table of state. Any element in it with `data-show="n"` appears at move n; `data-hide="n"` vanishes at move n; both together show it for moves n to m − 1. Build it from the same real data as the bubbles. Style it with the host page's tokens.

## 6. Render

Inside a page built in Python:

```python
sys.path.insert(0, os.path.expanduser("~/.claude/skills/code-bubbles/scripts"))
from bubbles import render, assets

block = render(code, steps, title="How .isLate decides, one move at a time", panel=receipt_html,
               light=highlight_kotlin, pre_class="code")   # optional: reuse the page's highlighter and code style
page_html = ... + block + ... + assets()                     # assets() once per page, after the last block
```

For a standalone page: `python3 ~/.claude/skills/code-bubbles/scripts/bubbles.py spec.json out.html`, where `spec.json` is `{"title", "code", "steps", "panel"}`. Load the `artifact-design` skill before publishing a new page.

Colours come from the host's `--accent`, `--accent-soft`, `--surface`, `--sunken`, `--ink`, `--ink-2`, `--line`, `--mono` and `--font` when it has them, with defaults for light and dark otherwise.

Every walkthrough has a **Hide bubbles** button in its header. It shows the plain code, with no bubble, outline, step controls or panel, on every walkthrough on the page at once, and the browser remembers it for that viewer. Nothing to set up: `render()` adds it.

## 7. Check it in the browser

Step through every walkthrough with this, and read each row against the plan:

```js
const res = [];
for (const b of document.querySelectorAll('.bb')) {
  const n = JSON.parse(b.dataset.steps).length, rows = [];
  b.querySelector('.bb-dot[data-to="0"]').click();
  for (let i = 0; i < n; i++) {
    await new Promise(r => setTimeout(r, 250));
    rows.push(b.querySelector('.bb-count').textContent + ': ' + [...b.querySelectorAll('.bb-tok.on')].map(t => t.textContent).join(',')
      + ' | ' + [...b.querySelectorAll('.bb-panel [data-show], .bb-panel [data-hide]')].filter(e => !e.hidden && e.offsetParent).map(e => e.textContent.slice(0, 25)).join(' / '));
    b.querySelector('[data-move="1"]').click();
  }
  res.push(rows);
}
res
```

Then look at it, waiting half a second after each click for the bubble's pop to finish:

1. Light and dark.
2. 375px wide, with `scrollWidth` equal to `clientWidth`. Long lines scroll inside the code block, not the page.
3. Arrow keys after clicking into the block.
4. **Hide bubbles** on one block: every block shows plain code, and arrow keys do nothing. **Show bubbles** brings each back at the step it was on.

## 8. Over a picture instead of code

For a design or a screenshot: the picture itself, a spotlight box that slides from field to field while the rest dims, and a bubble pointing at each one. `scripts/picture_bubbles.py` draws it. Built first to walk every card in a Figma design, field by field.

**Page shape.** Keep it quiet:
- One walkthrough per card or screen. Switch pictures inside it when a field only shows in another variant, rather than adding a second block.
- Over each walkthrough, the card's name and one line, "**The problem:** nobody sees a late parcel coming."
- At the top, a short list of gaps between the design and the build, each linking to its card. Put smaller slips in a collapsed `<details>`.
- No source tables, no step pills, no second copy of the pictures. The bubbles carry it.

**Bubbles: the problem, then what the field does about it.** One or two short sentences. "Two days late is a lot for next-day delivery and little for sea freight. The share of the promised time sets the colour." Not a definition of the field. A field that exists but isn't wired up, or wired up with nothing in the design, is a gap: `"gap": true` draws it in red with a Gap tag. Section 4's rules on plain words still apply.

**Foot: the line of code behind the field.** `scripts/line_links.py` blames the field's line and links the change that last touched it, whether it's merged to master or only on a branch. The foot reads "`daysLate ↗` in #9 · ticket #7". When nothing is built yet, say "Not built yet", not a field name from a ticket: `footer([], ticket=14, unbuilt=True, repo=...)`. Link the card's own line (the admin component) for fields that only exist on screen, once it's built. Run `verify()` on every link: the file is in the commit and the linked line still holds the field.

**Pictures from Figma.**
- `get_screenshot` each variant's own node, not a frame that holds them all. A big frame comes back scaled down, so crops drift by several pixels.
- Screenshots are 1x. A drop shadow adds a margin even with `contentsOnly`: a 960×372 card came back 968×380, 4px from the left and 2px from the top. Trim it with `sips -s format png --cropOffset 2 4 -c 372 960 in.png --out out.png`, after checking where the border starts.

**Boxes.** `[x, y, w, h]` in the picture's own pixels, from `get_metadata` on the node you screenshot. Save the XML and run `python3 scripts/figma_boxes.py metadata.xml`. It adds up every parent's offset. Doing it by hand measured a banner's text from the icon beside it and put every box 16px off. Hand-measure only what `get_metadata` can't see, like a badge inside an instance, from the picture.

**Render.**

```python
sys.path.insert(0, os.path.expanduser("~/.claude/skills/code-bubbles/scripts"))
from picture_bubbles import render, assets, sheet
from line_links import locate, footer

late = locate("origin/main", "src/orders/Delivery.kt", r"val daysLate: Int", repo="~/code/shop")
steps = [{"name": "Days late", "img": 0, "box": [24, 60, 244, 32],
          "text": "Support need the size of the problem. This is how many days past the promised date the parcel is.",
          "foot": footer([("daysLate", late)], ticket=7)}]
page_html = ... + render("Order delivery", ["figma/delivery.png"], steps) + ... + assets()
```

Colours come from the host's `--accent`, `--accent-soft`, `--surface`, `--ink`, `--ink-2`, `--faint`, `--line`, `--bad`, `--bad-soft`, `--dim`, `--frame`, `--font` and `--mono`, with defaults otherwise.

**Check it.**
1. `sheet(walkthroughs, "sheet.html")` draws every box on its picture, one cell each. Serve the folder, open it, and look at every cell. This is what catches an offset box. The layout check below can't.
2. In the browser, step every walkthrough: one picture showing, and every box and bubble inside its stage.

```js
const out = [];
for (const ib of document.querySelectorAll('.ib')) {
  const n = JSON.parse(ib.dataset.steps).length, st = ib.querySelector('.ib-stage'), inn = ib.querySelector('.ib-inner'), bad = [];
  for (let i = 0; i < n; i++) {
    ib.querySelector(`.ib-seg[data-to="${i}"]`).click();
    const b = ib.querySelector('.ib-box'), bu = ib.querySelector('.ib-bubble'), l = parseFloat(b.style.left), t = parseFloat(b.style.top);
    const shown = [...ib.querySelectorAll('.ib-img')].filter(x => !x.hidden).length;
    if (shown !== 1 || l < -6 || t < -6 || l + parseFloat(b.style.width) > st.clientWidth + 6 || t + parseFloat(b.style.height) > st.clientHeight + 6
        || parseFloat(bu.style.left) < 0 || parseFloat(bu.style.left) + bu.offsetWidth > inn.clientWidth + 1) bad.push(i + 1);
  }
  out.push(ib.getAttribute('aria-label') + ': ' + n + ' steps, problems at ' + JSON.stringify(bad));
}
out.join('\n')
```

3. Light, dark and 375px wide: the page doesn't scroll sideways, and a wide picture scrolls inside its block.
4. A browser pane that's hidden pauses CSS transitions, so a screenshot can catch a box mid-slide or a bubble still faded in. Read the box's `style` values before calling it a bug.
