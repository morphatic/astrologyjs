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
     numeric value was edited, or a test's band / ceiling / bound raised
     (smaller is stricter: tightening is fine);
  4. a floor LOWERED: a test's FLOOR_* / MIN_* / lower bound (how many rows
     must execute), an assertion threshold (`assert!(n >= FLOOR_X)` turned
     into `>= 0`), or a coverage floor (plinth/coverage-floor,
     --fail-under, --cov-fail-under, fail_under, vitest/jest thresholds)
     (larger is stricter: raising is fine);
  5. a fixture or snapshot EDITED or DELETED (adding new ones is fine),
     binary fixtures included.

Allowed without explanation: environment-gated tests that run when a key is
present (`it.runIf(...)`, `describe.runIf(...)`, `skipIf` / `skipif` whose
condition reads the environment). They are a named category in AGENTS.md.

To make one of these changes on purpose, say why in the commit message with
a trailer, which stays in history:

    Test-Change: tolerance widened to 1e-9 per the SOFA comparison in #42

Rust unit tests inside src/ count as test code for 3 and 4: the lines of a
`#[cfg(test)] mod ... { }` get the same checks as a file under tests/. The
rest of the file is domain code, where an `orb` or a band is data.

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
binds every agent and human, and extends it to cases 2-5.
"""
# cspell:ignore goldens xtest ulps rtol allclose adoc morphatic pytestmark vitest vite addopts norecursedirs testpaths bautotests ARCSEC basedpyright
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
# A fixture is test DATA under a fixture-ish directory, any snapshot file, or a
# goldens.json (armilla's export digests).
# Everything in such a directory counts, binary data included (swephrs's .se1
# ephemeris files), except the README files and generator sources that live
# alongside the data.
FIXTURE_DIR = re.compile(r"(^|/)(fixtures?|testdata|test-data|__snapshots__|snapshots|goldens?)/|(^|/)tests?/data/|(^|/)goldens?\.json$")
NOT_FIXTURE = re.compile(
    r"\.(md|markdown|rst|adoc|py|rs|[cm]?[jt]sx?|go|rb|java|kt|kts|scala|groovy|sh|bash|ps1|c|h|cc|cpp|hpp)$"
    r"|(^|/)(README|LICENSE|NOTICE)[^/]*$|(^|/)\.gitattributes$|(^|/)\.gitignore$",
    re.I,
)


class _Fixture:
    @staticmethod
    def search(path: str) -> bool:
        return bool(path.endswith(".snap") or (FIXTURE_DIR.search(path) and not NOT_FIXTURE.search(path)))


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
# pyproject.toml tables that only configure a linter or type checker. An
# `exclude` there picks what gets linted, not which tests run (#42).
LINT_TABLE = re.compile(r"tool\.(ruff|mypy|pyright|basedpyright|black|isort)(\.|$)")
TOML_HEADER = re.compile(r"\s*\[\[?\s*([\w.-]+)\s*\]\]?\s*(?:#.*)?$")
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
# Test bounds where SMALLER is stricter, like a tolerance: *_BAND, *_CEILING,
# UPPER_BOUND. Test vocabulary only: in source, a band is domain data (a
# chart's ring band in armilla).
UPPER_NAME = re.compile(r"(?i)band|ceiling|upper_?bound|max_?bound|(?<!lower_)(?<!min_)(?<!lower)(?<!min)bound")
# Test bounds where LARGER is stricter: FLOOR_* (how many parity rows must
# execute), MIN_ROWS / minRows, LOWER_BOUND. Lowering one is the weakening.
FLOOR_NAME = re.compile(r"(?i)floor|lower_?bound|min_?bound|^min_|_min$|^min(?=[A-Z])")
# Coverage floors, checked in every file (CI workflows, Cargo/pyproject
# config, vitest/jest config, plinth/coverage-floor).
COVERAGE_FLOOR = re.compile(
    r"(?i)(?:--)?(?:cov-)?fail[-_]under(?:[-_](?:lines|branches|functions|regions))?\b\s*[= ]\s*['\"]?\d"
    r"|\bcoverageThreshold\b"
)
COVERAGE_CONFIG = re.compile(r"(^|/)(vitest|vite|jest)\.config\.[cm]?[jt]s$")
THRESHOLD_KEY = re.compile(r"\b(statements|branches|functions|lines|perFile)\s*:\s*\d")
COVERAGE_FLOOR_FILE = re.compile(r"(^|/)coverage-floor$")
# Assertion thresholds in tests. The operator says which way is looser.
ASSERT_LINE = re.compile(r"\bassert|\bexpect\s*\(|\bdebug_assert")
_OPERAND = r"(-?(?:\d[\d_]*\.?[\d_]*|\.\d[\d_]*)(?:e[-+]?\d+)?(?:_?[fiu](?:32|64))?(?![\w.])|[A-Za-z_][\w.]*)"
CMP = re.compile(r"([\w.()\[\]]+)\s*(>=|<=|>|<)\s*" + _OPERAND)
JS_CMP = re.compile(r"\.(toBeGreaterThanOrEqual|toBeGreaterThan|toBeLessThanOrEqual|toBeLessThan)\s*\(\s*" + _OPERAND + r"\s*\)")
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


def rust_code(source: str) -> str:
    """The source with its strings, char literals and comments blanked out, so
    a brace, quote or attribute inside one can't be taken for code. Newlines
    stay, so line numbers don't move."""
    out: list[str] = []
    pos = 0
    while m := RUST_LITERAL.search(source, pos):
        end = m.end()
        if m.group() == "/*":  # block comments nest
            depth = 1
            while depth and (c := BLOCK_COMMENT_EDGE.search(source, end)):
                depth += 1 if c.group() == "/*" else -1
                end = c.end()
            if depth:
                end = len(source)
        elif m.group("hashes") is not None:  # a raw string has no escapes
            close = '"' + m.group("hashes")
            at = source.find(close, end)
            end = len(source) if at < 0 else at + len(close)
        out += [source[pos : m.start()], re.sub(r"[^\n]", " ", source[m.start() : end])]
        pos = end
    return "".join(out) + source[pos:]


def closing(code: str, start: int, opener: str, closer: str) -> int:
    """The index of the bracket that closes the one at `start`, or the end."""
    depth = 0
    for i in range(start, len(code)):
        if code[i] == opener:
            depth += 1
        elif code[i] == closer:
            depth -= 1
            if depth == 0:
                return i
    return len(code)


def rust_test_lines(source: str) -> set[int]:
    """1-based numbers of the lines inside `#[cfg(test)] mod x { ... }`.

    A module ends at its matching `}`, not at the end of the file: armilla and
    morphemeris both have domain code after a test module. Without one, it
    runs to the end.
    """
    code = rust_code(source)
    inside: set[int] = set()
    for m in CFG_TEST.finditer(code):
        pos = m.end()
        while attr := RUST_ATTR.match(code, pos):  # more attributes before `mod`
            pos = closing(code, attr.end() - 1, "[", "]") + 1
        mod = RUST_MOD.match(code, pos)
        if not mod:
            continue  # the attribute was on a fn, a use, a `mod x;` ...
        end = closing(code, mod.end() - 1, "{", "}")
        first = code.count("\n", 0, mod.start("item")) + 1
        inside.update(range(first, code.count("\n", 0, end) + 2))
    return inside


def lint_table_lines(source: str) -> set[int]:
    """1-based numbers of the lines of a pyproject.toml that sit in a linter's
    or type checker's table. A `[` line that isn't a plain header (a quoted
    key, an array element) ends the table, so doubt means "not a lint table"."""
    inside: set[int] = set()
    in_lint = False
    for n, line in enumerate(source.split("\n"), 1):
        if line.lstrip().startswith("["):
            m = TOML_HEADER.match(line)
            in_lint = bool(m and LINT_TABLE.match(m.group(1)))
        elif in_lint:
            inside.add(n)
    return inside


def runner_config_added(path: str, d: dict) -> list[str]:
    """The added lines of a runner config that could choose which tests run."""
    if not path.endswith("pyproject.toml") or not any(RUNNER_SELECTION.search(l) for l in d["added"]):
        return d["added"]
    lint = lint_table_lines(git("cat-file", "blob", d["blobs"][1]))
    return [
        line
        for (_removed, added), (_old, new) in zip(d["hunks"], d["starts"])
        for n, line in enumerate(added, new)
        if n not in lint
    ]


def parse_diff(diff: str) -> dict[str, dict]:
    """{path: {"added": [...], "removed": [...], "blobs": (old, new),
    "hunks": [(removed, added), ...], "starts": [(old line, new line), ...]}}"""
    files: dict[str, dict] = {}
    cur: dict | None = None
    in_header = False
    hunk_removed: list[str] = []
    hunk_added: list[str] = []
    start = (0, 0)
    blobs = ("", "")

    def close_hunk() -> None:
        if cur is not None and (hunk_removed or hunk_added):
            cur["hunks"].append((list(hunk_removed), list(hunk_added)))
            cur["starts"].append(start)
        hunk_removed.clear()
        hunk_added.clear()

    for line in diff.splitlines():
        if line.startswith("diff --git "):
            close_hunk()
            cur, in_header, blobs = None, True, ("", "")
            continue
        if in_header:
            if m := BLOBS.match(line):
                blobs = (m.group(1), m.group(2))
            if line.startswith("+++ "):
                path = line[4:].rstrip("\t")
                if path != "/dev/null":
                    path = path[2:] if path.startswith("b/") else path
                    cur = files.setdefault(path, {"added": [], "removed": [], "hunks": [], "starts": [], "blobs": blobs})
                continue
            if line.startswith("@@"):
                in_header = False
            else:
                continue
        if cur is None:
            continue
        if line.startswith("@@"):
            close_hunk()
            if m := HUNK.match(line):
                start = (int(m.group(1)), int(m.group(2)))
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


def guarded_kind(path: str, line: str, in_test_path: bool) -> str | None:
    """'tol' (smaller is stricter), 'floor' (larger is stricter) or None."""
    stripped = line.lstrip()
    if stripped.startswith(COMMENT_PREFIXES):
        return None
    if COVERAGE_FLOOR_FILE.search(path) and NUMBER.search(line):
        return "floor"
    if COVERAGE_FLOOR.search(line) or (COVERAGE_CONFIG.search(path) and THRESHOLD_KEY.search(line)):
        return "floor"
    const_rx = TOLERANCE_CONST if in_test_path else TOLERANCE_CONST_UPPER
    m = ASSIGNED_NAME.search(line)
    if m:
        # An assignment counts when the NAME is guarded (MAX_TOL, FLOOR_X,
        # SWEEP_CEILING) — not when one merely appears among the inputs
        # (`const dec = declination(lon, lat, eps)`).
        name = m.group(1)
        if re.search(r"(?i)fail_?under", name):
            return "floor"
        if (const_rx.search(line) or in_test_path) and TOLERANCE_NAME.search(name):
            return "tol"
        if in_test_path and FLOOR_NAME.search(name):
            return "floor"
        if in_test_path and UPPER_NAME.search(name):
            return "tol"
        return None
    return "tol" if in_test_path and TOLERANCE_WORD.search(line) else None


def guarded_changes(path: str, hunks: list[tuple[list[str], list[str]]], in_test_path: bool) -> list[str]:
    """Pair guarded lines by the name they assign (so an inserted comment
    can't shift the pairing), else by position within the hunk."""
    out = []
    for removed, added in hunks:
        r_g = [(l, k) for l in removed if (k := guarded_kind(path, l, in_test_path))]
        a_g = [(l, k) for l in added if (k := guarded_kind(path, l, in_test_path))]
        if not r_g or not a_g:
            continue
        by_name_r = {m.group(1): (l, k) for l, k in r_g if (m := ASSIGNED_NAME.search(l))}
        by_name_a = {m.group(1): (l, k) for l, k in a_g if (m := ASSIGNED_NAME.search(l))}
        pairs = [(by_name_r[n], by_name_a[n]) for n in by_name_r if n in by_name_a]
        unnamed_r = [x for x in r_g if not ASSIGNED_NAME.search(x[0])]
        unnamed_a = [x for x in a_g if not ASSIGNED_NAME.search(x[0])]
        pairs += list(zip(unnamed_r, unnamed_a))
        for (old, kind), (new, _) in pairs:
            a, b = NUMBER.findall(code_part(old)), NUMBER.findall(code_part(new))
            if a == b or stricter(a, b, kind):
                continue
            what = "floor lowered or changed" if kind == "floor" else "tolerance loosened or changed"
            out.append(f"{path}: {what}: {old.strip()[:60]!r} -> {new.strip()[:60]!r}")
    return out


def assertion_changes(path: str, hunks: list[tuple[list[str], list[str]]]) -> list[str]:
    """An assertion's threshold loosened: `>= FLOOR_X` -> `>= 0`,
    `>= 100` -> `>= 10`, `< 1e-9` -> `< 1e-3`, toBeGreaterThan(5) -> (1)."""
    out = []

    def parts(line: str) -> tuple[str, str, str] | None:
        if line.lstrip().startswith(COMMENT_PREFIXES) or not ASSERT_LINE.search(line):
            return None
        if m := JS_CMP.search(line):
            op = ">=" if "Greater" in m.group(1) else "<="
            return (line[: m.start()].strip(), op, m.group(2))
        if m := CMP.search(line):
            if m.group(2) in ("<", ">") and "<" in line and ">" in line:
                return None  # generics, not a comparison
            return (m.group(1), ">=" if ">" in m.group(2) else "<=", m.group(3))
        return None

    for removed, added in hunks:
        r_p = [(l, p) for l in removed if (p := parts(l))]
        a_p = [(l, p) for l in added if (p := parts(l))]
        for (old, (lhs, op, rhs)), (new, (lhs2, op2, rhs2)) in zip(r_p, a_p):
            if lhs != lhs2 or op != op2 or rhs == rhs2:
                continue
            x, y = to_float(rhs), to_float(rhs2)
            if y is None:
                continue  # new bound is a name: can't tell, and refactors do this
            looser = x is None or (y < x if op == ">=" else y > x)
            if looser:
                out.append(f"{path}: assertion threshold loosened: {old.strip()[:60]!r} -> {new.strip()[:60]!r}")
    return out


# Finding Rust's test modules and the diff lines that fall inside them.
CFG_TEST = re.compile(r"#\[cfg\(\s*(?:test|all\(\s*test\s*,[^\]]*\))\s*\)\]")
RUST_ATTR = re.compile(r"\s*#\[")
RUST_MOD = re.compile(r"\s*(?P<item>(?:pub(?:\([^)]*\))?\s+)?mod\s+\w+\s*\{)")
# Ordinary strings are matched whole, so a quote that ends one (`"r"`) is never
# read as the start of a raw string. A lifetime ('a) has no closing quote.
RUST_LITERAL = re.compile(
    r"""//[^\n]*|/\*|\b[bc]?r(?P<hashes>\#*)"|"(?:\\.|[^"\\])*"|'(?:\\(?:u\{[^}]*\}|x..|.)|[^'\\\n])'""", re.S
)
BLOCK_COMMENT_EDGE = re.compile(r"/\*|\*/")
BLOBS = re.compile(r"index ([0-9a-f]+)\.\.([0-9a-f]+)")
HUNK = re.compile(r"@@ -(\d+)(?:,\d+)? \+(\d+)")

TRAILING_COMMENT = re.compile(r"\s+(?://|#(?!\[)).*$")


def code_part(line: str) -> str:
    """The line without a trailing comment, whose numbers
    (`// 5 dates x 5 lats x 23 systems`) are not the value."""
    return TRAILING_COMMENT.sub("", line)


def to_float(lit: str) -> float | None:
    try:
        return float(re.sub(r"_?[fiu](32|64)$", "", lit, flags=re.I).replace("_", ""))
    except ValueError:
        return None


def stricter(old: list[str], new: list[str], kind: str) -> bool:
    """Every number moved in the strict direction or stayed: a smaller
    tolerance, a larger floor. Anything not comparable number-for-number
    counts as a change."""
    if len(old) != len(new) or not old:
        return False
    pairs = [(to_float(x), to_float(y)) for x, y in zip(old, new)]
    if any(x is None or y is None for x, y in pairs):
        return False
    if kind == "floor":
        return all(y >= x for x, y in pairs)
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
        elif s in ("M", "T") and FIXTURE_PATH.search(new):
            # From name-status, not the diff: a binary fixture has no +/- lines.
            problems.append(f"{new}: fixture/snapshot edited")

    for path, d in files.items():
        st = status.get(path, "M")
        ext = ext_of(path)
        if FIXTURE_PATH.search(path) and st in ("M", "T"):
            continue  # reported from name-status above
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
            for line in runner_config_added(path, d):
                if RUNNER_SELECTION.search(line) and not line.lstrip().startswith(("#", "//")):
                    problems.append(f"{path}: changes which tests run: {line.strip()[:80]}")
        if path.endswith("package.json"):
            old_scripts = [l.strip().rstrip(",") for l in d["removed"] if PKG_TEST_SCRIPT.search(l)]
            new_scripts = [l.strip().rstrip(",") for l in d["added"] if PKG_TEST_SCRIPT.search(l)]
            if old_scripts and old_scripts != new_scripts:
                problems.append(f"{path}: test script changed: {old_scripts[0][:60]} -> {(new_scripts or ['(removed)'])[0][:60]}")
        # Tolerance words (orb, delta, precision...) and band / floor names
        # are test vocabulary only under a test path or in a Rust test module;
        # in other Rust source they are domain data (an aspect's orb).
        # Tolerance *constants* and coverage floors are checked everywhere.
        in_test_path = bool(TEST_PATH.search(path)) and not DOC_EXT.search(path)
        problems += guarded_changes(path, d["hunks"], in_test_path)
        if in_test_path:
            problems += assertion_changes(path, d["hunks"])
        elif path.endswith(".rs"):
            test_hunks = rust_test_hunks(d)
            problems += guarded_changes(path, test_hunks, True)
            problems += assertion_changes(path, test_hunks)
    return list(dict.fromkeys(problems))


def rust_test_hunks(d: dict) -> list[tuple[list[str], list[str]]]:
    """A Rust source file's hunks, cut down to the lines in its test modules.
    Each side is located in its own version of the file."""
    if not any(removed and added for removed, added in d["hunks"]):
        return []  # nothing was edited in place, so nothing to compare
    old, new = (rust_test_lines(git("cat-file", "blob", sha)) for sha in d["blobs"])
    return [
        (
            [l for i, l in enumerate(removed, o) if i in old],
            [l for i, l in enumerate(added, n) if i in new],
        )
        for (removed, added), (o, n) in zip(d["hunks"], d["starts"])
    ]


def in_merge() -> bool:
    return subprocess.run(
        ["git", "rev-parse", "-q", "--verify", "MERGE_HEAD"], capture_output=True
    ).returncode == 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["--range"] and len(argv) == 2:
        rng = argv[1]
        diff = git("diff", "-U0", "--full-index", "--no-color", "-M", rng)
        name_status = git("diff", "--name-status", "-M", rng)
        messages = git("log", "--format=%B", rng.replace("...", ".."))
        where = f"a commit in {rng}"
    elif len(argv) == 1:
        # Merging main into a branch brings in changes their own commits
        # already explained; the PR's CI range check still covers this branch.
        if in_merge():
            return 0
        diff = git("diff", "--cached", "-U0", "--full-index", "--no-color", "-M")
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
