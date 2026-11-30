"""
Code bubbles: walks a reader through code one move at a time. Each move lights a line, outlines the tokens it is about,
and shows a speech bubble pointing at them. An optional panel beside the code fills in as the moves happen.

From Python:
    from bubbles import render, assets
    page_html = assets() + render(code, steps, title="How it works")

From the command line, for a standalone page:
    python3 bubbles.py spec.json out.html
where spec.json is {"title": ..., "code": ..., "steps": [...], "panel": "<optional html>"}.
"""
import html
import json
import re
import sys

_TOKEN = re.compile(
    r'(?P<com>//[^\n]*|#[^\n]*|/\*.*?\*/)|(?P<str>"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')|(?P<num>\b\d[\d_.,]*\b)|(?P<word>[A-Za-z_][A-Za-z0-9_]*)|(?P<other>.)',
    re.S,
)
_KEYWORDS = set("""val var fun return if else when for while in is as by class object interface data sealed enum private internal
public protected override operator infix import package true false null this const let function def lambda async await new
typeof extends implements type from export default try catch finally throw yield""".split())


def highlight(line):
    """A small highlighter for most C-like languages and Python: keywords, strings, numbers, comments, calls and types."""
    out = []
    for m in _TOKEN.finditer(line):
        text = html.escape(m.group(), quote=False)
        kind = m.lastgroup
        if kind == "word":
            word, after = m.group(), line[m.end():m.end() + 1]
            kind = "kw" if word in _KEYWORDS else "fn" if after == "(" else "ty" if word[:1].isupper() else None
        elif kind == "other":
            kind = None
        out.append(f'<span class="bb-{kind}">{text}</span>' if kind else text)
    return "".join(out)


def _mark(line, tokens, light):
    """`line` highlighted, with each (text, step) token wrapped so a bubble can point at it."""
    out, at = [], 0
    for text, step in sorted(tokens, key=lambda t: line.index(t[0], 0)):
        i = line.index(text, at)
        out.append(light(line[at:i]))
        out.append(f'<span class="bb-tok" data-step="{step}">{light(text)}</span>')
        at = i + len(text)
    out.append(light(line[at:]))
    return "".join(out)


def render(code, steps, *, title, hint="Use Next, or the arrow keys.", panel="", light=None, pre_class="bb-code"):
    """
    code: the code as plain text. Cut it from the real file rather than retyping it.
    steps: one dict per move, in order: {"name": "Read", "line": "val total", "tokens": ["calc"], "text": "<b>calc</b> adds…"}.
        line is the start of the line the move is about (its first match, ignoring indent) or its index.
        tokens are bits of that line to outline, each matched once. text is the bubble, as HTML.
        Optional: tone is "good" or "bad", which colours the move, and tag is a short label shown at the start of its bubble, such as "For".
    panel: optional HTML shown under the code. An element with data-show="n" appears from move n; data-hide="n" vanishes then.
    light: a function from one line of code to HTML, to reuse a page's own highlighter; defaults to highlight().
    pre_class: the code block's class, such as a page's own "code", so its colours apply.
    """
    light = light or highlight
    lines = code.split("\n")

    def line_of(step):
        if isinstance(step["line"], int):
            return step["line"]
        return next(i for i, line in enumerate(lines) if line.strip().startswith(step["line"]))

    marks = {}
    for n, step in enumerate(steps, start=1):
        for token in step.get("tokens", []):
            marks.setdefault(line_of(step), []).append((token, n))
    body = "".join(f'<span class="bb-line">{_mark(line, marks.get(i, []), light) if line else " "}</span>' for i, line in enumerate(lines))
    moves = json.dumps([{"line": line_of(step), "text": step["text"], "tone": step.get("tone"), "tag": step.get("tag")} for step in steps])
    dots = "".join(f'<button type="button" class="bb-dot{" " + step["tone"] if step.get("tone") else ""}" data-to="{n}"><span>{n + 1}</span>{html.escape(step["name"])}</button>'
                   for n, step in enumerate(steps))
    return f'''<div class="bb" tabindex="0" data-steps='{html.escape(moves, quote=True)}' aria-label="{html.escape(title, quote=True)}">
<div class="bb-head"><div><div class="bb-title">{html.escape(title)}</div><div class="bb-hint">{html.escape(hint)}</div></div><div class="bb-dots">{dots}</div><button type="button" class="bb-btn bb-toggle" aria-pressed="false">Hide bubbles</button></div>
<pre class="{pre_class} bb-pre">{body}<span class="bb-bubble" role="status" aria-live="polite"></span></pre>
{f'<div class="bb-panel">{panel}</div>' if panel else ""}
<div class="bb-nav"><button type="button" class="bb-btn" data-move="-1">← Back</button><span class="bb-count"></span><button type="button" class="bb-btn primary" data-move="1">Next →</button></div>
</div>'''


STYLE = """<style>
.bb { --bb-accent: var(--accent, #0F6E5C); --bb-accent-soft: var(--accent-soft, rgba(15, 110, 92, .13)); --bb-surface: var(--surface, #FFFFFF);
  --bb-sunken: var(--sunken, #F4F6F8); --bb-ink: var(--ink, #1B2530); --bb-ink-2: var(--ink-2, #5B6B7D); --bb-line: var(--line, #DDE4EC);
  --bb-mono: var(--mono, ui-monospace, SFMono-Regular, Menlo, monospace); --bb-font: var(--font, system-ui, -apple-system, sans-serif);
  box-sizing: border-box; max-width: 100%; margin: 14px 0 6px; padding: 14px 16px 12px; border: 1px solid var(--bb-line); border-radius: 14px;
  background: var(--bb-surface); color: var(--bb-ink); font-family: var(--bb-font); outline: none; }
@media (prefers-color-scheme: dark) {
  .bb { --bb-accent: var(--accent, #4FB89F); --bb-accent-soft: var(--accent-soft, rgba(79, 184, 159, .16)); --bb-surface: var(--surface, #161B22);
    --bb-sunken: var(--sunken, #0F1318); --bb-ink: var(--ink, #E4EAF1); --bb-ink-2: var(--ink-2, #9CAABA); --bb-line: var(--line, #2B343F); }
}
.bb { --bb-bad: var(--bad, #B4471F); --bb-bad-soft: color-mix(in srgb, var(--bb-bad) 14%, transparent); }
@media (prefers-color-scheme: dark) { .bb { --bb-bad: var(--bad, #F0896B); } }
.bb:focus-visible { box-shadow: 0 0 0 3px var(--bb-accent-soft); }
.bb-head { display: flex; flex-wrap: wrap; gap: 10px 16px; align-items: flex-end; justify-content: space-between; margin-bottom: 10px; }
.bb-title { font-weight: 700; }
.bb-hint { font-size: 12.5px; color: var(--bb-ink-2); }
.bb-dots { display: flex; flex-wrap: wrap; gap: 6px; }
.bb-dot { display: inline-flex; align-items: center; gap: 6px; border: 1px solid var(--bb-line); background: var(--bb-sunken); color: var(--bb-ink-2);
  border-radius: 999px; padding: 3px 10px 3px 4px; font: 600 12px var(--bb-font); cursor: pointer; }
.bb-dot span { display: inline-grid; place-items: center; width: 18px; height: 18px; border-radius: 50%; background: var(--bb-surface); font-size: 11px; }
.bb-dot.done { color: var(--bb-ink); }
.bb-dot.on { background: var(--bb-accent); border-color: var(--bb-accent); color: #FFFFFF; }
.bb-dot.on span { color: var(--bb-accent); }
.bb-dot.good span { box-shadow: inset 0 0 0 1.5px var(--bb-accent); }
.bb-dot.bad span { box-shadow: inset 0 0 0 1.5px var(--bb-bad); }
.bb-dot.bad.on { background: var(--bb-bad); border-color: var(--bb-bad); }
.bb-dot.bad.on span { color: var(--bb-bad); }
.bb-tag { display: inline-block; margin-right: 6px; padding: 0 7px; border-radius: 999px; background: var(--bb-accent-soft); color: var(--bb-accent);
  font: 700 10.5px/1.7 var(--bb-font); letter-spacing: .06em; text-transform: uppercase; vertical-align: 1px; }
.bb.tone-bad .bb-line.on { background: var(--bb-bad-soft); }
.bb.tone-bad .bb-tok.on { box-shadow: 0 0 0 2px var(--bb-bad); animation: none; }
.bb.tone-bad .bb-bubble { border-color: var(--bb-bad); }
.bb.tone-bad .bb-bubble::before { border-left-color: var(--bb-bad); border-top-color: var(--bb-bad); }
.bb.tone-bad .bb-tag { background: var(--bb-bad-soft); color: var(--bb-bad); }
.bb-pre { position: relative; margin: 0; overflow-x: auto; width: 0; min-width: 100%; box-sizing: border-box; }
pre.bb-code { padding: 12px 14px; border-radius: 10px; background: var(--bb-sunken); font: 12.5px/1.6 var(--bb-mono); color: var(--bb-ink); }
.bb-code .bb-kw { color: #CF222E; font-weight: 600; } .bb-code .bb-str { color: #0A3069; } .bb-code .bb-com { color: #57606A; font-style: italic; }
.bb-code .bb-num { color: #0550AE; } .bb-code .bb-fn { color: #6F42C1; } .bb-code .bb-ty { color: #953800; }
@media (prefers-color-scheme: dark) {
  .bb-code .bb-kw { color: #FF7B72; } .bb-code .bb-str { color: #A5D6FF; } .bb-code .bb-com { color: #8B949E; }
  .bb-code .bb-num { color: #79C0FF; } .bb-code .bb-fn { color: #D2A8FF; } .bb-code .bb-ty { color: #FFA657; }
}
.bb-line { display: block; padding: 0 8px; margin: 0 -8px; border-radius: 6px; transition: background .25s; }
.bb-line.on { background: var(--bb-accent-soft); }
.bb-tok { border-radius: 4px; transition: box-shadow .2s; }
.bb-tok.on { box-shadow: 0 0 0 2px var(--bb-accent); animation: bb-pulse 1.4s ease-out 1; }
@keyframes bb-pulse { 0% { box-shadow: 0 0 0 6px var(--bb-accent-soft); } 100% { box-shadow: 0 0 0 2px var(--bb-accent); } }
.bb-bubble { position: sticky; left: 0; display: block; white-space: normal; max-width: min(460px, 100%); margin: 8px 0 10px; padding: 10px 13px;
  border: 1.5px solid var(--bb-accent); border-radius: 14px; background: var(--bb-surface); color: var(--bb-ink); font: 13.5px/1.5 var(--bb-font);
  box-shadow: 0 8px 22px rgba(15, 30, 50, .14); }
.bb-bubble::before { content: ""; position: absolute; top: -7px; left: var(--arrow, 22px); width: 12px; height: 12px; background: var(--bb-surface);
  border-left: 1.5px solid var(--bb-accent); border-top: 1.5px solid var(--bb-accent); transform: rotate(45deg); }
.bb-bubble code { font: 12.5px var(--bb-mono); }
.bb-bubble.pop { animation: bb-pop .28s ease-out; }
@keyframes bb-pop { from { opacity: 0; transform: translateY(-4px) scale(.98); } to { opacity: 1; transform: none; } }
.bb-panel .new { animation: bb-new .9s ease-out; }
@keyframes bb-new { from { background: var(--bb-accent-soft); } to { background: transparent; } }
.bb [hidden] { display: none !important; }
.bb-nav { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: 10px; }
.bb-count { font-size: 12.5px; color: var(--bb-ink-2); }
.bb-btn { border: 1px solid var(--bb-line); background: var(--bb-surface); color: var(--bb-ink); border-radius: 8px; padding: 6px 12px; font: 600 13px var(--bb-font); cursor: pointer; }
.bb-btn.primary { background: var(--bb-accent); border-color: var(--bb-accent); color: #FFFFFF; }
.bb-btn:disabled { opacity: .45; cursor: default; }
.bb-toggle { padding: 4px 10px; font-size: 12px; }
.bb.plain .bb-bubble, .bb.plain .bb-dots, .bb.plain .bb-hint, .bb.plain .bb-nav, .bb.plain .bb-panel { display: none; }
.bb.plain .bb-line.on { background: none; }
.bb.plain .bb-tok.on { box-shadow: none; animation: none; }
@media (prefers-reduced-motion: reduce) { .bb *, .bb *::before { animation: none !important; transition: none !important; } }
</style>"""

SCRIPT = """<script>
function bbPlain(on) {
  document.querySelectorAll('.bb').forEach(function (bb) {
    bb.classList.toggle('plain', on);
    var toggle = bb.querySelector('.bb-toggle');
    toggle.textContent = on ? 'Show bubbles' : 'Hide bubbles';
    toggle.setAttribute('aria-pressed', on ? 'true' : 'false');
    if (!on && bb.bbShow) bb.bbShow();
  });
  try { localStorage.setItem('bb-plain', on ? '1' : ''); } catch (e) {}
}
document.querySelectorAll('.bb').forEach(function (bb) {
  var steps = JSON.parse(bb.dataset.steps), at = 0;
  var lines = bb.querySelectorAll('.bb-line'), bubble = bb.querySelector('.bb-bubble'), pre = bb.querySelector('.bb-pre');
  function show(n) {
    at = Math.max(0, Math.min(steps.length - 1, n));
    var step = steps[at], shown = at + 1;
    lines.forEach(function (line, i) { line.classList.toggle('on', i === step.line); });
    bb.querySelectorAll('.bb-tok').forEach(function (tok) { tok.classList.toggle('on', +tok.dataset.step === shown); });
    lines[step.line].after(bubble);
    bb.classList.toggle('tone-bad', step.tone === 'bad');
    bubble.innerHTML = (step.tag ? '<span class="bb-tag">' + step.tag + '</span>' : '') + step.text;
    bubble.classList.remove('pop'); void bubble.offsetWidth; bubble.classList.add('pop');
    var tok = bb.querySelector('.bb-tok.on');
    var arrow = tok ? tok.offsetLeft - pre.scrollLeft - bubble.offsetLeft + tok.offsetWidth / 2 - 7 : 22;
    bubble.style.setProperty('--arrow', Math.max(14, Math.min(arrow, bubble.offsetWidth - 26)) + 'px');
    bb.querySelectorAll('.bb-panel [data-show], .bb-panel [data-hide]').forEach(function (el) {
      var from = +(el.dataset.show || 0), until = el.dataset.hide ? +el.dataset.hide : Infinity;
      el.hidden = shown < from || shown >= until;
      el.classList.toggle('new', shown === from);
    });
    bb.querySelectorAll('.bb-dot').forEach(function (dot, i) { dot.classList.toggle('on', i === at); dot.classList.toggle('done', i < at); });
    bb.querySelector('.bb-count').textContent = 'Step ' + shown + ' of ' + steps.length;
    bb.querySelector('[data-move="-1"]').disabled = at === 0;
    bb.querySelector('[data-move="1"]').textContent = at === steps.length - 1 ? 'Start again ↺' : 'Next →';
  }
  bb.bbShow = function () { show(at); };
  bb.addEventListener('click', function (e) {
    if (e.target.closest('.bb-toggle')) { bbPlain(!bb.classList.contains('plain')); return; }
    var move = e.target.closest('[data-move]'), dot = e.target.closest('[data-to]');
    if (move) show(+move.dataset.move === 1 && at === steps.length - 1 ? 0 : at + +move.dataset.move);
    if (dot) show(+dot.dataset.to);
  });
  bb.addEventListener('keydown', function (e) {
    if (bb.classList.contains('plain')) return;
    if (e.key === 'ArrowRight') { show(at + 1); e.preventDefault(); }
    if (e.key === 'ArrowLeft') { show(at - 1); e.preventDefault(); }
  });
  show(0);
});
try { if (localStorage.getItem('bb-plain') === '1') bbPlain(true); } catch (e) {}
</script>"""


def assets():
    """The style and script, once per page, after every render() on it."""
    return STYLE + SCRIPT


if __name__ == "__main__":
    spec = json.load(open(sys.argv[1]))
    page = render(spec["code"], spec["steps"], title=spec["title"], panel=spec.get("panel", ""))
    head = '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
    open(sys.argv[2], "w").write(f"{head}<title>{html.escape(spec['title'])}</title></head><body style=\"max-width: 860px; margin: 24px auto; padding: 0 16px\">{page}{assets()}</body></html>")
    print(f"wrote {sys.argv[2]}")
