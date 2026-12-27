#!/usr/bin/env bash
#
# docs-only-push.sh — pre-push: hold back pushes that contain only docs.
#
# Standards v1 (AGENTS.md § Git): docs-only commits (Markdown only) stay
# local until code joins them, so CI doesn't run for a README tweak and the
# docs ride along with the next real change.
#
# Reads git's pre-push lines on stdin ("<local ref> <local sha> <remote ref>
# <remote sha>"). If every file changed in every ref being pushed is docs,
# refuses the push. Tags are ignored: they move no branch. Override for a push that really is docs-only and should
# go now:
#
#   DOCS_ONLY_PUSH=1 git push ...

set -euo pipefail

[[ "${DOCS_ONLY_PUSH:-0}" == "1" ]] && exit 0

zero="0000000000000000000000000000000000000000"
# Markdown only. Not all of plinth/: it also holds files CI reads, such as
# plinth/coverage-floor, and a change to one of those must reach CI.
is_docs() { [[ "$1" == *.md ]]; }

any_code=0
any_change=0
while read -r local_ref local_sha remote_ref remote_sha; do
  [[ -z "${local_sha:-}" || "$local_sha" == "$zero" ]] && continue   # deleting a ref
  [[ "$remote_ref" == refs/tags/* ]] && continue
  if [[ "$remote_sha" == "$zero" ]]; then
    # New branch: compare against where it forked from the default branch.
    base=$(git merge-base "$local_sha" origin/HEAD 2>/dev/null \
      || git merge-base "$local_sha" origin/main 2>/dev/null || true)
    [[ -z "$base" ]] && { any_code=1; continue; }   # can't tell: let it through
    range="$base..$local_sha"
  else
    range="$remote_sha..$local_sha"
  fi
  while IFS= read -r f; do
    [[ -z "$f" ]] && continue
    any_change=1
    if ! is_docs "$f"; then any_code=1; break; fi
  done < <(git diff --name-only "$range" 2>/dev/null || echo "__unknown__")
done

if [[ $any_change -eq 1 && $any_code -eq 0 ]]; then
  echo "docs-only-push: this push changes only docs (Markdown)."
  echo ""
  echo "Docs-only commits stay local until code joins them (AGENTS.md § Git),"
  echo "so CI doesn't run for docs alone. Keep committing; they'll go up with"
  echo "the next code change. To push now anyway:"
  echo ""
  echo "    DOCS_ONLY_PUSH=1 git push ..."
  exit 1
fi
exit 0
