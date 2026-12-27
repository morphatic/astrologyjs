#!/usr/bin/env bash
# Refuse pushes that change a protected branch (main, master, develop) on the
# remote, and pushes of commits made while one is checked out. Invoked by
# lefthook pre-push.
#
# Reads git's pre-push lines on stdin ("<local ref> <local sha> <remote ref>
# <remote sha>"), so `git push origin HEAD:main` from a feature branch is
# refused too. lefthook.yml must set `use_stdin: true` and the `files` line
# (without it lefthook skips this hook once the branch is pushed). GitHub's
# branch protection is the second line, but not for an account its ruleset lets
# through.
#
# Allowed from anywhere: tags, deleting an unprotected branch, and creating a
# protected branch the remote doesn't have yet (a new project's first push).
set -u

is_protected() { [[ "$1" =~ ^(main|master|develop)$ ]]; }

updates=""      # protected branches this push would change or delete
commits=0       # pushes commits to an unprotected branch
lines=0
if [[ ! -t 0 ]]; then
  while read -r _ local_sha remote_ref remote_sha; do
    [[ -z "${remote_ref:-}" ]] && continue
    lines=1
    [[ "$remote_ref" == refs/heads/* ]] || continue
    name="${remote_ref#refs/heads/}"
    if ! is_protected "$name"; then
      [[ "$local_sha" =~ ^0+$ ]] || commits=1
    elif [[ ! "$remote_sha" =~ ^0+$ ]]; then
      updates="${updates:+$updates, }$name"
    fi
  done
fi

branch=$(git symbolic-ref --short HEAD 2>/dev/null || echo "")

# No lines: nothing to push. But a lefthook.yml from before standards 3.0.1
# passes neither stdin nor an argument, and then the branch is all there is.
old_config=0
[[ $lines -eq 0 && $# -eq 0 ]] && old_config=1

if is_protected "$branch" && [[ -n "$updates" || $commits -eq 1 || $old_config -eq 1 ]]; then
  echo "Refusing push: current branch is protected ($branch)." >&2
  echo "" >&2
  echo "You shouldn't have local commits on $branch. If you do, the usual fix:" >&2
  echo "  git checkout -b fix/recover-branch  # move work onto a feature branch" >&2
  echo "  git checkout $branch" >&2
  echo "  git reset --hard origin/$branch     # resync with remote" >&2
  echo "" >&2
  echo "Then push the feature branch and open a PR:" >&2
  echo "  gh pr create --base $branch --fill" >&2
  exit 1
fi

if [[ -n "$updates" ]]; then
  echo "Refusing push: it changes a protected branch on the remote ($updates)." >&2
  echo "" >&2
  echo "Push your branch under its own name and open a PR instead:" >&2
  echo "  git push -u origin HEAD" >&2
  echo "  gh pr create --fill" >&2
  exit 1
fi

exit 0
