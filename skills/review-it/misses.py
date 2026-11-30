#!/usr/bin/env python3
"""List people's comments on recently reviewed PRs beside what our reviewers found there, as JSON.

    misses.py [days=14] [log]

Each comment our reviewers did not raise is a candidate miss, for review-it's learn step to judge.
Comments already logged as missed (by url) are left out.
Run it from the checkout of the repository the reviews were for.
"""
import json
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

LOG = Path(__file__).resolve().parent / "log" / "reviews.jsonl"


def pr_of(row):
    if isinstance(row.get("pr"), int):
        return row["pr"]
    match = re.search(r"#(\d{2,5})", str(row.get("target", "")))
    return int(match.group(1)) if match else None


def gh(path):
    """An issue number in a target (an epic, not a PR) gives a 404: treat it as no comments."""
    run = subprocess.run(["gh", "api", "--paginate", path], capture_output=True, text=True)
    return json.loads(run.stdout.replace("][", ",")) if run.returncode == 0 else []


def people_comments(repo, pr):
    inline = [{"by": c["user"]["login"], "at": f'{c["path"]}:{c.get("line") or c.get("original_line")}',
               "body": c["body"], "url": c["html_url"]} for c in gh(f"repos/{repo}/pulls/{pr}/comments")]
    reviews = [{"by": r["user"]["login"], "at": "review body", "body": r["body"], "url": r["html_url"]}
               for r in gh(f"repos/{repo}/pulls/{pr}/reviews") if r["body"].strip()]
    return [c for c in inline + reviews if c["by"] != ME and not c["by"].endswith("[bot]")]


if __name__ == "__main__":
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 14
    log = Path(sys.argv[2]) if len(sys.argv) > 2 else LOG
    since = (date.today() - timedelta(days=days)).isoformat()
    ME = subprocess.run(["gh", "api", "user", "-q", ".login"], capture_output=True, text=True, check=True).stdout.strip()
    here = subprocess.run(["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"], capture_output=True, text=True, check=True).stdout.strip()
    rows = [json.loads(l) for l in log.read_text().splitlines() if l.strip()]
    logged = {r.get("url") for r in rows if r.get("fate") == "missed"}
    ours = {}
    for row in rows:
        pr = pr_of(row)
        if pr and row.get("date", "") >= since and row.get("fate") != "missed":
            ours.setdefault((row.get("repo", here), pr), []).append(f'{row["lens"]}: {row["finding"]}')
    report = []
    for (repo, pr), found in sorted(ours.items()):
        theirs = [c for c in people_comments(repo, pr) if c["url"] not in logged]
        if theirs:
            report.append({"repo": repo, "pr": pr, "ours": sorted(set(found)),
                           "theirs": [{**c, "body": c["body"][:500]} for c in theirs]})
    print(json.dumps(report, indent=1))
