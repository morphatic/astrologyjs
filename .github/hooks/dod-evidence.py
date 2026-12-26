#!/usr/bin/env python3
"""
dod-evidence.py — every ticked Definition-of-Done box must name its evidence.

Standards v1 (AGENTS.md § Testing): "tick a DoD box only with its evidence in
the same change". The swephrs audit (#42) found a fifth of its ticked boxes
false, stale or unfalsifiable, so this is checked, not remembered.

In any Markdown section whose heading mentions "Definition of Done" or "DoD",
each ticked item (`- [x]` / `* [x]`, including its indented continuation
lines) must contain at least one evidence form:

  - a named test, in backticks:         `parses_leap_seconds`
  - **CI** or **lint**                  (a workflow step / the compiler)
  - **manual, YYYY-MM-DD**              (a dated manual run)
  - "Evidence:" followed by anything
  - an issue/PR reference (#42, owner/repo#42) or a URL

Unticked boxes are fine: an unticked box is information.

Usage:
  python3 .github/hooks/dod-evidence.py FILE...         (lefthook, pre-commit)
      Checks only ticked items that this commit adds or edits (their lines are
      in the staged diff), so touching a spec never forces fixing every old box
      at once — the rule is "evidence in the same change".
  python3 .github/hooks/dod-evidence.py --all FILE...   (audits, CI)
      Checks every ticked item.
Exit 1 lists every ticked box without evidence.
"""
# cspell:ignore unticked untick swephrs
from __future__ import annotations

import re
import subprocess
import sys

HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
FENCE = re.compile(r"^\s*(```|~~~)")
DOD = re.compile(r"(?i)definition of done|\bDoD\b")
TICKED = re.compile(r"^(\s*)[-*+]\s+\[[xX]\]\s")
ITEM = re.compile(r"^\s*[-*+]\s+(\[[ xX]\]\s)?")
EVIDENCE = re.compile(
    r"`[^`\s][^`]*`"
    r"|\*\*(CI|lint)\*\*"
    r"|\*\*manual,\s*\d{4}-\d{2}-\d{2}\*\*"
    r"|(?i:evidence\s*:)"
    r"|(?<![\w/])([\w.-]+/[\w.-]+)?#\d+\b"
    r"|https?://"
)


def staged_added_lines(path: str) -> set[int] | None:
    """Line numbers added/changed in the staged version of `path`; None = all."""
    try:
        diff = subprocess.run(
            ["git", "diff", "--cached", "-U0", "--no-color", "--", path],
            capture_output=True, encoding="utf-8", errors="replace", check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    if not diff.strip():
        return set()
    if "\nnew file mode" in diff or diff.startswith("new file"):
        return None
    added: set[int] = set()
    for m in re.finditer(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", diff, re.M):
        start, count = int(m.group(1)), int(m.group(2) or "1")
        added.update(range(start, start + count))
    return added


def staged_text(path: str) -> str | None:
    """The staged version of `path` (what will be committed), not the working tree."""
    try:
        return subprocess.run(
            ["git", "show", f":{path}"],
            capture_output=True, encoding="utf-8", errors="replace", check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return None


def check(path: str, only_lines: set[int] | None = None, text: str | None = None) -> list[str]:
    if text is None:
        try:
            text = open(path, encoding="utf-8", errors="replace").read()
        except OSError:
            return []
    lines = text.splitlines()
    problems: list[str] = []
    in_dod = False
    dod_level = 0
    i = 0
    in_fence = False
    while i < len(lines):
        line = lines[i]
        if FENCE.match(line):
            in_fence = not in_fence
            i += 1
            continue
        h = None if in_fence else HEADING.match(line)
        if h:
            level = len(h.group(1))
            if DOD.search(h.group(2)):
                in_dod, dod_level = True, level
            elif in_dod and level <= dod_level:
                in_dod = False
            i += 1
            continue
        m = TICKED.match(line) if in_dod else None
        if not m:
            i += 1
            continue
        indent = len(m.group(1))
        item = [line]
        j = i + 1
        # Continuation: indented deeper than the bullet, not a new item or heading.
        while j < len(lines):
            nxt = lines[j]
            if not nxt.strip() or HEADING.match(nxt):
                break
            lead = len(nxt) - len(nxt.lstrip())
            # A new bullet (sibling or child) is its own item and is checked
            # on its own; a ticked child must name its own evidence.
            if lead <= indent or ITEM.match(nxt):
                break
            item.append(nxt)
            j += 1
        touched = only_lines is None or any(n in only_lines for n in range(i + 1, j + 1))
        if touched and not EVIDENCE.search(" ".join(item)):
            problems.append(f"{path}:{i + 1}: ticked without evidence: {line.strip()[:90]}")
        i = j
    return problems


def main(argv: list[str]) -> int:
    check_all = "--all" in argv
    files = [f for f in argv if f.endswith(".md")]
    problems = [
        p for f in files
        for p in (
            check(f) if check_all
            else check(f, staged_added_lines(f), staged_text(f))
        )
    ]
    if not problems:
        return 0
    print("dod-evidence: ticked Definition-of-Done boxes must name their evidence:\n")
    for p in problems:
        print(f"  {p}")
    print(
        "\nAdd the evidence in the same change (`test_name`, **CI**, **lint**,"
        " **manual, YYYY-MM-DD**, Evidence: ..., #issue or a URL), or untick the box."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
