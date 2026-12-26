#!/usr/bin/env bash
#
# run-tests.sh — pre-push: run the project's test suite locally first.
#
# Standards v1 (AGENTS.md § Git): run every check locally before pushing, so
# CI only confirms what is already known. Detects the stack(s) present and
# runs each suite; a project with no stack yet passes trivially.
#
# A project whose definition of done is more than the default (swephrs runs
# its Swiss Ephemeris parity only with --all-features) puts its full test
# command in .github/test-command, a bash script the project owns (run with
# -e and pipefail, so any failing line fails the push); standards
# sync never touches it. When that file exists it runs instead of the
# detection below. Example:
#   cargo test --workspace --all-features --quiet
#
# Skip once (e.g. a push that only moves a branch pointer):
#   LEFTHOOK_EXCLUDE=tests git push ...

set -euo pipefail

# A manifest without its runner must fail loudly, never pass silently: a
# green push that ran no tests is the failure this hook exists to prevent.
need() {
  command -v "$1" >/dev/null 2>&1 && return 0
  echo "run-tests: this repo has $2 but '$1' is not on PATH, so its tests can't run." >&2
  echo "Install it, or skip once with: LEFTHOOK_EXCLUDE=tests git push ..." >&2
  exit 1
}

if [[ -f .github/test-command ]]; then
  echo "run-tests: .github/test-command"
  bash -e -o pipefail .github/test-command
  exit 0
fi

ran=0
if [[ -f package.json ]]; then
  has_test=$(python3 -c 'import json,sys; print("yes" if json.load(open("package.json", encoding="utf-8")).get("scripts", {}).get("test") else "")' 2>/dev/null || echo "")
  if [[ -n "$has_test" ]]; then
    need pnpm "a package.json test script"
    echo "run-tests: pnpm test"
    pnpm test
    ran=1
  fi
fi
if [[ -f Cargo.toml ]]; then
  need cargo "Cargo.toml"
  echo "run-tests: cargo test --workspace"
  cargo test --workspace --quiet
  ran=1
fi
if [[ -f pyproject.toml && -f uv.lock ]]; then
  need uv "pyproject.toml + uv.lock"
  echo "run-tests: uv run pytest"
  uv run pytest -q
  ran=1
fi
[[ $ran -eq 0 ]] && echo "run-tests: no test suite yet (no stack bootstrapped); nothing to run."
exit 0
