#!/usr/bin/env python3
"""Print each reviewer's track record from the results log, as one line for the review page.

    score.py [log]    default: log/reviews.jsonl in this folder
"""
import json
import sys
from pathlib import Path

REVIEWERS = ("what breaks", "design")
SINCE = "2026-11-30"  # the day the two reviewers replaced the lenses
LOG = Path(__file__).resolve().parent / "log" / "reviews.jsonl"


def latest_fates(lines):
    fates = {}
    for line in lines:
        row = json.loads(line) if line.strip() else None
        if row and row.get("lens") in REVIEWERS and row.get("date", "") >= SINCE:
            fates[(row.get("pr"), row["lens"], row.get("finding"))] = row
    return fates.values()


def score(rows, reviewer):
    mine = [r for r in rows if r["lens"] == reviewer]
    count = lambda fate: sum(r.get("fate") == fate for r in mine)
    raised = len(mine) - count("missed")
    if not mine:
        return f"{reviewer}: no record yet"
    return (f"{reviewer}: {raised} raised · {sum(bool(r.get('posted')) for r in mine)} posted · "
            f"{count('fixed')} fixed · {count('wrong')} wrong · {count('missed')} missed")


if __name__ == "__main__":
    log = Path(sys.argv[1]) if len(sys.argv) > 1 else LOG
    rows = list(latest_fates(log.read_text().splitlines()))
    print(" | ".join(score(rows, r) for r in REVIEWERS))
