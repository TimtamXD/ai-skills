"""
Line links: point a bubble at the line of code behind a field, in the change that last touched that line.

    from line_links import locate, footer, verify
    late = locate("origin/main", "src/orders/Delivery.kt", r"val daysLate: Int")
    carrier = locate("origin/12-carrier-picker", ".../Carriers.kt", r"fun Order\\.pickCarrier", pr=12)
    footer([("daysLate", late)], ticket=7)              # daysLate ↗ in #9 · ticket #7
    footer([("pickCarrier", carrier)], ticket=11)       # pickCarrier ↗ on branch #12, not merged · ticket #11
    footer([], ticket=14, unbuilt=True)                 # Not built yet · ticket #14
    verify(late, r"val daysLate: Int")                  # True when the linked line still holds the field

locate() finds the one line on `ref` matching `pattern`, blames it, and links the commit's diff at that line:
https://github.com/<owner>/<repo>/commit/<sha>#diff-<sha256(path)>R<line>. That works for a squash merge on master and
for a commit on a branch alike. A squash merge names its PR at the end of its subject, "(#9)"; a branch commit
doesn't, so pass pr= with the branch's open PR, and the footer says it isn't merged.

Fetch first (git fetch origin) so origin/master and the branches are current. A pattern that matches no line, or more
than one, stops with an error: make it more specific.
"""
import hashlib
import html
import os
import re
import subprocess


def _git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True, text=True).stdout


def _slug(repo):
    url = _git(repo, "remote", "get-url", "origin").strip()
    return re.sub(r"\.git$", "", re.split(r"github\.com[:/]", url)[-1])


def locate(ref, path, pattern, *, pr=None, repo="."):
    """The link for the one line on `ref` in `path` that matches `pattern`."""
    repo = os.path.expanduser(repo)
    lines = _git(repo, "show", f"{ref}:{path}").split("\n")
    hits = [i + 1 for i, line in enumerate(lines) if re.search(pattern, line)]
    if len(hits) != 1:
        raise SystemExit(f"{path} on {ref}: {pattern!r} matched {len(hits)} lines, not one")
    line = hits[0]
    blame = _git(repo, "blame", "--porcelain", "-L", f"{line},{line}", ref, "--", path).split("\n")
    sha, orig_line = blame[0].split()[0], int(blame[0].split()[1])
    orig_path = next(b[len("filename "):] for b in blame if b.startswith("filename "))
    subject = _git(repo, "log", "-1", "--format=%s", sha).strip()
    merged = pr is None
    if merged:
        m = re.search(r"\(#(\d+)\)\s*$", subject)
        pr = int(m.group(1)) if m else None
    slug = _slug(repo)
    anchor = hashlib.sha256(orig_path.encode()).hexdigest()
    return {"url": f"https://github.com/{slug}/commit/{sha}#diff-{anchor}R{orig_line}", "slug": slug, "pr": pr,
            "merged": merged, "file": os.path.basename(path), "line": line, "subject": subject,
            "sha": sha, "orig_path": orig_path, "orig_line": orig_line, "repo": repo}


def verify(link, pattern):
    """True when the file is in the linked commit and the linked line still matches the pattern."""
    text = _git(link["repo"], "show", f"{link['sha']}:{link['orig_path']}").split("\n")
    return re.search(pattern, text[link["orig_line"] - 1]) is not None


def footer(items, *, ticket=None, unbuilt=False, slug=None, repo=None):
    """HTML for a bubble's foot: each (label, link) as a code link to its line and the PR it came from, then
    "Not built yet" (or "the rest isn't built yet" after links) when unbuilt, then the ticket. With no items, pass
    repo= (or slug=) so the ticket still links."""
    parts = []
    if not slug and not items and repo:
        slug = _slug(os.path.expanduser(repo))
    for label, ln in items:
        slug = slug or ln["slug"]
        if ln["pr"]:
            pr = f'<a href="https://github.com/{ln["slug"]}/pull/{ln["pr"]}" target="_blank" rel="noopener">#{ln["pr"]}</a>'
            where = f"in {pr}" if ln["merged"] else f"on branch {pr}, not merged"
        else:
            where = "on master" if ln["merged"] else "on a branch"
        title = html.escape(f"{ln['file']} line {ln['line']}: {ln['subject']}", quote=True)
        parts.append(f'<a class="ln" href="{ln["url"]}" target="_blank" rel="noopener" title="{title}"><code>{html.escape(label)}</code></a>'
                     f' <span class="w">{where}</span>')
    if unbuilt:
        parts.append("the rest isn't built yet" if items else "Not built yet")
    if ticket:
        link = f'https://github.com/{slug}/issues/{ticket}' if slug else None
        parts.append(f'ticket <a href="{link}" target="_blank" rel="noopener">#{ticket}</a>' if link else f"ticket #{ticket}")
    return " · ".join(parts)
