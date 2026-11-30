"""
Picture bubbles: walks a reader across a picture (a design, a screenshot) one field at a time. A spotlight box slides to
the field each step is about, the rest of the picture dims, and a speech bubble points at it. One walkthrough can switch
between several pictures, such as the variants of one card.

From Python:
    from picture_bubbles import render, assets
    page_html = render("Current plan", ["figma/plan.png"], steps) + ... + assets()   # assets() once, after the last one

Each step: {"name", "img": index into images, "box": [x, y, w, h] in the picture's own pixels, "text": the bubble as HTML}.
Optional: "more" (extra boxes, outlined but not spotlit), "foot" (HTML under a rule, such as line_links.footer()),
"gap" (true: drawn in red, for something missing), "tag" (a short label at the start of the bubble).

Check every box before publishing:
    python3 picture_bubbles.py --sheet spec.json sheet.html     # every step's box drawn on its picture, one cell each
Standalone page:
    python3 picture_bubbles.py spec.json out.html
spec.json is {"title", "images", "steps"}, or {"walkthroughs": [{"title", "images", "steps"}, ...]}; image paths are
relative to the spec file.
"""
import base64
import html
import json
import os
import sys


def _png_size(data):
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def _image(path, embed):
    with open(path, "rb") as f:
        data = f.read()
    w, h = _png_size(data)
    src = "data:image/png;base64," + base64.b64encode(data).decode() if embed else path
    return src, w, h


def render(title, images, steps, *, embed=True, max_min_width=640):
    """One walkthrough. images: PNG paths. embed=False references them by path instead of inlining them."""
    pics = [_image(p, embed) for p in images]
    imgs = "".join(f'<img class="ib-img" data-i="{i}" src="{src}" width="{w}" height="{h}" alt="{html.escape(title)}"{" hidden" if i else ""}>'
                   for i, (src, w, h) in enumerate(pics))
    payload = []
    for s in steps:
        _, w, h = pics[s["img"]]
        tag = f'<span class="ib-tag">{html.escape(s["tag"])}</span>' if s.get("tag") else ""
        foot = f'<span class="ib-foot">{s["foot"]}</span>' if s.get("foot") else ""
        payload.append({"img": s["img"], "w": w, "h": h, "box": s["box"], "more": s.get("more", []), "name": s["name"],
                        "gap": bool(s.get("gap")), "html": tag + s["text"] + foot})
    segs = "".join(f'<button type="button" class="ib-seg{" gap" if s.get("gap") else ""}" data-to="{n}" aria-label="Step {n + 1}: {html.escape(s["name"])}"></button>'
                   for n, s in enumerate(steps))
    min_width = min(pics[0][1], max_min_width)
    return f'''<div class="ib" tabindex="0" aria-label="{html.escape(title)}" data-steps='{html.escape(json.dumps(payload), quote=True)}'>
<div class="ib-scroll"><div class="ib-inner" style="min-width:{min_width}px">
<div class="ib-stage">{imgs}<div class="ib-box"></div></div>
<div class="ib-bubble" role="status" aria-live="polite"><div class="ib-text"></div></div>
</div></div>
<div class="ib-nav"><button type="button" class="ib-btn" data-move="-1" aria-label="Back">←</button>
<div class="ib-mid"><div class="ib-label"><b class="ib-name"></b><span class="ib-count"></span></div><div class="ib-segs">{segs}</div></div>
<button type="button" class="ib-btn primary" data-move="1">Next →</button></div>
</div>'''


STYLE = """<style>
.ib { --ib-accent: var(--accent, #175FB0); --ib-accent-soft: var(--accent-soft, rgba(23, 95, 176, .16)); --ib-surface: var(--surface, #FFFFFF);
  --ib-ink: var(--ink, #1B2530); --ib-ink-2: var(--ink-2, #5B6B7D); --ib-faint: var(--faint, #8593A3); --ib-line: var(--line, #DDE4EC);
  --ib-bad: var(--bad, #C0302C); --ib-bad-soft: var(--bad-soft, rgba(192, 48, 44, .14)); --ib-dim: var(--dim, rgba(16, 28, 44, .34));
  --ib-frame: var(--frame, #EEF1F5); --ib-font: var(--font, system-ui, -apple-system, sans-serif); --ib-mono: var(--mono, ui-monospace, SFMono-Regular, Menlo, monospace);
  background: var(--ib-surface); color: var(--ib-ink); font-family: var(--ib-font); border: 1px solid var(--ib-line); border-radius: 16px; padding: 14px; outline: none; }
@media (prefers-color-scheme: dark) {
  .ib { --ib-accent: var(--accent, #6AA6EE); --ib-accent-soft: var(--accent-soft, rgba(106, 166, 238, .2)); --ib-surface: var(--surface, #161E28);
    --ib-ink: var(--ink, #E4EAF1); --ib-ink-2: var(--ink-2, #A2AFBD); --ib-faint: var(--faint, #74828F); --ib-line: var(--line, #283442);
    --ib-bad: var(--bad, #F2827C); --ib-bad-soft: var(--bad-soft, rgba(242, 130, 124, .18)); --ib-dim: var(--dim, rgba(5, 10, 16, .45)); --ib-frame: var(--frame, #1D2733); }
}
.ib:focus-visible { box-shadow: 0 0 0 3px var(--ib-accent-soft); }
.ib-scroll { overflow-x: auto; }
.ib-inner { position: relative; }
.ib-stage { position: relative; overflow: hidden; border-radius: 10px; background: var(--ib-frame); line-height: 0; cursor: pointer; }
.ib-img { display: block; width: 100%; height: auto; }
.ib-img[hidden] { display: none; }
.ib-box { position: absolute; border: 2px solid var(--ib-accent); border-radius: 7px; pointer-events: none;
  box-shadow: 0 0 0 4px var(--ib-accent-soft), 0 0 0 9999px var(--ib-dim);
  transition: left .38s cubic-bezier(.3, .7, .2, 1), top .38s cubic-bezier(.3, .7, .2, 1), width .38s cubic-bezier(.3, .7, .2, 1), height .38s cubic-bezier(.3, .7, .2, 1); }
.ib-box.extra { box-shadow: 0 0 0 4px var(--ib-accent-soft); }
.ib.gap .ib-box { border-color: var(--ib-bad); }
.ib.gap .ib-box:not(.extra) { box-shadow: 0 0 0 4px var(--ib-bad-soft), 0 0 0 9999px var(--ib-dim); }
.ib.gap .ib-box.extra { box-shadow: 0 0 0 4px var(--ib-bad-soft); }
.ib-box.jump { transition: none; }
.ib-bubble { position: absolute; z-index: 2; width: min(400px, calc(100% - 16px)); box-sizing: border-box; padding: 11px 14px 10px; border-radius: 14px;
  background: var(--ib-surface); color: var(--ib-ink); border: 1.5px solid var(--ib-accent); box-shadow: 0 10px 28px rgba(10, 25, 45, .22); font-size: 14px; line-height: 1.5; }
.ib-bubble::before { content: ""; position: absolute; left: var(--arrow, 24px); width: 12px; height: 12px; background: var(--ib-surface); transform: rotate(45deg);
  top: -7.5px; border-left: 1.5px solid var(--ib-accent); border-top: 1.5px solid var(--ib-accent); }
.ib-bubble.up::before { top: auto; bottom: -7.5px; border: 0; border-right: 1.5px solid var(--ib-accent); border-bottom: 1.5px solid var(--ib-accent); }
.ib.gap .ib-bubble, .ib.gap .ib-bubble::before { border-color: var(--ib-bad); }
.ib-bubble.pop { animation: ib-pop .3s ease-out; }
@keyframes ib-pop { from { opacity: 0; transform: translateY(4px) scale(.98); } to { opacity: 1; transform: none; } }
.ib-bubble code { font: 12px var(--ib-mono); }
.ib-foot { display: block; margin-top: 7px; padding-top: 7px; border-top: 1px solid var(--ib-line); font-size: 12px; line-height: 1.6; color: var(--ib-faint); }
.ib-foot a { color: var(--ib-accent); }
.ib-foot code { color: var(--ib-ink-2); }
.ib-foot a.ln { text-decoration: none; border-radius: 4px; padding: 1px 4px; margin: 0 -1px; background: var(--ib-accent-soft); }
.ib-foot a.ln code { color: var(--ib-accent); font-weight: 600; }
.ib-foot a.ln::after { content: " ↗"; font-size: 11px; color: var(--ib-accent); }
.ib-foot a.ln:hover, .ib-foot a.ln:focus-visible { background: var(--ib-accent); }
.ib-foot a.ln:hover code, .ib-foot a.ln:hover::after, .ib-foot a.ln:focus-visible code, .ib-foot a.ln:focus-visible::after { color: var(--ib-surface); }
.ib-foot .w { white-space: nowrap; }
.ib-tag { display: inline-block; margin-right: 6px; padding: 0 7px; border-radius: 999px; background: var(--ib-bad-soft); color: var(--ib-bad); font-size: 10.5px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; vertical-align: 1px; }
.ib-nav { display: flex; align-items: center; gap: 12px; margin-top: 12px; }
.ib-mid { flex: 1; min-width: 0; }
.ib-label { display: flex; justify-content: space-between; gap: 8px; font-size: 13px; margin-bottom: 5px; }
.ib-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ib-count { color: var(--ib-faint); white-space: nowrap; font-variant-numeric: tabular-nums; }
.ib-segs { display: flex; gap: 3px; }
.ib-seg { flex: 1; height: 6px; padding: 0; border: 0; border-radius: 3px; background: var(--ib-line); cursor: pointer; }
.ib-seg.done { background: color-mix(in srgb, var(--ib-accent) 45%, var(--ib-line)); }
.ib-seg.on { background: var(--ib-accent); }
.ib-seg.gap { box-shadow: inset 0 -2px 0 var(--ib-bad); }
.ib-seg.gap.on { background: var(--ib-bad); }
.ib-btn { border: 1px solid var(--ib-line); background: var(--ib-surface); color: var(--ib-ink); border-radius: 9px; padding: 7px 13px; font: 600 13.5px var(--ib-font); cursor: pointer; white-space: nowrap; }
.ib-btn.primary { background: var(--ib-accent); border-color: var(--ib-accent); color: #FFFFFF; }
.ib-btn:disabled { opacity: .4; cursor: default; }
@media (prefers-reduced-motion: reduce) { .ib-box { transition: none; } .ib-bubble.pop { animation: none; } }
</style>"""

SCRIPT = """<script>
document.querySelectorAll('.ib').forEach(function (ib) {
  var steps = JSON.parse(ib.dataset.steps), at = 0;
  var inner = ib.querySelector('.ib-inner'), stage = ib.querySelector('.ib-stage'), imgs = ib.querySelectorAll('.ib-img');
  var box = ib.querySelector('.ib-box'), bubble = ib.querySelector('.ib-bubble'), text = ib.querySelector('.ib-text');
  var segs = ib.querySelectorAll('.ib-seg'), extras = [], PAD = 4, GAP = 12;
  function rect(el, r, s) {
    el.style.left = (r[0] - PAD) * s + 'px'; el.style.top = (r[1] - PAD) * s + 'px';
    el.style.width = (r[2] + 2 * PAD) * s + 'px'; el.style.height = (r[3] + 2 * PAD) * s + 'px';
  }
  function place(step) {
    var s = stage.clientWidth / step.w, W = inner.clientWidth, H = step.h * s;
    var bx = (step.box[0] - PAD) * s, by = (step.box[1] - PAD) * s, bw = (step.box[2] + 2 * PAD) * s, bh = (step.box[3] + 2 * PAD) * s;
    var w = bubble.offsetWidth, h = bubble.offsetHeight, cx = bx + bw / 2;
    var left = Math.max(8, Math.min(cx - w / 2, W - w - 8));
    var below = by + bh + GAP, above = by - GAP - h, up = below + h > H && above >= 0;
    return { left: left, top: up ? above : below, up: up, arrow: Math.max(14, Math.min(cx - left - 7, w - 26)), H: H };
  }
  function reserve() {
    var need = 0, keep = text.innerHTML;
    steps.forEach(function (step) {
      text.innerHTML = step.html;
      var p = place(step); if (!p.up) need = Math.max(need, p.top + bubble.offsetHeight - p.H + 10);
    });
    text.innerHTML = keep; inner.style.paddingBottom = Math.max(0, need) + 'px';
  }
  function show(n, jump) {
    var prev = steps[at];
    at = Math.max(0, Math.min(steps.length - 1, n));
    var step = steps[at];
    imgs.forEach(function (im) { im.hidden = +im.dataset.i !== step.img; });
    var s = stage.clientWidth / step.w;
    box.classList.toggle('jump', !!jump || prev.img !== step.img);
    rect(box, step.box, s);
    extras.forEach(function (e) { e.remove(); }); extras = [];
    step.more.forEach(function (r) { var e = document.createElement('div'); e.className = 'ib-box extra'; rect(e, r, s); stage.appendChild(e); extras.push(e); });
    ib.classList.toggle('gap', step.gap);
    text.innerHTML = step.html;
    var p = place(step);
    bubble.style.left = p.left + 'px'; bubble.style.top = p.top + 'px'; bubble.style.setProperty('--arrow', p.arrow + 'px');
    bubble.classList.toggle('up', p.up);
    bubble.classList.remove('pop'); void bubble.offsetWidth; bubble.classList.add('pop');
    segs.forEach(function (g, i) { g.classList.toggle('on', i === at); g.classList.toggle('done', i < at); });
    ib.querySelector('.ib-name').textContent = step.name;
    ib.querySelector('.ib-count').textContent = (at + 1) + ' of ' + steps.length;
    ib.querySelector('[data-move="-1"]').disabled = at === 0;
    ib.querySelector('[data-move="1"]').textContent = at === steps.length - 1 ? 'Start again' : 'Next →';
    void box.offsetWidth; box.classList.remove('jump');
  }
  function next() { show(at === steps.length - 1 ? 0 : at + 1); }
  ib.addEventListener('click', function (e) {
    if (e.target.closest('a')) return;
    var move = e.target.closest('[data-move]'), seg = e.target.closest('[data-to]');
    if (move) { if (+move.dataset.move === 1) next(); else show(at - 1); }
    else if (seg) show(+seg.dataset.to);
    else if (e.target.closest('.ib-stage')) next();
  });
  ib.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowRight') { next(); e.preventDefault(); }
    if (e.key === 'ArrowLeft') { show(at - 1); e.preventDefault(); }
  });
  function layout() { reserve(); show(at, true); }
  if (Array.prototype.every.call(imgs, function (im) { return im.complete; })) layout(); else window.addEventListener('load', layout);
  if (window.ResizeObserver) { var last = 0; new ResizeObserver(function () { var w = stage.clientWidth; if (w !== last) { last = w; layout(); } }).observe(stage); }
});
</script>"""


def assets():
    """The style and script, once per page, after every render() on it."""
    return STYLE + SCRIPT


def sheet(walkthroughs, out_path, margin=18):
    """A page with every step's box drawn on its picture, one cell each, to check by eye that each box sits on its field.
    walkthroughs: [(title, images, steps)]. Images are linked by path relative to out_path, so serve the folder to view it."""
    cells = []
    base = os.path.dirname(os.path.abspath(out_path))
    for title, images, steps in walkthroughs:
        for n, s in enumerate(steps, start=1):
            boxes = [s["box"]] + list(s.get("more", []))
            x0, y0 = min(r[0] for r in boxes) - margin, min(r[1] for r in boxes) - margin
            x1, y1 = max(r[0] + r[2] for r in boxes) + margin, max(r[1] + r[3] for r in boxes) + margin
            src = os.path.relpath(os.path.abspath(images[s["img"]]), base)
            outlines = "".join(f'<div class="o" style="left:{r[0] - 4 - x0}px;top:{r[1] - 4 - y0}px;width:{r[2] + 8}px;height:{r[3] + 8}px"></div>' for r in boxes)
            cells.append(f'<div class="c"><div class="t">{html.escape(title)} {n}: {html.escape(s["name"])}</div>'
                         f'<div class="v" style="width:{x1 - x0}px;height:{y1 - y0}px"><img src="{html.escape(src)}" style="left:{-x0}px;top:{-y0}px">{outlines}</div></div>')
    style = ('<style>body{font:12px system-ui;margin:10px;background:#fff} .c{display:inline-block;vertical-align:top;margin:6px;max-width:1000px}'
             ' .t{font-weight:600;margin-bottom:2px} .v{position:relative;overflow:hidden;border:1px solid #ccc;max-width:980px}'
             ' .v img{position:absolute;max-width:none} .o{position:absolute;border:2px solid #e0007a;border-radius:6px}</style>')
    with open(out_path, "w") as f:
        f.write('<meta charset="utf-8">' + style + "".join(cells))
    return len(cells)


def _load(spec_path):
    with open(spec_path) as f:
        spec = json.load(f)
    here = os.path.dirname(os.path.abspath(spec_path))
    items = spec.get("walkthroughs", [spec])
    return [(w["title"], [os.path.join(here, p) for p in w["images"]], w["steps"]) for w in items]


if __name__ == "__main__":
    if sys.argv[1] == "--sheet":
        print(f"wrote {sys.argv[3]} with {sheet(_load(sys.argv[2]), sys.argv[3])} boxes")
    else:
        walkthroughs = _load(sys.argv[1])
        body = "".join(f"<h2>{html.escape(t)}</h2>" + render(t, imgs, steps) for t, imgs, steps in walkthroughs)
        head = '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        with open(sys.argv[2], "w") as f:
            f.write(f'{head}<title>{html.escape(walkthroughs[0][0])}</title></head><body style="max-width: 1000px; margin: 24px auto; padding: 0 16px; font-family: system-ui">{body}{assets()}</body></html>')
        print(f"wrote {sys.argv[2]}")
