#!/usr/bin/env python3
"""Builds the walk-me page for a pull request.

    tour.py hunks <pr>                       list the diff's hunks and declarations, to plan chapters from
    tour.py history <pr> [path ...]          the last year of merged work on the PR's files, and who knows them
    tour.py build <pr> <plan.json> <out.html>
    tour.py review <pr> <review.json> <out.html>   review-it's review on a page of its own

Run inside a checkout of the repository. Needs `gh`; fetches the PR's base and head commits if missing.
The plan format is in plan.md beside this file.
"""
import base64
import functools
import hashlib
import html
import json
import math
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
REVIEW_SIZE = 150
REVIEW_LIMIT = 165
READ_LINES_PER_MINUTE = 15
SKIM_LINES_PER_MINUTE = 60
MAX_IMAGE_BYTES = 2_000_000
LOCKFILES = {"pnpm-lock.yaml", "package-lock.json", "yarn.lock", "gradle.lockfile", "poetry.lock", "Cargo.lock"}
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
LANGUAGES = {
    ".kt": "kotlin", ".kts": "kotlin", ".java": "java", ".ts": "typescript", ".tsx": "typescript",
    ".js": "javascript", ".jsx": "javascript", ".md": "markdown", ".sql": "sql", ".yml": "yaml", ".yaml": "yaml",
    ".json": "json", ".py": "python", ".sh": "bash", ".css": "css", ".scss": "scss", ".html": "xml", ".xml": "xml",
}
KINDS = {"shape": "Shape", "logic": "Logic", "wiring": "Wiring", "ui": "Screen", "tests": "Tests", "docs": "Docs"}
SKIM_BY_DEFAULT = {"wiring", "docs"}
LEVELS = {"basics": "The basics", "today": "Before this PR", "new": "What's new"}
WORD_LIMITS = {"pitch": 15, "example": 15, "says": 12, "what": 15, "text": 15, "look": 10, "history": 10,
               "impact": 12, "q": 15, "a": 20, "caption": 15, "does": 12, "words": 25}
KEY_LINES_AROUND = 2
QUOTE_LINES = 6
CONCERN_STATUSES = {"unproven": "Unproven", "proved": "Proved", "dropped": "Dropped"}
LENS_NAMES = {"what-breaks": "What breaks", "design": "Design"}
DIGEST_LIMITS = {"what": 20, "fix": 10}
LESSON_LIMITS = {"pitch": 15, "steps": 15, "says": 12, "example": 15}
# A Real example button links only to a host listed in link_hosts.txt beside this script, so a link planted in the change under review cannot reach the page
HOSTS_FILE = Path(__file__).with_name("link_hosts.txt")
ADMIN_HOSTS = tuple(HOSTS_FILE.read_text().split()) if HOSTS_FILE.exists() else ()
# The code the Explain panel can read, embedded in the page: enough for the change and its neighbours, not the repo
CODE_LIMIT = 1_500_000
CODE_FILE_LIMIT = 400_000
CODE_NAME = re.compile(r"[\w./-]+\.(?:" + "|".join(ext[1:] for ext in LANGUAGES) + r")\b")
IMPORT_LINE = re.compile(r"^\s*(import|package)\b")
FOLD_AT = 3
HIDDEN_CHARS = re.compile("[­؜᠎​-‏ -‮⁠-⁤⁦-⁩﻿\U000e0000-\U000e007f]")
SVG_NS = "http://www.w3.org/2000/svg"
SVG_TAGS = {"svg", "g", "defs", "marker", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text",
            "tspan", "title", "desc", "use", "linearGradient", "radialGradient", "stop", "clipPath"}
SVG_ATTRIBUTES = {
    "viewBox", "role", "aria-label", "class", "id", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry",
    "width", "height", "d", "points", "transform", "fill", "stroke", "stroke-width", "stroke-dasharray",
    "stroke-linecap", "stroke-linejoin", "opacity", "fill-opacity", "stroke-opacity", "text-anchor",
    "dominant-baseline", "font-size", "font-weight", "letter-spacing", "marker-start", "marker-mid", "marker-end",
    "refX", "refY", "markerWidth", "markerHeight", "markerUnits", "orient", "offset", "stop-color", "stop-opacity",
    "gradientUnits", "preserveAspectRatio", "dx", "dy", "href", "clip-path",
}
DECLARATION = re.compile(
    r"^(\s{0,4})(?:(?:private|internal|public|protected|override|suspend|inline|data|sealed|abstract|open|enum|"
    r"static|final|export|default|async|value)\s+)*(fun|class|interface|object|function|type|record)\s+\S"
    r"|^(?:export\s+)?const\s+\w+\s*=\s*(?:\(|async|function|<)"
)


@dataclass
class Line:
    sign: str
    old: int | None
    new: int | None
    text: str
    pos: int = 0

    @property
    def changed(self):
        return self.sign != " "


@dataclass
class Hunk:
    number: int
    context: str
    lines: list = field(default_factory=list)


@dataclass
class File:
    path: str
    old_path: str
    status: str = "modified"
    binary: bool = False
    hunks: list = field(default_factory=list)

    @property
    def adds(self):
        return sum(1 for h in self.hunks for l in h.lines if l.sign == "+")

    @property
    def dels(self):
        return sum(1 for h in self.hunks for l in h.lines if l.sign == "-")

    @property
    def is_image(self):
        return Path(self.path).suffix.lower() in IMAGE_TYPES

    @property
    def counted(self):
        return Path(self.path).name not in LOCKFILES and not self.is_image

    @property
    def language(self):
        return LANGUAGES.get(Path(self.path).suffix.lower(), "plaintext")


class PlanError(Exception):
    pass


def run(*args, binary=False):
    result = subprocess.run(args, capture_output=True, text=not binary,
                            encoding=None if binary else "utf-8", errors=None if binary else "replace")
    if result.returncode != 0:
        raise SystemExit(f"{' '.join(args)} failed:\n{result.stderr}")
    return result.stdout


def has_commit(oid):
    return subprocess.run(["git", "cat-file", "-e", f"{oid}^{{commit}}"], capture_output=True).returncode == 0


def pr_meta(pr):
    meta = json.loads(run("gh", "pr", "view", str(pr), "--json",
                          "number,title,url,author,baseRefName,headRefName,baseRefOid,headRefOid"))
    meta["repo"] = "/".join(meta["url"].split("/")[3:5])
    if not has_commit(meta["baseRefOid"]):
        run("git", "fetch", "--quiet", "origin", meta["baseRefName"])
    if not has_commit(meta["headRefOid"]):
        run("git", "fetch", "--quiet", "origin", f"pull/{meta['number']}/head")
    for oid in (meta["baseRefOid"], meta["headRefOid"]):
        if not has_commit(oid):
            raise SystemExit(f"Commit {oid} is missing after fetching; fetch the PR's branches and retry.")
    meta["mergeBase"] = run("git", "merge-base", meta["baseRefOid"], meta["headRefOid"]).strip()
    meta["stackBelow"] = open_prs("--head", meta["baseRefName"]) if meta["baseRefName"] not in ("master", "main") else []
    meta["stackAbove"] = open_prs("--base", meta["headRefName"])
    return meta


def open_prs(flag, branch):
    return json.loads(run("gh", "pr", "list", flag, branch, "--state", "open", "--json", "number,title"))


STATUSES = {"A": "added", "D": "deleted", "R": "renamed", "C": "renamed"}


def parse_diff(text, entries):
    """`entries` are (status, old path, new path) per file, in diff order. Headers quote odd paths, so they are not parsed."""
    files, current, hunk = [], None, None
    pending = iter(entries)
    old_no = new_no = 0
    for raw in text.split("\n"):
        if raw.startswith("diff --git "):
            status, old_path, path = next(pending, (None, None, None))
            if path is None or (not raw.startswith('diff --git "') and not raw.endswith(" b/" + path)):
                raise SystemExit(f"The diff and its file list disagree at: {raw}")
            current = File(path=path, old_path=old_path, status=STATUSES.get(status, "modified"))
            files.append(current)
            hunk = None
            continue
        if current is None:
            continue
        if raw.startswith("@@"):
            match = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@ ?(.*)", raw)
            old_no, new_no = int(match.group(1)), int(match.group(2))
            hunk = Hunk(number=len(current.hunks) + 1, context=match.group(3).strip())
            current.hunks.append(hunk)
            continue
        if hunk is None:
            if raw.startswith("Binary files") or raw.startswith("GIT binary patch"):
                current.binary = True
            continue
        if raw.startswith("+"):
            hunk.lines.append(Line("+", None, new_no, raw[1:]))
            new_no += 1
        elif raw.startswith("-"):
            hunk.lines.append(Line("-", old_no, None, raw[1:]))
            old_no += 1
        elif raw.startswith(" "):
            hunk.lines.append(Line(" ", old_no, new_no, raw[1:]))
            old_no += 1
            new_no += 1
    for f in files:
        place_lines(f)
    return files


def place_lines(f):
    """Gives every line a position on the new file, so a range of new line numbers also selects the deletions in it."""
    for hunk in f.hunks:
        if f.status == "deleted":
            for line in hunk.lines:
                line.pos = line.old
            continue
        last_new = None
        for line in hunk.lines:
            if line.new is not None:
                last_new = line.new
            line.pos = line.new
        following = None
        for line in reversed(hunk.lines):
            if line.new is not None:
                following = line.new
            elif following is not None:
                line.pos = following
            else:
                line.pos = (last_new or 0) + 1


def load_diff(meta):
    commits = (meta["mergeBase"], meta["headRefOid"])
    names = run("git", "diff", "--name-status", "-z", "--find-renames", *commits).split("\0")
    entries, i = [], 0
    while i < len(names) and names[i]:
        if names[i][0] in "RC":
            entries.append((names[i][0], names[i + 1], names[i + 2]))
            i += 3
        else:
            entries.append((names[i][0], names[i + 1], names[i + 1]))
            i += 2
    text = run("git", "diff", "--no-color", "--no-ext-diff", "--find-renames", "-U3", *commits)
    files = parse_diff(text, entries)
    if len(files) != len(entries):
        raise SystemExit(f"The diff has {len(files)} files but its file list {len(entries)}")
    return files


def find_file(files, path):
    exact = [f for f in files if f.path == path]
    if exact:
        return exact[0]
    matches = [f for f in files if f.path.endswith("/" + path)]
    if len(matches) == 1:
        return matches[0]
    raise PlanError(f"'{path}' matches {len(matches)} changed files" + (": " + ", ".join(f.path for f in matches) if matches else ""))


def parse_ranges(text):
    ranges = []
    for part in text.split(","):
        start, _, end = part.partition("-")
        ranges.append((int(start), int(end or start)))
    return ranges


def select(files, spec):
    """Turns one entry of a chapter's `files` into (file, hunk, lines) segments."""
    match = re.match(r"^(?P<path>[^#:]+?)(?:#(?P<hunks>[\d,]+)|:(?P<ranges>[\d,\-]+))?$", spec.strip())
    if not match:
        raise PlanError(f"Cannot read file entry '{spec}'")
    f = find_file(files, match.group("path"))
    if f.binary or not f.hunks:
        return [(f, None, [])]
    if f.status == "deleted" and (match.group("hunks") or match.group("ranges")):
        raise PlanError(f"{f.path} is deleted: list it whole, in one chapter")
    if match.group("hunks"):
        numbers = [int(n) for n in match.group("hunks").split(",")]
        missing = [n for n in numbers if n > len(f.hunks) or n < 1]
        if missing:
            raise PlanError(f"{f.path} has {len(f.hunks)} hunks, not #{missing[0]}")
        return [(f, f.hunks[n - 1], f.hunks[n - 1].lines) for n in numbers]
    if match.group("ranges"):
        ranges = parse_ranges(match.group("ranges"))
        segments = []
        for hunk in f.hunks:
            lines = [l for l in hunk.lines if any(a <= l.pos <= b for a, b in ranges)]
            if any(l.changed for l in lines):
                segments.append((f, hunk, lines))
        if not segments:
            raise PlanError(f"'{spec}' selects no changed lines")
        return segments
    return [(f, hunk, hunk.lines) for hunk in f.hunks] or [(f, None, [])]


def line_count(segments):
    """Changed lines as /build-it's slicing counts them: a deleted file is one line, lockfiles and images none."""
    total, deleted_files = 0, set()
    for f, _, lines in segments:
        if not f.counted:
            continue
        if f.status == "deleted":
            deleted_files.add(f.path)
            continue
        total += sum(1 for l in lines if l.changed)
    return total + len(deleted_files)


def reading_lines(segments):
    """What a reader actually reads: changed lines less the imports, which the page folds away."""
    return line_count(segments) - sum(1 for f, _, lines in segments if f.counted and f.status != "deleted"
                                      for l in lines if l.changed and IMPORT_LINE.match(l.text))


def minutes(lines, skim, words=0):
    return max(1, math.ceil(lines / (SKIM_LINES_PER_MINUTE if skim else READ_LINES_PER_MINUTE) + words / 150))


def explanation_words(chapter):
    texts = [r.get("does", "") for r in chapter.get("runs", [])] + [s.get("words", "") for s in chapter.get("steps", [])]
    before = chapter.get("before") or {}
    return sum(len(t.split()) for t in texts + [before.get("words", ""), before.get("example", "")])


def anchor_of(files, at):
    """'path:42' is new line 42; 'path:-40' is old line 40, for a deletion."""
    path, _, number = at.rpartition(":")
    if not path or not re.fullmatch(r"-?\d+", number):
        raise PlanError(f"Cannot read line '{at}': use path:42, or path:-40 for a deleted line")
    f = find_file(files, path)
    return f, ("old", int(number[1:])) if number.startswith("-") else ("new", int(number))


def line_matches(line, key):
    side, number = key
    return (line.old if side == "old" else line.new) == number and (side == "old" or line.sign != "-")


def github_line(meta, path, line):
    digest = hashlib.sha256(path.encode()).hexdigest()
    side = f"R{line.new}" if line.new is not None else f"L{line.old}"
    return f"https://github.com/{meta['repo']}/pull/{meta['number']}/files#diff-{digest}{side}"


def github_file(meta, path):
    return f"https://github.com/{meta['repo']}/pull/{meta['number']}/files#diff-{hashlib.sha256(path.encode()).hexdigest()}"


def github_blob(meta, oid, path, number):
    return f"https://github.com/{meta['repo']}/blob/{oid}/{path}#L{number}"


@functools.lru_cache(maxsize=None)
def tree_paths(oid):
    return run("git", "ls-tree", "-r", "--name-only", oid).splitlines()


@functools.lru_cache(maxsize=None)
def file_lines(oid, path):
    return run("git", "show", f"{oid}:{path}").split("\n")


def code_ref(meta, files, at):
    """'path:42' or 'path:42-45' quotes the head commit; 'path:-40' or 'path:-40-41' quotes the base. The path may be
    any file in the repository, so an explanation can name a caller the PR leaves alone."""
    match = re.fullmatch(r"(?P<path>.+?):(?P<old>-)?(?P<a>\d+)(?:-(?P<b>\d+))?", at.strip())
    if not match:
        raise PlanError(f"Cannot read '{at}': use path:42, path:42-45, or path:-40 for the base")
    old = bool(match.group("old"))
    oid = meta["mergeBase"] if old else meta["headRefOid"]
    try:
        f = find_file(files, match.group("path"))
        path = f.old_path if old else f.path
    except PlanError:
        f = None
        found = [p for p in tree_paths(oid) if p == match.group("path") or p.endswith("/" + match.group("path"))]
        if len(found) != 1:
            raise PlanError(f"'{at}': the path matches {len(found)} files")
        path = found[0]
    a = int(match.group("a"))
    b = int(match.group("b") or a)
    lines = file_lines(oid, path)
    if not 1 <= a <= b <= len(lines):
        raise PlanError(f"'{at}': {path} has {len(lines)} lines")
    return {"file": f, "path": path, "oid": oid, "old": old, "start": a, "end": b, "lines": lines[a - 1:b]}


def esc(text):
    return html.escape(str(text), quote=True)


def inline(text):
    """Plain text with `code` and [links](https://… or #anchor) allowed."""
    out = esc(text)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    return re.sub(r"\[([^\]]+)\]\(((?:https://|#)[^)\s]+)\)",
                  lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', out)


def code_text(text):
    return HIDDEN_CHARS.sub(lambda m: f'<span class="hidden-char">⟨U+{ord(m.group(0)):04X}⟩</span>', esc(text))


def safe_href(href):
    if not re.match(r"^(https://|#)", href):
        raise PlanError(f"Link '{href}' must start with https:// or #")
    return esc(href)


def read_svg(plan_dir, name):
    """Parses the diagram and keeps it only if every element and attribute is on the allowlist, then writes it back out."""
    if Path(name).name != name:
        raise PlanError(f"Diagram '{name}' must be a file beside the plan")
    try:
        root = ET.fromstring((plan_dir / name).read_text())
    except ET.ParseError as error:
        raise PlanError(f"{name} is not well-formed SVG: {error}")
    for element in root.iter():
        namespace, _, tag = element.tag.rpartition("}")
        if namespace not in ("", "{" + SVG_NS) or tag not in SVG_TAGS or (element is root) != (tag == "svg"):
            raise PlanError(f"{name}: <{tag}> is not allowed")
        for attribute, value in element.attrib.items():
            local = attribute.rpartition("}")[2]
            if local not in SVG_ATTRIBUTES:
                raise PlanError(f"{name}: attribute '{local}' on <{tag}> is not allowed")
            if (local == "href" and not value.startswith("#")) or (
                    "url(" in value and not re.fullmatch(r"url\(#[\w-]+\)", value.strip())):
                raise PlanError(f"{name}: '{local}' on <{tag}> may only point inside the diagram")
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    return ET.tostring(root, encoding="unicode")


def figure(plan_dir, name, caption):
    return (f'<figure class="diagram"><div class="diagram-scroll">{read_svg(plan_dir, name)}</div>'
            f'<figcaption>{inline(caption or "")}</figcaption></figure>')


def image_data(oid, path):
    blob = run("git", "show", f"{oid}:{path}", binary=True)
    if len(blob) > MAX_IMAGE_BYTES:
        return None
    return f"data:{IMAGE_TYPES[Path(path).suffix.lower()]};base64,{base64.b64encode(blob).decode()}"


def render_image(meta, f):
    shots = []
    if f.status != "added":
        shots.append(("Before", image_data(meta["mergeBase"], f.old_path)))
    if f.status != "deleted":
        shots.append(("After", image_data(meta["headRefOid"], f.path)))
    cells = "".join(
        f'<div class="shot"><span class="shot-label">{label}</span>'
        + (f'<img src="{src}" alt="{esc(label)}: {esc(f.path)}" loading="lazy">' if src else '<p>Too large to embed.</p>')
        + "</div>" for label, src in shots)
    return (f'<figure class="shots"><div class="shot-row">{cells}</div>'
            f'<figcaption><a href="{github_file(meta, f.path)}">{esc(f.path)}</a></figcaption></figure>')


def split_path(path):
    head, _, name = path.rpartition("/")
    return (f'<span class="dir">{esc(head)}/</span>' if head else "") + f'<span class="name">{esc(name)}</span>'


def render_segment(meta, f, hunk, lines, notes, open_):
    if f.binary:
        if f.is_image:
            return render_image(meta, f)
        return f'<p class="binary">Binary file changed: <a href="{github_file(meta, f.path)}">{esc(f.path)}</a></p>'
    if not f.hunks:
        change = f"Moved from {esc(f.old_path)}, nothing else changed" if f.status == "renamed" else "Only its file mode changed"
        return f'<p class="binary">{change}: <a href="{github_file(meta, f.path)}">{esc(f.path)}</a></p>'
    numbers = [l.new if l.new is not None else l.old for l in lines]
    adds, dels = sum(l.sign == "+" for l in lines), sum(l.sign == "-" for l in lines)
    span = f"lines {min(numbers)}–{max(numbers)}" if numbers else ""
    status = {"added": "new file", "deleted": "deleted file", "renamed": f"renamed from {esc(f.old_path)}"}.get(f.status, "")
    where = f' · <span class="ctx">{esc(hunk.context)}</span>' if hunk and hunk.context else ""
    rows = []
    folds = import_runs(lines)
    for i, line in enumerate(lines):
        fold = folds.get(i)
        if fold and fold[0] == i:
            rows.append(f'<tr class="fold"><td colspan="3"><button type="button" data-fold="{fold[2]}">'
                        f'Show {fold[1] - fold[0] + 1} import lines</button></td></tr>')
        sign_class = {"+": "add", "-": "del", " ": "ctx"}[line.sign]
        number = line.new if line.new is not None else line.old
        hidden = f' hidden data-fold-of="{fold[2]}"' if fold else ""
        rows.append(f'<tr class="{sign_class}"{hidden}><td class="no"><a href="{github_line(meta, f.path, line)}">{number}</a></td>'
                    f'<td class="sg">{esc(line.sign.strip())}</td><td class="src">{code_text(line.text)}</td></tr>')
        rows.extend(notes.get(id(line), []))
    no_highlight = " data-nohl" if any(HIDDEN_CHARS.search(l.text) for l in lines) else ""
    return (f'<details class="seg"{" open" if open_ else ""}><summary>'
            f'<span class="seg-path">{split_path(f.path)}</span>'
            f'<span class="seg-meta">{" · ".join(filter(None, [status, span]))}{where} · '
            f'<span class="plus">+{adds}</span> <span class="minus">−{dels}</span>'
            f' · <a href="{github_file(meta, f.path)}">GitHub</a></span></summary>'
            f'<div class="code-wrap"><table class="code" data-lang="{f.language}"{no_highlight}>{"".join(rows)}</table></div></details>')


def import_runs(lines):
    """Index of each line inside a run of imports long enough to fold, mapped to (first, last, fold id)."""
    runs, start = {}, None
    for i, line in enumerate(lines + [Line(" ", None, None, "end")]):
        is_import = i < len(lines) and (IMPORT_LINE.match(line.text) or (start is not None and not line.text.strip()))
        if is_import and start is None:
            start = i
        elif not is_import and start is not None:
            end = i - 1
            while end > start and not lines[end].text.strip():
                end -= 1
            if end - start + 1 >= FOLD_AT:
                fold_id = f"fold-{id(lines[start])}"
                runs.update({j: (start, end, fold_id) for j in range(start, end + 1)})
            start = None
    return runs


def words_row(label, text):
    return f'<p class="words"><span class="words-label">{esc(label)}</span>{inline(text)}</p>'


def lens_key(name):
    return re.sub(r"[^a-z]+", "-", str(name).lower()).strip("-")


def lens_name(name):
    return LENS_NAMES.get(lens_key(name), str(name))


def note_row(text, kind):
    label = {"note": "Guide", "concern": "To settle"}[kind]
    return (f'<tr class="note {kind}"><td colspan="3"><div class="note-body"><span class="note-label">{label}</span>'
            f'{inline(text)}</div></td></tr>')


class Tour:
    def __init__(self, meta, files, plan, plan_dir, walk=True):
        self.meta, self.files, self.plan, self.plan_dir = meta, files, plan, plan_dir
        self.warnings = []
        self.chapters = []
        self.owner = {}
        self.claimed = set()
        self.keys = set()
        for number, chapter in enumerate(plan.get("chapters", []), start=1):
            self.add_chapter(number, chapter)
        if walk:
            self.place_leftovers()
        self.concerns = [self.anchor_concern(c) for c in plan.get("concerns", [])]
        self.review = self.load_review()
        self.review_notes = [n for n in (self.review_note(i, f) for i, f in enumerate(self.review.get("findings", []))) if n]
        self.check_words(plan, "plan")

    def check_words(self, node, where):
        """Long explanations are the failure this page exists to fix, so every limited field is counted."""
        if isinstance(node, dict):
            for key, value in node.items():
                label = f"{where}.{key}"
                if isinstance(value, str) and key in WORD_LIMITS and len(value.split()) > WORD_LIMITS[key]:
                    self.warnings.append(f"{label} is {len(value.split())} words, limit {WORD_LIMITS[key]}: cut it")
                elif key in ("look", "example") and isinstance(value, list):
                    for i, item in enumerate(value):
                        if len(item.split()) > WORD_LIMITS[key]:
                            self.warnings.append(f"{label}[{i}] is {len(item.split())} words, limit {WORD_LIMITS[key]}: cut it")
                elif key == "history" and isinstance(value, list):
                    for i, event in enumerate(value):
                        if len(event.get("what", "").split()) > WORD_LIMITS["history"]:
                            self.warnings.append(f"{label}[{i}].what is over {WORD_LIMITS['history']} words")
                elif key == "impact" and isinstance(value, list):
                    for i, item in enumerate(value):
                        if len(item.get("what", "").split()) > WORD_LIMITS["impact"]:
                            self.warnings.append(f"{label}[{i}].what is over {WORD_LIMITS['impact']} words")
                else:
                    self.check_words(value, label)
        elif isinstance(node, list):
            for i, item in enumerate(node):
                self.check_words(item, f"{where}[{i}]")

    def add_chapter(self, number, chapter):
        kind = chapter.get("kind", "logic")
        if kind not in KINDS:
            raise PlanError(f"Chapter {number}: kind must be one of {', '.join(KINDS)}")
        segments = [s for spec in chapter.get("files", []) for s in select(self.files, spec)]
        mine = []
        for f, hunk, lines in segments:
            if f.binary or not f.hunks:
                if f.path not in self.claimed:
                    self.claimed.add(f.path)
                    mine.append((f, hunk, []))
                continue
            fresh = []
            for line in lines:
                if line.changed and id(line) in self.owner:
                    continue
                if line.changed:
                    self.owner[id(line)] = number
                fresh.append(line)
            if any(l.changed for l in fresh):
                mine.append((f, hunk, fresh))
        skim = chapter.get("skim", kind in SKIM_BY_DEFAULT)
        lines = line_count(mine)
        key = re.sub(r"[^a-z0-9]+", "-", chapter.get("title", "").lower()).strip("-") or f"chapter-{number}"
        key = key if key not in self.keys else f"{key}-{number}"
        self.keys.add(key)
        self.chapters.append({**chapter, "n": number, "key": key, "kind": kind, "skim": skim, "segments": mine,
                              "lines": lines, "minutes": minutes(reading_lines(mine), skim, explanation_words(chapter))})

    def place_leftovers(self):
        leftovers = []
        for f in self.files:
            if (f.binary or not f.hunks) and f.path not in self.claimed:
                leftovers.append((f, None, []))
            for hunk in f.hunks:
                lines = [l for l in hunk.lines if not l.changed or id(l) not in self.owner]
                if any(l.changed for l in lines):
                    leftovers.append((f, hunk, [l for l in hunk.lines if id(l) not in self.owner]))
        if leftovers:
            lines = line_count(leftovers)
            self.warnings.append(f"{lines} changed lines are in no chapter; they went to a last chapter, 'Not yet placed'")
            number = len(self.chapters) + 1
            self.chapters.append({"n": number, "key": "not-yet-placed", "title": "Not yet placed", "kind": "logic", "skim": False,
                                  "what": "Changes the plan did not place in a chapter.", "segments": leftovers,
                                  "lines": lines, "minutes": minutes(reading_lines(leftovers), False)})

    def anchor_concern(self, concern):
        f, key = anchor_of(self.files, concern["at"])
        line = next((l for h in f.hunks for l in h.lines if line_matches(l, key)), None)
        if line is None:
            raise PlanError(f"Concern at {concern['at']} is not on a line in the diff")
        chapter = self.owner.get(id(line)) or next(
            (c["n"] for c in self.chapters for s in c["segments"] if any(l is line for l in s[2])), None)
        status = concern.get("status", "unproven")
        if status not in CONCERN_STATUSES:
            raise PlanError(f"Concern at {concern['at']}: status must be one of {', '.join(CONCERN_STATUSES)}")
        return {**concern, "line": line, "file": f, "chapter": chapter, "status": status}

    def load_review(self):
        """Review-it's review, saved beside the plan as JSON."""
        name = self.plan.get("review")
        if not name:
            return {}
        if Path(name).name != name:
            raise PlanError(f"Review '{name}' must be a file beside the plan")
        review = json.loads((self.plan_dir / name).read_text())
        for i, f in enumerate(review.get("findings", [])):
            for key, limit in DIGEST_LIMITS.items():
                if len(str(f.get(key, "")).split()) > limit:
                    self.warnings.append(f"review.findings[{i}].{key} is over {limit} words: shorten it")
        return review

    def review_note(self, index, finding):
        """A finding anchored on a changed line also shows under that line, in the chapter that holds it."""
        match = re.match(r"^(.+?):(-?\d+)", str(finding.get("at", "")).strip())
        if not match:
            return None
        try:
            concern = self.anchor_concern({"at": f"{match.group(1)}:{match.group(2)}", "text": f"{finding['tier']}: {finding['what']}",
                                           "status": finding.get("status", "unproven")})
        except PlanError:
            return None
        return {**concern, "index": index}

    def notes_for(self, chapter):
        notes, unplaced = {}, []
        shown = [l for _, _, lines in chapter["segments"] for l in lines]
        for note in chapter.get("notes", []):
            f, key = anchor_of(self.files, note["at"])
            line = next((l for s in chapter["segments"] if s[0] is f for l in s[2] if line_matches(l, key)), None)
            if line is None:
                self.warnings.append(f"Chapter {chapter['n']}: note at {note['at']} is not on a line this chapter shows")
                unplaced.append(note)
                continue
            notes.setdefault(id(line), []).append(note_row(note["text"], "note"))
        for concern in self.concerns + self.review_notes:
            if any(l is concern["line"] for l in shown) and concern["chapter"] == chapter["n"]:
                notes.setdefault(id(concern["line"]), []).append(note_row(concern["text"], "concern"))
        return notes, unplaced

    def total_lines(self):
        return line_count([(f, h, h.lines) for f in self.files for h in f.hunks] + [(f, None, []) for f in self.files if f.binary])

    def split(self):
        slices = []
        for number, part in enumerate(self.plan.get("split", []), start=1):
            if not all(type(n) is int for n in part.get("chapters", [])):
                raise PlanError(f"Split PR {number}: chapters must be chapter numbers")
            chapters = [c for c in self.chapters if c["n"] in part.get("chapters", [])]
            lines = sum(c["lines"] for c in chapters)
            if lines > REVIEW_LIMIT:
                self.warnings.append(f"Split PR {number} '{part['title']}' is {lines} lines, over {REVIEW_LIMIT}")
            slices.append({**part, "n": number, "lines": lines})
        return slices

    # Rendering

    def html(self):
        body = self.masthead() + '<div class="layout">' + self.rail() + "<main>" + self.intro() + self.catch_up() + \
            self.impact() + "".join(self.chapter(c) for c in self.chapters) + self.review_section() + self.concerns_section() + \
            self.split_section() + self.map() + self.more() + self.footer() + "</main></div>"
        return self.page(self.plan.get("title") or f"#{self.meta['number']} walkthrough", body)

    def review_html(self):
        body = (f'<header class="masthead">{self.heading()}</header>'
                f'<main>{self.lesson_section()}{self.review_section()}{self.footer()}</main>')
        return self.page(f"PR {self.meta['number']} review", body)

    def lesson_section(self):
        """The digest's lesson: what the change is and how it works, taught before the findings."""
        lesson = (self.review or {}).get("lesson")
        if not lesson:
            return ""
        for key in ("pitch",):
            if len(str(lesson.get(key, "")).split()) > LESSON_LIMITS[key]:
                self.warnings.append(f"lesson.{key} is over {LESSON_LIMITS[key]} words")
        for i, step in enumerate(lesson.get("steps", [])):
            if len(step.split()) > LESSON_LIMITS["steps"]:
                self.warnings.append(f"lesson.steps[{i}] is over {LESSON_LIMITS['steps']} words")
        for i, idea in enumerate(lesson.get("ideas", [])):
            for key in ("says", "example"):
                if len(str(idea.get(key, "")).split()) > LESSON_LIMITS[key]:
                    self.warnings.append(f"lesson.ideas[{i}].{key} is over {LESSON_LIMITS[key]} words")
        steps = "".join(f"<li>{inline(s)}</li>" for s in lesson.get("steps", []))
        before_after = "".join(
            f'<div class="ex-block"><p class="ex-title">{title}</p><p>{inline(part.get("what", ""))}</p>'
            + (f'<p class="concept-eg">{inline(part["example"])}</p>' if part.get("example") else "")
            + self.real_example(part.get("link"), f"lesson.{key}") + "</div>"
            for title, key, part in (("The problem", "problem", lesson.get("problem") or {}),
                                     ("The solution", "solution", lesson.get("solution") or {})))
        flow = "".join(f'<li>{inline(s.get("step", ""))} {self.code_link(s.get("at", ""))}</li>' for s in lesson.get("howItWorks", []))
        ideas = "".join(f'<article class="concept"><h4>{esc(i.get("name", ""))}</h4><p>{inline(i.get("says", ""))}</p>'
                        f'<p class="concept-eg">{inline(i.get("example", ""))}</p>'
                        + (f'<p class="concept-foot">In code: <code>{esc(i["code"])}</code></p>' if i.get("code") else "")
                        + self.real_example(i.get("link"), f"lesson.ideas[{n}]")
                        + '</article>' for n, i in enumerate(lesson.get("ideas", [])))
        return (f'<section id="start" class="intro tldr"><p class="tldr-label">TL;DR</p><p class="lede">{inline(lesson.get("pitch", ""))}</p>'
                + (f'<ol class="example">{steps}</ol>' if steps else "") + "</section>"
                + f'<section id="lesson" class="lesson"><h2>The problem and the fix</h2><div class="explain lesson-explain">{before_after}'
                + (f'<div class="ex-block"><p class="ex-title">How it works</p><ol class="runs">{flow}</ol></div>' if flow else "")
                + "</div>"
                + (f'<h3>The ideas</h3><div class="concepts">{ideas}</div>' if ideas else "") + "</section>")

    def real_example(self, link, where):
        """The Real example button beside Explain: one production record that shows the point, opened in admin."""
        if not link:
            return ""
        if not str(link).startswith(ADMIN_HOSTS):
            self.warnings.append(f"{where}.link is not an admin link, so it is left off: {link}")
            return ""
        return (f'<div class="card-actions"><a class="real-link" href="{esc(link)}" target="_blank" rel="noopener noreferrer">'
                f'Real example ↗</a></div>')

    def code_link(self, at):
        """A link to the line a step happens at, or the bare reference when it cannot be found."""
        try:
            ref = code_ref(self.meta, self.files, at)
        except (PlanError, SystemExit):
            return f'<code>{esc(at)}</code>' if at else ""
        return (f'<a class="code-link" href="{github_blob(self.meta, ref["oid"], ref["path"], ref["start"])}">'
                f'<code>{esc(ref["path"].rsplit("/", 1)[-1])}:{ref["start"]}</code></a>')

    def code_bundle(self):
        """The files at the head commit the Explain panel reads: the changed files, files the page names, then the
        source files beside the changed ones, until CODE_LIMIT."""
        oid = self.meta["headRefOid"]
        tree = tree_paths(oid)
        changed = [f.path for f in self.files if f.status != "deleted" and not f.binary and f.path.endswith(tuple(LANGUAGES))]
        named = []
        for name in dict.fromkeys(CODE_NAME.findall(json.dumps([self.plan, self.review]))):
            found = [t for t in tree if t == name or t.endswith("/" + name)]
            if len(found) <= 3:
                named += found
        folders = {path.rsplit("/", 1)[0] for path in changed if "/test/" not in path}
        beside = [t for t in tree if t.rsplit("/", 1)[0] in folders and t.endswith(tuple(LANGUAGES))]
        bundle, size = {}, 0
        for path in dict.fromkeys(changed + named + beside):
            text = "\n".join(file_lines(oid, path))
            if len(text) > CODE_FILE_LIMIT or size + len(text) > CODE_LIMIT:
                continue
            bundle[path] = text
            size += len(text)
        return bundle

    def page(self, title, body):
        template = (HERE / "tour.html").read_text()
        data = {"repo": self.meta["repo"], "pr": self.meta["number"], "head": self.meta["headRefOid"],
                "chapters": [{"key": c["key"], "minutes": c["minutes"]} for c in self.chapters], "code": self.code_bundle()}
        payload = json.dumps(data).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
        before, after = template.split("<!--BODY-->")
        return before.replace("<!--TITLE-->", esc(title)) + body + after.replace("/*DATA*/", payload)

    def heading(self):
        m = self.meta
        return (f'<p class="eyebrow"><a href="{esc(m["url"])}">{esc(m["repo"])} #{m["number"]}</a>'
                f' · {esc(m["author"]["login"])} · <span class="mono">{esc(m["headRefName"])} → {esc(m["baseRefName"])}</span></p>'
                f'<h1>{esc(m["title"])}</h1>')

    def masthead(self):
        m = self.meta
        total = self.total_lines()
        reviews = total / REVIEW_SIZE
        blocks = "".join(
            f'<i style="--fill:{max(0.0, min(1.0, reviews - i)):.2f}"></i>' for i in range(max(1, math.ceil(reviews))))
        stack = ""
        if m["stackBelow"] or m["stackAbove"]:
            items = [f'<a href="https://github.com/{m["repo"]}/pull/{p["number"]}">#{p["number"]}</a>' for p in m["stackBelow"]]
            items.append(f'<strong>#{m["number"]} (this)</strong>')
            items += [f'<a href="https://github.com/{m["repo"]}/pull/{p["number"]}">#{p["number"]}</a>' for p in m["stackAbove"]]
            stack = f'<p class="stackline">Stack, bottom first: {" → ".join(items)}</p>'
        return (f'<header class="masthead">{self.heading()}'
                f'<div class="size"><div class="blocks" aria-hidden="true">{blocks}</div>'
                f'<p><strong>{total} lines</strong>, about {max(1, round(reviews))} normal-size PRs in one · '
                f'{len(self.chapters)} chapters · ~{sum(c["minutes"] for c in self.chapters)} min</p></div>{stack}</header>')

    def rail(self):
        items = "".join(
            f'<li data-ch="{c["n"]}"><button class="stop" type="button" data-stop="{c["key"]}" aria-pressed="false" '
            f'aria-label="Chapter {c["n"]} read">{c["n"]}</button>'
            f'<a href="#ch{c["n"]}"><span class="rt">{esc(c["title"])}</span>'
            f'<span class="rm">~{c["minutes"]} min{" · skim" if c["skim"] else ""}</span></a></li>'
            for c in self.chapters)
        open_concerns = sum(1 for c in self.concerns if c["status"] == "unproven")
        return (f'<nav class="rail" aria-label="Reading order"><p class="rail-title">Reading order</p>'
                f'<div class="progress"><span id="progress-text">0 of {len(self.chapters)} read</span>'
                f'<div class="progress-bar"><i id="progress-fill"></i></div></div>'
                f'<div class="rail-links"><a href="#start">TL;DR</a>'
                + ('<a href="#catch-up">The ideas</a>' if self.plan.get("catch_up") else "")
                + ('<a href="#impact">Who it affects</a>' if self.plan.get("impact") else "")
                + f'</div><ol class="route">{items}</ol><div class="rail-links">'
                + (f'<a href="#review">Review ({len(self.review.get("findings", []))})</a>' if self.review else "")
                + (f'<a href="#concerns">Your flags ({open_concerns})</a>' if self.concerns else "")
                + ('<a href="#split">How it could be split</a>' if self.plan.get("split") else "")
                + '<a href="#more">More</a></div></nav>')

    def catch_up_minutes(self):
        words = len(json.dumps(self.plan.get("catch_up", {}).get("concepts", [])).split())
        return max(1, math.ceil(words / 150))

    def catch_up(self):
        catch = self.plan.get("catch_up")
        if not catch:
            return ""
        for c in catch.get("concepts", []):
            if c.get("level", "basics") not in LEVELS:
                self.warnings.append(f"Idea '{c['id']}' has level '{c.get('level')}'; use {', '.join(LEVELS)}")
        rungs = []
        for level, title in LEVELS.items():
            cards = "".join(self.concept_card(c) for c in catch.get("concepts", []) if c.get("level", "basics") == level)
            if cards:
                rungs.append(f'<li class="rung"><p class="rung-title">{title}</p><div class="concepts">{cards}</div></li>')
        picture = figure(self.plan_dir, catch["diagram"], catch.get("caption")) if catch.get("diagram") else ""
        lead = inline(catch.get("familiarity", ""))
        return (f'<section id="catch-up" class="catch-up"><details{"" if catch.get("familiar") else " open"}>'
                f'<summary><h2>The ideas</h2><span class="sub">~{self.catch_up_minutes()} min'
                f'{" · " + lead if lead else ""}</span></summary><ol class="ladder">{"".join(rungs)}</ol>{picture}'
                f'</details></section>')

    def more(self):
        catch = self.plan.get("catch_up", {})
        m = self.meta
        events = "".join(
            f'<li><time>{esc(e.get("date", ""))}</time><div><p class="ev-title">'
            + (f'<a href="https://github.com/{m["repo"]}/pull/{int(e["pr"])}">#{int(e["pr"])}</a> ' if e.get("pr") else "")
            + esc(e.get("title", "")) + (f' <span class="ev-by">{esc(e["by"])}</span>' if e.get("by") else "")
            + f'</p><p>{inline(e.get("what", ""))}</p></div></li>'
            for e in catch.get("history", []))
        docs = "".join(f'<li><a href="{safe_href(d["href"])}">{esc(d["title"])}</a>'
                       + (f' · {inline(d["why"])}' if d.get("why") else "") + "</li>" for d in catch.get("docs", []))
        people = "".join(f"<li>{inline(p)}</li>" for p in catch.get("people", []))
        body = ((f'<h3>What happened before</h3><ol class="timeline">{events}</ol>' if events else "")
                + (f'<h3>Who to ask</h3><ul class="docs">{people}</ul>' if people else "")
                + (f'<h3>Read more</h3><ul class="docs">{docs}</ul>' if docs else ""))
        if not body:
            return ""
        return f'<section id="more" class="folded"><details><summary><h2>More about the area</h2></summary>{body}</details></section>'

    def concept_card(self, c):
        return (f'<article class="concept" id="idea-{esc(c["id"])}"><h4>{esc(c["name"])}</h4><p>{inline(c["says"])}</p>'
                + (f'<p class="concept-eg">{inline(c["example"])}</p>' if c.get("example") else "")
                + (f'<p class="concept-foot">In code: <code>{esc(c["code"])}</code></p>' if c.get("code") else "")
                + "</article>")

    def impact(self):
        items = self.plan.get("impact", [])
        if not items:
            return ""
        cards = "".join(
            f'<li><p class="who">{esc(i["who"])}</p><p>{inline(i["what"])}</p>'
            + (f'<p class="evidence">{inline(i["evidence"])}</p>' if i.get("evidence") else "") + "</li>"
            for i in items)
        return f'<section id="impact"><h2>Who it affects</h2><ul class="impact">{cards}</ul></section>'

    def intro(self):
        plan = self.plan
        example = "".join(f"<li>{inline(step)}</li>" for step in plan.get("example", []))
        picture = figure(self.plan_dir, plan["diagram"], plan.get("caption")) if plan.get("diagram") else ""
        review = (f'<p class="tldr-review"><a href="#review">Review: {inline(self.review["headline"])}</a></p>'
                  if self.review.get("headline") else "")
        return (f'<section id="start" class="intro tldr"><p class="tldr-label">TL;DR</p><p class="lede">{inline(plan.get("pitch", ""))}</p>{review}'
                + (f'<ol class="example">{example}</ol>' if example else "") + picture + "</section>")

    def map(self):
        scale = max([REVIEW_SIZE] + [c["lines"] for c in self.chapters]) * 1.08
        rows = []
        for c in self.chapters:
            per_file = {}
            for f, _, lines in c["segments"]:
                per_file[f.path] = per_file.get(f.path, 0) + line_count([(f, None, lines)])
            segs = "".join(
                f'<span class="map-seg" style="width:{100 * n / scale:.2f}%" title="{esc(p)}: {n} lines"></span>'
                for p, n in per_file.items() if n)
            rows.append(f'<a class="map-row{" skim" if c["skim"] else ""}" href="#ch{c["n"]}">'
                        f'<span class="map-label"><b>{c["n"]}</b> {esc(c["title"])}</span>'
                        f'<span class="map-track">{segs}<span class="map-limit" style="left:{100 * REVIEW_SIZE / scale:.2f}%"></span></span>'
                        f'<span class="map-n">{c["lines"]}</span></a>')
        return (f'<section id="map" class="folded"><details><summary><h2>Where the lines are</h2></summary>'
                f'<p class="sub">One bar per chapter. Hatched means skim. The dashed line is one normal-size PR.</p>'
                f'<div class="map">{"".join(rows)}</div></details></section>')

    def chapter(self, c):
        notes, unplaced = self.notes_for(c)
        look = "".join(f"<li>{inline(item)}</li>" for item in c.get("look", []))
        picture = figure(self.plan_dir, c["diagram"], c.get("caption")) if c.get("diagram") else ""
        key = self.key_lines(c, notes)
        everything = "".join(render_segment(self.meta, f, h, lines, {}, True) for f, h, lines in c["segments"])
        loose = "".join(f'<li><code>{esc(n["at"])}</code> {inline(n["text"])}</li>' for n in unplaced)
        ask = c.get("ask")
        following = next((x for x in self.chapters if x["n"] == c["n"] + 1), None)
        next_label = f"next: {esc(following['title'])}" if following else "then: what to settle"
        next_target = f"#ch{following['n']}" if following else ("#concerns" if self.concerns else "#split")
        explained = self.explain(c)
        return (f'<section class="chapter" id="ch{c["n"]}" data-ch="{c["n"]}" data-key="{c["key"]}"><header class="ch-head">'
                f'<span class="ch-no">{c["n"]}</span><div><h2>{esc(c["title"])}</h2><p class="ch-meta">'
                f'~{c["minutes"]} min{" · skim" if c["skim"] else ""}</p></div></header>'
                + f'<p class="what">{inline(c.get("what", ""))}</p>'
                + self.idea_chips(c)
                + explained
                + (f'<div class="look"><p class="look-title">Ask yourself</p><ul>{look}</ul></div>' if look else "")
                + picture
                + (f'<ul class="loose-notes">{loose}</ul>' if loose else "")
                + (f'<p class="ex-title in-diff">In the diff</p>' if key and explained else "")
                + (f'<div class="segments key">{key}</div>' if key else "")
                + f'<details class="all-code"><summary>{"Show all" if key else "Show the"} {c["lines"]} lines</summary>'
                  f'<div class="segments">{everything}</div></details>'
                + (f'<details class="ask"><summary><span class="ask-label">Check yourself</span> {inline(ask["q"])}</summary>'
                   f'<p>{inline(ask["a"])}</p></details>' if ask else "")
                + f'<footer class="ch-foot"><a class="next" href="{next_target}" data-read="{c["key"]}">Mark read, {next_label}</a></footer></section>')

    def explain(self, c):
        """The chapter in words before the diff: where the code runs, what the old code did, then each key line read aloud."""
        runs, before, steps = c.get("runs", []), c.get("before"), c.get("steps", [])
        if not (runs or before or steps):
            if c["kind"] in ("logic", "shape") and c["key"] != "not-yet-placed":
                self.warnings.append(f"Chapter {c['n']} has no explanation: add runs, before and steps")
            return ""
        blocks = []
        if runs:
            items = []
            for r in runs:
                ref = code_ref(self.meta, self.files, r["at"])
                here = ' class="here"' if r.get("here") else ""
                items.append(f'<li{here}><a href="{github_blob(self.meta, ref["oid"], ref["path"], ref["start"])}">'
                             f'<code>{esc(r["name"])}</code></a><span>{inline(r.get("does", ""))}</span></li>')
            blocks.append(f'<div class="ex-block"><p class="ex-title">Where this code runs</p><ol class="runs">{"".join(items)}</ol></div>')
        if before:
            blocks.append('<div class="ex-block"><p class="ex-title">Before this PR</p>'
                          + (self.quote(c, before["at"]) if before.get("at") else "")
                          + words_row("In words", before.get("words", ""))
                          + (words_row("Example", before["example"]) if before.get("example") else "") + "</div>")
        if steps:
            blocks.append('<div class="ex-block"><p class="ex-title">What changes</p>'
                          + "".join(self.quote(c, s["at"]) + words_row("In words", s.get("words", "")) for s in steps) + "</div>")
        return f'<div class="explain">{"".join(blocks)}</div>'

    def quote(self, c, at):
        ref = code_ref(self.meta, self.files, at)
        if len(ref["lines"]) > QUOTE_LINES:
            self.warnings.append(f"Chapter {c['n']}: '{at}' quotes {len(ref['lines'])} lines; quote at most {QUOTE_LINES}, say the rest in words")
        f = ref["file"]
        in_diff = {}
        for hunk in (f.hunks if f else []):
            for line in hunk.lines:
                number = line.old if ref["old"] else line.new
                if number is not None and (line.sign != ("+" if ref["old"] else "-")):
                    in_diff[number] = line
        rows = []
        for i, text in enumerate(ref["lines"]):
            number = ref["start"] + i
            line = in_diff.get(number)
            sign = line.sign if line else " "
            row_class = {"+": "add", "-": "del", " ": "ctx"}[sign]
            href = github_line(self.meta, f.path, line) if line else github_blob(self.meta, ref["oid"], ref["path"], number)
            rows.append(f'<tr class="{row_class}"><td class="no"><a href="{href}">{number}</a></td>'
                        f'<td class="sg">{esc(sign.strip())}</td><td class="src">{code_text(text)}</td></tr>')
        span = f"{ref['start']}" if ref["start"] == ref["end"] else f"{ref['start']}–{ref['end']}"
        side = " · before" if ref["old"] else ""
        language = LANGUAGES.get(Path(ref["path"]).suffix.lower(), "plaintext")
        return (f'<figure class="quote"><figcaption>{esc(ref["path"].rsplit("/", 1)[-1])}:{span}{side}</figcaption>'
                f'<div class="code-wrap"><table class="code" data-lang="{language}">{"".join(rows)}</table></div></figure>')

    def key_lines(self, c, notes):
        """Each noted line with a little code either side, so a chapter opens on what matters rather than all of it."""
        out = []
        for f, hunk, lines in c["segments"]:
            windows = []
            for i, line in enumerate(lines):
                if id(line) not in notes:
                    continue
                start, end = max(0, i - KEY_LINES_AROUND), min(len(lines) - 1, i + KEY_LINES_AROUND)
                if windows and start <= windows[-1][1] + 1:
                    windows[-1][1] = max(windows[-1][1], end)
                else:
                    windows.append([start, end])
            out += [render_segment(self.meta, f, hunk, lines[a:b + 1], notes, True) for a, b in windows]
        return "".join(out)

    def idea_chips(self, c):
        names = {i["id"]: i["name"] for i in self.plan.get("catch_up", {}).get("concepts", [])}
        for idea in c.get("uses", []) + ([c["introduces"]] if c.get("introduces") else []):
            if idea not in names:
                self.warnings.append(f"Chapter {c['n']} names idea '{idea}', which catch_up.concepts does not define")
        chip = lambda i: f'<a class="chip" href="#idea-{esc(i)}">{esc(names.get(i, i))}</a>'
        if not c.get("introduces"):
            return ""
        return f'<p class="ideas"><span class="new-idea">New idea</span>{chip(c["introduces"])}</p>'

    def split_section(self):
        slices = self.split()
        if not slices:
            return ""
        boxes = "".join(
            f'<li class="slice{" over" if s["lines"] > REVIEW_LIMIT else ""}"><span class="slice-n">PR {s["n"]}</span>'
            f'<span class="slice-t">{esc(s["title"])}</span><span class="slice-l">{s["lines"]} lines · chapters '
            f'{", ".join(str(n) for n in s.get("chapters", []))}</span>'
            + (f'<span class="slice-why">{inline(s["why"])}</span>' if s.get("why") else "") + "</li>"
            for s in slices)
        line = self.plan.get("split_comment") or (
            f"This would review faster as {len(slices)} stacked PRs: "
            + " → ".join(f"{s['title']} (~{s['lines']} lines)" for s in slices) + ".")
        return (f'<section id="split" class="folded"><details><summary><h2>How it could be split</h2></summary>'
                f'<p class="sub">Smaller PRs that each ship alone, bottom first.</p><ol class="stack">{boxes}</ol>'
                f'<div class="copy-line"><code id="split-line">{esc(line)}</code>'
                f'<button type="button" data-copy="split-line">Copy</button></div></details></section>')

    def concerns_section(self):
        if not self.concerns:
            return ""
        items = "".join(
            f'<li class="concern status-{c["status"]}"><span class="pill">{CONCERN_STATUSES[c["status"]]}</span>'
            f'<p>{inline(c["text"])}</p><p class="concern-at"><a href="{github_line(self.meta, c["file"].path, c["line"])}">'
            f'{esc(c["file"].path.rsplit("/", 1)[-1])}:{c["line"].new or c["line"].old}</a>'
            + (f' · <a href="#ch{c["chapter"]}">chapter {c["chapter"]}</a>' if c["chapter"] else "") + "</p></li>"
            for c in self.concerns)
        return (f'<section id="concerns"><h2>Your flags</h2><p class="sub">What you flagged on the walk. '
                f'Not proven yet: /review-it checks each one.</p>'
                f'<ul class="concerns">{items}</ul></section>')

    def review_section(self):
        review = self.review
        if not review:
            return ""
        anchored = {n["index"]: n for n in self.review_notes}
        cards = []
        for i, f in enumerate(review.get("findings", [])):
            note = anchored.get(i)
            where = (f'<a href="{github_line(self.meta, note["file"].path, note["line"])}">{esc(f["at"])}</a>'
                     + (f' · <a href="#ch{note["chapter"]}">chapter {note["chapter"]}</a>' if note["chapter"] else "")) \
                if note else esc(f.get("at", ""))
            lenses = "".join(f'<span class="chip">{esc(lens_name(l))}</span>' for l in f.get("lenses", []))
            cards.append(f'<li class="finding tier-{esc(f["tier"].lower())}" id="finding-{i + 1}"><div class="finding-head">'
                         f'<span class="pill">{esc(f["tier"])}</span><span class="finding-status">{esc(f.get("status", ""))}</span>'
                         f'{lenses}</div><p class="finding-what">{inline(f["what"])}</p>'
                         f'<p class="finding-eg"><span>e.g.</span> {inline(f.get("example", ""))}</p>'
                         f'<p class="finding-fix"><span>Fix</span> {inline(f.get("fix", ""))}'
                         + (f' <span class="finding-when">{esc(f["when"])}</span>' if f.get("when") else "") + '</p>'
                         + (f'<p class="finding-stake"><span>At stake</span> {inline(f["stake"])}</p>' if f.get("stake") else "")
                         + f'<p class="finding-at">{where}</p>{self.real_example(f.get("link"), f"review.findings[{i}]")}</li>')
        questions = "".join(f'<li><strong>{inline(q["question"])}</strong> <span class="why">{inline(q.get("why", ""))}</span>'
                            f' <span class="chip">{esc(lens_name(q.get("lens", "")))}</span></li>' for q in review.get("questions", []))
        return (f'<section id="review" class="review"><h2>Review</h2><p class="review-headline">{inline(review.get("headline", ""))}</p>'
                f'<p class="sub">Two reviewers read it: one assumed it had already failed in production and found how, one judged its design. '
                f'Every finding below was rerun or traced through the code, and sized with production data.</p>'
                + (f'<p class="sub score">Track record: {inline(review["score"])}</p>' if review.get("score") else "")
                + (f'<ol class="findings">{"".join(cards)}</ol>' if cards else "")
                + (f'<h3>Questions</h3><ul class="questions">{questions}</ul>' if questions else "")
                + f'<h3>By reviewer</h3><div class="lens-grid">{self.lens_cards(review)}</div>'
                + (f'<details class="more-findings"><summary>{len(review["more"])} smaller things</summary><ul>'
                   + "".join(f"<li>{inline(m)}</li>" for m in review["more"]) + "</ul></details>" if review.get("more") else "")
                + "</section>")

    def lens_cards(self, review):
        cards = []
        swept = {lens_key(s.get("lens", "")) for s in review.get("swept", [])}
        for lens, name in LENS_NAMES.items():
            found = [(i, f) for i, f in enumerate(review.get("findings", [])) if lens in [lens_key(l) for l in f.get("lenses", [])]]
            clean = [c for c in review.get("clean", []) if lens_key(c.get("lens", "")) == lens]
            dropped = [d for d in review.get("dropped", []) if lens_key(d.get("lens", "")) == lens]
            asked = [q for q in review.get("questions", []) if lens_key(q.get("lens", "")) == lens]
            if not (found or clean or dropped or asked):
                continue
            verdict = (f"{len(found)} to fix" if found else "") + (" · " if found and asked else "") + \
                (f"{len(asked)} question{'s' if len(asked) > 1 else ''}" if asked else "") or ("Swept, clean" if lens in swept else "Clean")
            body = "".join(f'<li><a href="#finding-{i + 1}">{inline(f["what"])}</a></li>' for i, f in found)
            body += "".join(f'<li class="lens-clean">{inline(c["checked"])}</li>' for c in clean)
            body += "".join(f'<li class="lens-dropped">Dropped: {inline(d["what"])} <span class="why">{inline(d.get("why", ""))}</span></li>'
                            for d in dropped)
            cards.append(f'<article class="lens-card{" is-clean" if not found and not asked else ""}"><h4>{name}'
                         f'<span class="lens-verdict">{verdict}</span></h4><ul>{body}</ul></article>')
        return "".join(cards)

    def footer(self):
        m = self.meta
        return (f'<footer class="page-foot">Built from <span class="mono">{m["headRefOid"][:10]}</span> on '
                f'{date.today().isoformat()}. New commits on the PR make this page stale. '
                f'<a href="{esc(m["url"])}">Open the PR</a></footer>')


def list_hunks(meta, files):
    total = 0
    for f in files:
        flag = {"added": "A", "deleted": "D", "renamed": "R"}.get(f.status, "M")
        print(f"{flag}  {f.path}  +{f.adds} -{f.dels}" + ("  (binary)" if f.binary else "") +
              ("" if f.counted else "  (not counted)"))
        total += line_count([(f, h, h.lines) for h in f.hunks] + ([(f, None, [])] if f.binary else []))
        for hunk in f.hunks:
            news = [l.pos for l in hunk.lines if l.changed]
            print(f"   #{hunk.number}  {min(news)}-{max(news)}  +{sum(l.sign == '+' for l in hunk.lines)} "
                  f"-{sum(l.sign == '-' for l in hunk.lines)}  {hunk.context[:80]}")
            for line in hunk.lines:
                if line.changed and DECLARATION.match(line.text):
                    print(f"        {line.sign}{line.pos:<5} {line.text.strip()[:100]}")
        for line in (l for h in f.hunks for l in h.lines if HIDDEN_CHARS.search(l.text)):
            print(f"   ! hidden character at line {line.pos}")
    print(f"\n{len(files)} files, {total} changed lines counted, head {meta['headRefOid'][:10]}")


def history(meta, files, paths):
    """Merged work on the area, most relevant first, so the catch-up can say what has been happening and who to ask.

    A file most PRs touch (a permissions list, a server's route table) says little about the area, so each file
    weighs 1 / the number of commits that touched it, and a commit scores the sum over its files.
    """
    targets = paths or [f.old_path for f in files if f.status in ("modified", "renamed") and f.counted]
    if not targets:
        targets = sorted({str(Path(f.path).parent) for f in files if f.counted})
    out = run("git", "log", "--since=12 months ago", "--no-merges", "--format=@%H%x09%as%x09%an%x09%ae%x09%s",
              "--name-only", meta["mergeBase"], "--", *targets)
    commits = []
    for block in out.split("\n@"):
        lines = [l for l in block.lstrip("@").split("\n") if l.strip()]
        if lines:
            sha, day, author, email, subject = lines[0].split("\t", 4)
            commits.append({"date": day, "author": author, "email": email, "subject": subject, "files": lines[1:]})
    touches = {}
    for c in commits:
        for f in c["files"]:
            touches[f] = touches.get(f, 0) + 1
    authors = {}
    for c in commits:
        c["score"] = sum(1 / touches[f] for f in c["files"])
        authors[c["author"]] = authors.get(c["author"], 0) + c["score"]
    print(f"Area: {len(targets)} paths, {len(commits)} commits in the last year\n\nMost relevant first:")
    for c in sorted(commits, key=lambda c: -c["score"])[:25]:
        pr = re.search(r"\(#(\d+)\)", c["subject"])
        print(f"  {c['score']:5.2f}  {c['date']}  {('#' + pr.group(1)) if pr else '':<7} {c['author'][:18]:<18} {c['subject'][:90]}")
    print("\nWho knows this code (weighted the same way):")
    for name, score in sorted(authors.items(), key=lambda a: -a[1])[:5]:
        print(f"  {score:5.2f}  {name}")
    login = run("gh", "api", "user", "--jq", ".login").strip()
    me = {run("git", "config", "user.name").strip(), run("git", "config", "user.email").strip(), login}
    mine = [c for c in commits if c["author"] in me or c["email"] in me or c["email"].endswith(f"+{login}@users.noreply.github.com")]
    top = max(authors.values(), default=0)
    own = sum(c["score"] for c in mine)
    print(f"\nYou: {len(mine)} commits, weighing {own:.2f} against the top author's {top:.2f}"
          + (" (familiar)" if top and own >= top / 4 else " (new to this area: give the full catch-up)"))
    feature_docs = run("git", "ls-files", "*/docs/features/*").split()
    home = [f for f in files if f.status == "added" and f.counted] or [f for f in files if f.counted]
    packages = {Path(f.path).parent.name.lower() for f in home}
    related = [d for d in feature_docs if packages & {part.lower() for part in Path(d).parts}]
    if related:
        print("Feature docs that may cover it: " + ", ".join(related[:8]))


def main(argv):
    if len(argv) < 2 or argv[0] not in ("hunks", "history", "build", "review") or (argv[0] in ("build", "review") and len(argv) != 4):
        raise SystemExit(__doc__)
    meta = pr_meta(argv[1])
    files = load_diff(meta)
    if argv[0] == "hunks":
        list_hunks(meta, files)
        return
    if argv[0] == "history":
        history(meta, files, argv[2:])
        return
    if argv[0] == "review":
        review_path, out = Path(argv[2]), Path(argv[3])
        tour = Tour(meta, files, {"review": review_path.name}, review_path.parent, walk=False)
        page = tour.review_html()
        out.write_text(page)
        print(f"Wrote {out} ({len(page) // 1024} KB) from head {meta['headRefOid'][:10]}")
        for warning in dict.fromkeys(tour.warnings):
            print(f"  ! {warning}")
        return
    plan_path, out = Path(argv[2]), Path(argv[3])
    try:
        tour = Tour(meta, files, json.loads(plan_path.read_text()), plan_path.parent)
        page = tour.html()
    except PlanError as error:
        raise SystemExit(f"Plan error: {error}")
    out.write_text(page)
    print(f"Wrote {out} ({len(page) // 1024} KB) from head {meta['headRefOid'][:10]}")
    for c in tour.chapters:
        print(f"  {c['n']:>2}  {c['title'][:44]:<44} {c['kind']:<6} {'skim' if c['skim'] else 'read'}  "
              f"{c['lines']:>4} lines  ~{c['minutes']} min")
    for s in tour.split():
        print(f"  PR {s['n']}  {s['title'][:44]:<44} {s['lines']:>4} lines")
    for warning in dict.fromkeys(tour.warnings):
        print(f"  ! {warning}")


if __name__ == "__main__":
    main(sys.argv[1:])
