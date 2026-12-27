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
# The suite runs on the files on disk, so it says something about a push only
# if the pushed commit is checked out. lefthook.yml passes git's pre-push lines
# on stdin ("<local ref> <local sha> <remote ref> <remote sha>"): pushing
# another commit is refused, and a push with no new commits (a deleted branch,
# a tag on pushed work) runs nothing.
#
# Skip once, and say why in the PR:
#   LEFTHOOK_EXCLUDE=tests git push ...

set -euo pipefail

# True if commit $1 isn't on a remote yet, or git can't tell.
is_new() {
  local found
  found=$(git rev-list -n 1 "$1" --not --remotes) || return 0
  [[ -n "$found" ]]
}

# No argument: run by hand, or by a lefthook.yml from before standards 3.0.2,
# which passes no lines. Then just run the suite.
if [[ $# -gt 0 ]]; then
  head=$(git rev-parse HEAD)
  test_head=0
  other=""      # refs whose new commits aren't the ones checked out
  tags=()
  while read -r _ local_sha remote_ref _; do
    [[ -z "${remote_ref:-}" ]] && continue
    # Skips deletions (all zeros) and tags on something other than a commit.
    commit=$(git rev-parse -q --verify "$local_sha^{commit}" 2>/dev/null) || continue
    is_new "$commit" || continue
    if [[ "$commit" == "$head" ]]; then
      test_head=1
    elif [[ "$remote_ref" == refs/tags/* ]]; then
      tags+=("$remote_ref $commit")
    else
      other="${other:+$other, }${remote_ref#refs/heads/}"
    fi
  done
  # An older tag is fine when the branch that contains it is pushed with it.
  for tag in ${tags[@]+"${tags[@]}"}; do
    if [[ $test_head -eq 1 ]] && git merge-base --is-ancestor "${tag#* }" "$head"; then continue; fi
    tag="${tag% *}"
    other="${other:+$other, }${tag#refs/tags/}"
  done

  if [[ -n "$other" ]]; then
    echo "run-tests: can't test this push: $other isn't what is checked out." >&2
    echo "" >&2
    echo "The tests run on the files on disk. Check it out first, then push it:" >&2
    echo "  git switch <branch> && git push origin <branch>" >&2
    exit 1
  fi
  if [[ $test_head -eq 0 ]]; then
    echo "run-tests: no new commits in this push; nothing to test."
    exit 0
  fi
fi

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
