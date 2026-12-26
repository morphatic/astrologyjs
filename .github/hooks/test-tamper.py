#!/usr/bin/env python3
"""
test-tamper.py — refuse commits that weaken the test suite without saying so.

Standards v1 (morphatic/new-project-scaffold#9, #10): tests are the
specification. The worst failure mode of agent-driven work is a green suite
that no longer checks anything, so these changes are refused unless the
commit explains them:

  1. a skip / focus / disable marker ADDED to a test file
     (.skip, .only, xit, #[ignore], @pytest.mark.skip, @wip, ...);
  2. a test function DELETED (net fewer test definitions in a test file);
  3. a tolerance CHANGED: a line that mentions a tolerance (epsilon, tol,
     orb, delta, precision, toBeCloseTo, assert_relative_eq, ...) whose
     numeric value was edited;
  4. a fixture or snapshot EDITED or DELETED (adding new ones is fine).

Allowed without explanation: environment-gated tests that run when a key is
present (`it.runIf(...)`, `describe.runIf(...)`, `skipIf` / `skipif` whose
condition reads the environment). They are a named category in AGENTS.md.

To make one of these changes on purpose, say why in the commit message with
a trailer, which stays in history:

    Test-Change: tolerance widened to 1e-9 per the SOFA comparison in #42

(The legacy inline marker `tdd-guard: allow-skip` on the added line also
allows a skip.) Morgan still approves the PR; the trailer makes the change
visible rather than silent.

Usage:
  lefthook commit-msg:  python3 .github/hooks/test-tamper.py <commit-msg-file>
                        (checks the staged diff)
  CI:                   python3 .github/hooks/test-tamper.py --range <base>...HEAD
                        (checks a PR's whole diff; a trailer in any commit of
                        the range explains it)

This replaces the Claude-only `tdd-guard` hook with a git-level check that
binds every agent and human, and extends it to cases 2-4.
"""
# cspell:ignore xtest ulps rtol allclose adoc morphatic pytestmark vitest vite addopts norecursedirs testpaths bautotests ARCSEC
from __future__ import annotations

import re
import subprocess
import sys

TRAILER = re.compile(r"(?im)^Test-Change:[ \t]*\S")
INLINE_MARKER = "tdd-guard: allow-skip"

TEST_PATH = re.compile(
    r"(^|/)(tests?|spec|__tests__|features)/"
    r"|(^|/)test_[^/]+\.py$|_test\.(py|go|rs)$|_spec\.rb$"
    r"|\.(test|spec)\.[cm]?[jt]sx?$|\.feature$"
)
# A fixture is test DATA under a fixture-ish directory (README files and
# generator sources living alongside it are not), or any snapshot file.
FIXTURE_DIR = re.compile(r"(^|/)(fixtures?|testdata|test-data|__snapshots__|snapshots|golden)/|(^|/)tests?/data/")
FIXTURE_EXT = re.compile(r"\.(json|jsonl|ndjson|csv|tsv|ya?ml|toml|txt|dat|bin|xml|html|svg|png|snap|golden|out|expected)$", re.I)


class _Fixture:
    @staticmethod
    def search(path: str) -> bool:
        return bool(path.endswith(".snap") or (FIXTURE_DIR.search(path) and FIXTURE_EXT.search(path)))


FIXTURE_PATH = _Fixture()

DOC_EXT = re.compile(r"\.(md|markdown|rst|txt|adoc)$", re.I)

JS = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts")
PY = (".py",)
RS = (".rs",)
SKIPS: list[tuple[re.Pattern[str], str, tuple[str, ...]]] = [
    (re.compile(p), name, exts)
    for p, name, exts in [
        (r"\.skip\s*\(", ".skip(...)", JS),
        (r"\.only\s*\(", ".only(...) (focus skips the rest)", JS),
        (r"\bx(it|describe|test)\s*\(", "xit/xdescribe/xtest(...)", JS),
        (r"\bf(it|describe)\s*\(", "fit/fdescribe(...) (focus skips the rest)", JS),
        (r"\.todo\s*\(", ".todo(...)", JS),
        (r"\bskip\s*:\s*true\b", "{ skip: true } test option", JS),
        (r"\bpytest\.mark\.(skip|xfail)\b(?!if)", "pytest.mark.skip / xfail (decorator, pytestmark or param marks)", PY),
        (r"@unittest\.skip", "@unittest.skip", PY),
        (r"\bpytest\.skip\s*\(", "pytest.skip(...)", PY),
        (r"\.skipTest\s*\(", "self.skipTest(...)", PY),
        (r"^\s*@skip(If|Unless)?\b", "@skip decorator", PY),
        (r"#\[ignore\b", "#[ignore]", RS),
        (r"#\[cfg_attr\([^\]]*\bignore\b", "#[cfg_attr(..., ignore)]", RS),
        (r"#\[cfg\(\s*any\(\s*\)\s*\)\]", "#[cfg(any())] (compiles the item out)", RS),
        (r"\bt\.Skip(Now)?\s*\(", "t.Skip / t.SkipNow", (".go",)),
        (r"@(Ignore|Disabled)\b", "@Ignore / @Disabled", (".java", ".kt", ".kts", ".scala", ".groovy")),
        (r"^\s*@(skip|ignore|wip)\b", "@skip / @ignore / @wip tag", (".feature",)),
        (r"\bskip\s*[:(]", "skip / skip:", (".rb",)),
    ]
]
# Conditional gates (skipIf/runIf) are the allowed environment-gated
# category; the env read often happens through a variable (`runIf(apiKey !==
# undefined)`), so only a gate on a literal — `runIf(false)`, `skipIf(true)`,
# `skipif(True, ...)` — is treated as a disguised skip.
LITERAL_GATE = re.compile(
    r"\.(?:runIf)\s*\(\s*(?:false|0|null|undefined)\s*\)"
    r"|\.(?:skipIf)\s*\(\s*(?:true|1)\s*\)"
    r"|\bpytest\.mark\.skipif\s*\(\s*(?:True|1)\b"
)

# Runner configuration that decides which tests run at all.
RUNNER_CONFIG = re.compile(
    r"(^|/)(vitest|vite|jest|playwright)\.config\.[cm]?[jt]s$|(^|/)(pyproject\.toml|pytest\.ini|setup\.cfg|tox\.ini|Cargo\.toml)$"
)
RUNNER_SELECTION = re.compile(
    r"\b(exclude|testPathIgnorePatterns|testIgnore|addopts|norecursedirs|testpaths)\b"
    r"|--deselect|--ignore\b|(^|\s)-k\s|\bautotests\s*=\s*false|^\s*test\s*=\s*false"
)
PKG_TEST_SCRIPT = re.compile(r'^\s*"test(:[\w-]+)?"\s*:')

TEST_DEF = re.compile(
    r"^\s*(?:"
    r"#\[(?:tokio::)?test\b"                              # Rust
    r"|(?:async\s+)?def\s+test_\w*"                        # Python
    r"|func\s+Test\w*\s*\("                                # Go
    r"|(?:it|test)(?:\s*\.\s*\w+(?:\s*\([^)]*\))?)*\s*\("  # JS/TS: it(, it.skip(, it.runIf(x)(, test.each(t)(
    r"|Scenario(?: Outline)?:"                             # Gherkin
    r"|@Test\b"                                            # JVM
    r")"
)
TOLERANCE_WORD = re.compile(
    r"(?i)\b(tol|tolerance|eps|epsilon|delta|orb|precision|ulps?|max_?err\w*|atol|rtol|abs_?tol|rel_?tol|places)\b"
    r"|toBeCloseTo|assert_(?:relative|abs_diff|ulps)_eq|approx|assertAlmostEqual|isclose|allclose"
)
# A tolerance *constant*, compound names included (MAX_TOL, POSITION_TOLERANCE_DEG,
# TOL_ARCSEC, LON_TOLERANCE): `\b` can't find TOL inside snake_case, so this is
# checked separately — in test files and in source.
TOLERANCE_CONST = re.compile(r"\b[A-Za-z0-9_]*(?i:tol|tolerance|eps|epsilon|ulps?)[A-Za-z0-9_]*\s*(:\s*[\w<>:\[\]]+\s*)?=(?!=)")
TOLERANCE_CONST_UPPER = re.compile(r"\b[A-Z0-9_]*(TOL|TOLERANCE|EPS|EPSILON|ULPS?)[A-Z0-9_]*\b\s*(:\s*[\w<>:\[\]]+\s*)?=(?!=)")
# Numeric literals, including Rust suffixes (1e-9_f64, 1.0e-9f64) and digit separators.
NUMBER = re.compile(r"(?<![\w.])[-+]?(?:\d[\d_]*\.?[\d_]*|\.\d[\d_]*)(?:e[-+]?\d+)?(?:_?[fiu](?:32|64))?(?![\w.])", re.I)
COMMENT_PREFIXES = ("//", "#", "*", "/*", "--", "<!--")
TOLERANCE_NAME = re.compile(r"(?i)tol|tolerance|eps|epsilon|ulps?|precision|delta|max_?err|places|atol|rtol")
ASSIGNED_NAME = re.compile(r"^\s*(?:(?:pub(?:\([^)]*\))?|const|let|static|var|mut|export|final|private|readonly)\s+)*([A-Za-z_][A-Za-z0-9_]*)\s*(?::\s*[^=]+?)?=(?!=)")


def git(*args: str) -> str:
    return subprocess.run(
        ["git", "-c", "core.quotePath=false", *args],
        capture_output=True, encoding="utf-8", errors="replace", check=True,
    ).stdout


def ext_of(path: str) -> str:
    base = path.rsplit("/", 1)[-1]
    return "." + base.rsplit(".", 1)[-1] if "." in base else ""


def is_test_file(path: str) -> bool:
    if DOC_EXT.search(path):
        return False
    # Rust keeps unit tests inside src/ (#[cfg(test)] mod tests); #[test] and
    # #[ignore] only ever appear in test code, so every .rs file is in scope.
    return bool(TEST_PATH.search(path)) or path.endswith(".rs")


def parse_diff(diff: str) -> dict[str, dict]:
    """{path: {"added": [...], "removed": [...], "hunks": [(removed, added), ...]}}"""
    files: dict[str, dict] = {}
    cur: dict | None = None
    in_header = False
    hunk_removed: list[str] = []
    hunk_added: list[str] = []

    def close_hunk() -> None:
        if cur is not None and (hunk_removed or hunk_added):
            cur["hunks"].append((list(hunk_removed), list(hunk_added)))
        hunk_removed.clear()
        hunk_added.clear()

    for line in diff.splitlines():
        if line.startswith("diff --git "):
            close_hunk()
            cur, in_header = None, True
            continue
        if in_header:
            if line.startswith("+++ "):
                path = line[4:].rstrip("\t")
                if path != "/dev/null":
                    path = path[2:] if path.startswith("b/") else path
                    cur = files.setdefault(path, {"added": [], "removed": [], "hunks": []})
                continue
            if line.startswith("@@"):
                in_header = False
            else:
                continue
        if cur is None:
            continue
        if line.startswith("@@"):
            close_hunk()
        elif line.startswith("-"):
            cur["removed"].append(line[1:])
            hunk_removed.append(line[1:])
        elif line.startswith("+"):
            cur["added"].append(line[1:])
            hunk_added.append(line[1:])
    close_hunk()
    return files


def name_status_entries(name_status: str) -> list[tuple[str, int, str, str]]:
    """[(status letter, similarity, old path, new path)]"""
    out = []
    for line in name_status.splitlines():
        parts = line.split("\t")
        if len(parts) < 2 or not parts[0]:
            continue
        code = parts[0]
        sim = int(code[1:]) if code[1:].isdigit() else 100
        old, new = (parts[1], parts[-1]) if len(parts) >= 3 else (parts[1], parts[1])
        out.append((code[0], sim, old, new))
    return out


def tolerance_changes(path: str, hunks: list[tuple[list[str], list[str]]], is_test: bool) -> list[str]:
    """Pair tolerance lines by the name they assign (so an inserted comment
    can't shift the pairing), else by position within the hunk."""
    const_rx = TOLERANCE_CONST if is_test else TOLERANCE_CONST_UPPER
    out = []

    def is_tol(line: str) -> bool:
        stripped = line.lstrip()
        if stripped.startswith(COMMENT_PREFIXES):
            return False
        m = ASSIGNED_NAME.search(line)
        if m:
            # An assignment counts when the NAME is a tolerance (MAX_TOL,
            # tolerance, eps) — not when a tolerance merely appears among
            # the inputs (`const dec = declination(lon, lat, eps)`).
            name = m.group(1)
            return bool(const_rx.search(line) and (TOLERANCE_NAME.search(name)))  \
                or bool(is_test and TOLERANCE_NAME.search(name))
        return bool(is_test and TOLERANCE_WORD.search(line))

    for removed, added in hunks:
        r_tol = [l for l in removed if is_tol(l)]
        a_tol = [l for l in added if is_tol(l)]
        if not r_tol or not a_tol:
            continue
        by_name_r = {m.group(1): l for l in r_tol if (m := ASSIGNED_NAME.search(l))}
        by_name_a = {m.group(1): l for l in a_tol if (m := ASSIGNED_NAME.search(l))}
        pairs = [(by_name_r[n], by_name_a[n]) for n in by_name_r if n in by_name_a]
        unnamed_r = [l for l in r_tol if not ASSIGNED_NAME.search(l)]
        unnamed_a = [l for l in a_tol if not ASSIGNED_NAME.search(l)]
        pairs += list(zip(unnamed_r, unnamed_a))
        for old, new in pairs:
            a, b = NUMBER.findall(old), NUMBER.findall(new)
            if a == b or tightened(a, b):
                continue
            out.append(f"{path}: tolerance loosened or changed: {old.strip()[:60]!r} -> {new.strip()[:60]!r}")
    return out


def to_float(lit: str) -> float | None:
    try:
        return float(re.sub(r"_?[fiu](32|64)$", "", lit, flags=re.I).replace("_", ""))
    except ValueError:
        return None


def tightened(old: list[str], new: list[str]) -> bool:
    """Every number got smaller or stayed the same: a stricter tolerance is fine.
    Anything not comparable number-for-number counts as a change."""
    if len(old) != len(new) or not old:
        return False
    pairs = [(to_float(x), to_float(y)) for x, y in zip(old, new)]
    if any(x is None or y is None for x, y in pairs):
        return False
    return all(abs(y) <= abs(x) for x, y in pairs)


def find_problems(diff: str, name_status: str) -> list[str]:
    problems: list[str] = []
    files = parse_diff(diff)
    entries = name_status_entries(name_status)
    status = {new: s for s, _sim, _old, new in entries}

    for s, sim, old, new in entries:
        if s == "D":
            # Deleting a whole test file under a test path (not a Rust source
            # file that merely contains unit tests) or a fixture.
            if (TEST_PATH.search(old) and not DOC_EXT.search(old)) or FIXTURE_PATH.search(old):
                kind = "fixture/snapshot" if FIXTURE_PATH.search(old) else "test file"
                problems.append(f"{old}: {kind} deleted")
        elif s in ("R", "C"):
            # A rename can hide a deletion: a test moved somewhere it no
            # longer runs, or given a different extension.
            if (TEST_PATH.search(old) and not DOC_EXT.search(old)) and (
                not TEST_PATH.search(new) or ext_of(old) != ext_of(new)
            ):
                problems.append(f"{old} -> {new}: test file moved out of the test suite")
            if FIXTURE_PATH.search(old):
                if not FIXTURE_PATH.search(new):
                    problems.append(f"{old} -> {new}: fixture/snapshot moved out of the fixtures")
                elif sim < 100:
                    problems.append(f"{old} -> {new}: fixture/snapshot renamed and edited")

    for path, d in files.items():
        st = status.get(path, "M")
        ext = ext_of(path)
        if FIXTURE_PATH.search(path) and st == "M":
            problems.append(f"{path}: fixture/snapshot edited")
            continue
        is_test = is_test_file(path)
        if is_test:
            for line in d["added"]:
                if INLINE_MARKER in line:
                    continue
                for rx, name, exts in SKIPS:
                    if ext in exts and rx.search(line):
                        problems.append(f"{path}: adds {name}: {line.strip()[:80]}")
                if LITERAL_GATE.search(line):
                    problems.append(f"{path}: adds a skipIf/runIf on a constant (a disguised skip): {line.strip()[:80]}")
            removed_defs = sum(1 for l in d["removed"] if TEST_DEF.search(l))
            added_defs = sum(1 for l in d["added"] if TEST_DEF.search(l))
            if removed_defs > added_defs:
                problems.append(f"{path}: {removed_defs - added_defs} test definition(s) removed")
        if RUNNER_CONFIG.search(path):
            for line in d["added"]:
                if RUNNER_SELECTION.search(line) and not line.lstrip().startswith(("#", "//")):
                    problems.append(f"{path}: changes which tests run: {line.strip()[:80]}")
        if path.endswith("package.json"):
            old_scripts = [l.strip().rstrip(",") for l in d["removed"] if PKG_TEST_SCRIPT.search(l)]
            new_scripts = [l.strip().rstrip(",") for l in d["added"] if PKG_TEST_SCRIPT.search(l)]
            if old_scripts and old_scripts != new_scripts:
                problems.append(f"{path}: test script changed: {old_scripts[0][:60]} -> {(new_scripts or ['(removed)'])[0][:60]}")
        # Tolerance words (orb, delta, precision...) are test vocabulary only
        # under a test path; in Rust source they are domain data (an aspect's
        # orb). Tolerance *constants* are checked everywhere.
        in_test_path = bool(TEST_PATH.search(path)) and not DOC_EXT.search(path)
        problems += tolerance_changes(path, d["hunks"], in_test_path)
    return list(dict.fromkeys(problems))


def in_merge() -> bool:
    return subprocess.run(
        ["git", "rev-parse", "-q", "--verify", "MERGE_HEAD"], capture_output=True
    ).returncode == 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["--range"] and len(argv) == 2:
        rng = argv[1]
        diff = git("diff", "-U0", "--no-color", "-M", rng)
        name_status = git("diff", "--name-status", "-M", rng)
        messages = git("log", "--format=%B", rng.replace("...", ".."))
        where = f"a commit in {rng}"
    elif len(argv) == 1:
        # Merging main into a branch brings in changes their own commits
        # already explained; the PR's CI range check still covers this branch.
        if in_merge():
            return 0
        diff = git("diff", "--cached", "-U0", "--no-color", "-M")
        name_status = git("diff", "--cached", "--name-status", "-M")
        with open(argv[0], encoding="utf-8", errors="replace") as f:
            messages = f.read()
        where = "the commit message"
    else:
        print(__doc__)
        return 2

    problems = find_problems(diff, name_status)
    if not problems:
        return 0
    if TRAILER.search(messages):
        print("test-tamper: test changes explained by a Test-Change trailer:")
        for p in problems:
            print(f"  - {p}")
        return 0
    print("test-tamper: these changes weaken or alter the test suite:\n")
    for p in problems:
        print(f"  - {p}")
    print(
        "\nTests are the specification (AGENTS.md § Testing). If the code is wrong, fix the code."
        f"\nIf this change is deliberate, explain it with a trailer in {where}:"
        "\n\n    Test-Change: <why, with the spec section or issue>\n"
    )
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
