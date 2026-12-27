#!/usr/bin/env bash
#
# setup-github.sh — configure GitHub repo settings and branch protection.
#
# Run after `gh repo create` (or the first push that creates the remote), and
# again whenever the standards change: every step is idempotent.
#
# What it does:
#   - Sets merge strategy: squash-only (two-tier repos also keep merge commits,
#     for promotions to main), auto-delete head branches, allow auto-merge
#     (Dependabot's green patch/minor PRs; see
#     .github/workflows/dependabot-auto-merge.yml)
#   - A squash commit takes its subject from the PR title and its body from the
#     PR's commit messages. GitHub's default uses the commit's own subject for a
#     one-commit PR, so a `feat!:` title could land as `feat:` and release as a
#     minor version (#65). Commit messages, not the PR description, because
#     that's where BREAKING CHANGE: and Test-Change: trailers are
#   - Creates the standard label set from .github/labels.json
#   - Supply chain (standards v1, morphatic/new-project-scaffold#9):
#       - Actions must be pinned to full commit SHAs (sha_pinning_required),
#         but only once every workflow is, on this checkout and on every
#         remote branch (the setting is repo-wide); otherwise skipped
#       - Default GITHUB_TOKEN is read-only. "Allow GitHub Actions to create
#         and approve pull requests" is switched ON when release-please is set
#         up and runs on the default token (no RELEASE_PLEASE_TOKEN secret),
#         because it can't open its release PR without it; otherwise the
#         setting is left as it is
#       - A ruleset stops release tags (v*, *-v*) being deleted or moved
#       - A `release` environment (publishing) and, for two-tier apps, a
#         `production` environment (deploys), each requiring your approval.
#         GitHub refuses that rule on private repos below Enterprise; the
#         step is then reported as not applied, and the environment asks nobody
#       - Free security features: Dependabot alerts and security updates
#         everywhere; secret scanning + push protection on public repos.
#         Paid features on private repos are NOT enabled: check the cost first.
#   Each hardening step is best-effort: a step your plan doesn't support is
#   reported and skipped, never fatal.
#   - For two-tier repos: sets default branch to develop, protects main + develop
#   - For trunk-only repos (--trunk-only): sets default branch to main, protects
#     main only. Stops before changing anything if the current default branch
#     has commits main lacks
#   - Protected branches require:
#       - PR merge (no direct pushes)
#       - Status check "CI (required check)" passing
#       - No force pushes, no deletions
#       - No exceptions for admins (prevents `--admin` bypass)
#       - `main` in a trunk-only repo and `develop`: squash merges, linear
#         history, and an up-to-date branch before merge
#       - `main` in a two-tier repo: MERGE COMMITS only, and neither of the
#         other two. A squashed promotion never becomes part of develop's
#         history, so the next one conflicts; and a promotion's merge commit is
#         never in develop, so "up to date" would block every later one (#56)
#   Trunk-only repos use classic branch protection. Two-tier repos use rulesets
#   ("Protect main", "Protect develop"), the only kind that can set the merge
#   method per branch. An existing ruleset of that name is replaced, bypass list
#   included, and a branch's classic protection is removed once its ruleset is
#   active, because both would apply.
#
# Prereqs:
#   - gh CLI authenticated (`gh auth status`)
#   - Remote exists on GitHub
#   - If two-tier: a `develop` branch has been pushed at least once
#   - If the repo is PRIVATE: the account/org must be on GitHub Pro/Team or
#     higher. Branch protection is unavailable on Free-plan private repos.
#     Public repos get protection on any plan.
#
# Usage:
#   bash .github/setup-github.sh                # two-tier (default)
#   bash .github/setup-github.sh --trunk-only   # main only
#   bash .github/setup-github.sh --dry-run      # print what would change
#   bash .github/setup-github.sh --labels-only  # just (re)apply the labels
#
# Safe to re-run: every step is idempotent.
#
# Platform notes:
#   - On Git Bash / MSYS2 on Windows, leading slashes in `gh api` path
#     arguments are auto-rewritten to Windows paths (e.g. /repos/... becomes
#     C:/Program Files/Git/repos/...). This script sets MSYS_NO_PATHCONV=1
#     to suppress that, and also writes its `gh api` paths without a leading
#     slash so the script works regardless of the env var.

set -euo pipefail

# Disable MSYS path conversion so `gh api` arguments aren't rewritten on
# Git Bash for Windows. Harmless on macOS/Linux.
export MSYS_NO_PATHCONV=1

TRUNK_ONLY=0
DRY_RUN=0
LABELS_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --trunk-only) TRUNK_ONLY=1 ;;
    --dry-run) DRY_RUN=1 ;;
    --labels-only) LABELS_ONLY=1 ;;
    -h|--help)
      sed -n '2,/^$/p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *) echo "setup-github.sh: unknown arg: $arg" >&2; exit 2 ;;
  esac
done

if ! command -v jq >/dev/null 2>&1; then
  echo "jq not found (needed to read .github/labels.json). Install it, then retry." >&2
  exit 1
fi

if ! command -v gh >/dev/null 2>&1; then
  echo "gh CLI not found. Install from https://cli.github.com/ then retry." >&2
  exit 1
fi

OWNER_REPO=$(gh repo view --json nameWithOwner -q .nameWithOwner)
VISIBILITY=$(gh repo view --json visibility -q .visibility)
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
echo "Configuring $OWNER_REPO ($VISIBILITY)$([[ $DRY_RUN -eq 1 ]] && echo ' — DRY RUN, nothing changes') ..."
echo ""

# run: execute a mutating command, or print it under --dry-run.
run() {
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "  [dry-run] $*"
    return 0
  fi
  "$@"
}

# try: a best-effort hardening step. Reports failure (e.g. a feature your
# plan doesn't include) and carries on.
try() {
  local what="$1"; shift
  local err
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "  [dry-run] $what: $*"
    [[ -n "${BODY:-}" ]] && echo "$BODY" | sed 's/^/      /'
    return 0
  fi
  if err=$("$@" 2>&1 >/dev/null); then
    echo "  ✓ $what"
  else
    echo "  ⚠ $what: not applied — $(echo "$err" | tail -n1)" >&2
  fi
}

apply_labels() {
  echo "→ Applying the standard labels (.github/labels.json) ..."
  local file="$SCRIPT_DIR/labels.json"
  if [[ ! -f "$file" ]]; then
    echo "  ⚠ $file not found; labels skipped." >&2
    return 0
  fi
  # --force makes re-runs idempotent and standardizes color/description.
  # Label names are case-insensitive on GitHub, so a variant spelling
  # (morphemeris's `Not4AI`) is renamed to the standard one first.
  local existing name color desc found
  existing=$(gh label list --repo "$OWNER_REPO" --limit 200 --json name --jq '.[].name' 2>/dev/null | tr -d '\r' || true)
  while IFS=$'\t' read -r name color desc; do
    [[ -z "$name" ]] && continue
    found=$(awk -v n="$name" 'tolower($0) == tolower(n) { print; exit }' <<<"$existing")
    if [[ -n "$found" && "$found" != "$name" ]]; then
      try "rename label $found -> $name" gh label edit "$found" --repo "$OWNER_REPO" --name "$name"
    fi
    try "label $name" gh label create "$name" --repo "$OWNER_REPO" --color "$color" --description "$desc" --force
  done < <(jq -r '.[] | [.name, .color, .description] | @tsv' < "$file" | tr -d '\r')
}

if [[ $LABELS_ONLY -eq 1 ]]; then
  apply_labels
  exit 0
fi

# branch_exists: returns 0 if the named branch exists on the remote.
branch_exists() {
  local branch="$1"
  gh api "repos/$OWNER_REPO/branches/$branch" >/dev/null 2>&1
}

# Trunk-only means `main` is the default branch: release-please, Dependabot and
# scheduled workflows all follow the default, so a leftover `develop` would
# keep them. Runs before anything is changed, because the step below turns
# merge commits off and the promotion to main needs one (#42).
if [[ $TRUNK_ONLY -eq 1 ]]; then
  default_branch=$(gh repo view "$OWNER_REPO" --json defaultBranchRef -q .defaultBranchRef.name | tr -d '\r')
  if [[ -n "$default_branch" && "$default_branch" != "main" ]]; then
    # stdout and stderr stay apart: on an HTTP error gh prints the response
    # body to stdout, which is not a commit count (#54).
    compare_err=$(mktemp)
    if ! ahead=$(gh api "repos/$OWNER_REPO/compare/main...$default_branch" --jq .ahead_by 2>"$compare_err"); then
      echo "✗ --trunk-only: couldn't compare the default branch '$default_branch' with main. Nothing was changed." >&2
      main_err=$(gh api "repos/$OWNER_REPO/branches/main" 2>&1 >/dev/null) || true
      if grep -q "HTTP 404" <<<"$main_err"; then
        echo "  $OWNER_REPO has no 'main' branch. Create it from '$default_branch' (or rename that" >&2
        echo "  branch to main), then re-run this script." >&2
      else
        sed 's/^/  /' "$compare_err" >&2
      fi
      rm -f "$compare_err"
      exit 1
    fi
    rm -f "$compare_err"
    ahead=$(tr -d '\r' <<<"$ahead")
    if [[ "$ahead" != "0" ]]; then
      echo "✗ --trunk-only, but the default branch is '$default_branch' and main doesn't contain" >&2
      echo "  all of it ($ahead commits missing). Nothing was changed." >&2
      echo "  First merge '$default_branch' into main with a MERGE COMMIT, not a squash: a squash" >&2
      echo "  leaves the release tags outside main's history and confuses release-please." >&2
      echo "  Then re-run this script. Full order: /standards-sync, \"Moving to trunk-only\"." >&2
      exit 1
    fi
    echo "→ Setting default branch to main (was $default_branch, fully merged) ..."
    run gh repo edit "$OWNER_REPO" --default-branch main
  fi
fi

if [[ $TRUNK_ONLY -eq 1 ]]; then
  MERGE_COMMITS=false
  echo "→ Setting merge strategy: squash-only, auto-delete head branches, allow auto-merge ..."
else
  # The rulesets below decide which branch takes which.
  MERGE_COMMITS=true
  echo "→ Setting merge strategy: squash, plus merge commits for promotions to main; auto-delete head branches, allow auto-merge ..."
fi
run gh repo edit "$OWNER_REPO" \
  --enable-squash-merge \
  --enable-merge-commit=$MERGE_COMMITS \
  --enable-rebase-merge=false \
  --delete-branch-on-merge
try "squash commits: PR title, then the commit messages" \
  gh api --method PATCH "repos/$OWNER_REPO" -f squash_merge_commit_title=PR_TITLE -f squash_merge_commit_message=COMMIT_MESSAGES
try "allow auto-merge (Dependabot's green patch/minor PRs)" \
  gh repo edit "$OWNER_REPO" --enable-auto-merge

apply_labels

echo "→ Supply chain: Actions settings ..."
# Enforcing SHA pins fails every workflow that still uses a tag (`@v4`), so
# only switch it on once every `uses:` in this repo is a 40-char SHA (or a
# local ./ action). Pin first: python3 ~/dev/new-project-scaffold/tools/pin_actions.py .github/workflows/*.yml
#
# The setting is repo-wide: a long-lived branch with its own workflows (a
# frozen legacy/1.x with a tag-pinned publish.yml) would stop running too, so
# remote branches are scanned as well as this checkout. Branches with an open
# PR (Dependabot's included) are skipped: their PR runs use the workflows of
# the merge with the base branch, which are pinned once the base is.
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
# git runs from inside the repo, not with `-C <path>`: MSYS_NO_PATHCONV (set
# above) stops Git Bash converting a /c/... path for the native git.exe.
repo_git() { (cd "$REPO_ROOT" && git "$@"); }
count_unpinned() {
  { grep -hE '^[[:space:]]*(-[[:space:]]+)?uses:' || true; } \
    | { grep -vE 'uses:[[:space:]]*(\./|docker://|[^@[:space:]]+@[0-9a-f]{40}([[:space:]]|$))' || true; } \
    | wc -l | tr -d ' '
}
unpinned=$(cat "$REPO_ROOT"/.github/workflows/*.y*ml 2>/dev/null | count_unpinned)
other_unpinned=()
if repo_git fetch --quiet --prune origin 2>/dev/null; then
  current=$(repo_git branch --show-current 2>/dev/null || true)
  pr_heads=$(gh pr list --repo "$OWNER_REPO" --state open --limit 500 --json headRefName --jq '.[].headRefName' 2>/dev/null | tr -d '\r' || true)
  while IFS= read -r ref; do
    [[ -z "$ref" || "$ref" == "origin/HEAD" || "$ref" == "origin" || "$ref" == "origin/$current" ]] && continue
    grep -qxF "${ref#origin/}" <<<"$pr_heads" && continue
    n=$(repo_git ls-tree --name-only "$ref" .github/workflows/ 2>/dev/null \
      | grep -E '\.ya?ml$' | while IFS= read -r f; do repo_git show "$ref:$f"; done | count_unpinned)
    [[ "$n" != "0" ]] && other_unpinned+=("${ref#origin/} ($n)")
  done < <(repo_git for-each-ref --format='%(refname:short)' refs/remotes/origin | tr -d '\r')
else
  echo "  ⚠ couldn't fetch origin, so other branches' workflows weren't checked for unpinned actions." >&2
fi
if [[ "$unpinned" == "0" && ${#other_unpinned[@]} -eq 0 ]]; then
  try "require actions pinned to full commit SHAs (all branches)" \
    gh api --method PUT "repos/$OWNER_REPO/actions/permissions" \
      -F enabled=true -f allowed_actions=all -F sha_pinning_required=true
else
  echo "  ⚠ SHA-pinning enforcement skipped: it applies to every branch, and enforcing now"
  echo "     would stop workflows that use an unpinned \`uses:\` reference:"
  [[ "$unpinned" != "0" ]] && echo "       - this checkout: $unpinned"
  for b in "${other_unpinned[@]}"; do echo "       - branch $b"; done
  echo "     Pin them on each branch (tools/pin_actions.py in new-project-scaffold), push,"
  echo "     then re-run this script. A branch nobody needs can be deleted instead."
fi
# The default token becomes read-only. can_approve_pull_request_reviews is the
# "Allow GitHub Actions to create and approve pull requests" setting:
# release-please can't open its release PR on the default token without it.
# Scripts before standards v1 turned it off, so it is switched on here when
# release-please is configured and has no RELEASE_PLEASE_TOKEN secret. In every
# other case the current value is sent back unchanged.
can_approve=$(gh api "repos/$OWNER_REPO/actions/permissions/workflow" \
  --jq '.can_approve_pull_request_reviews' 2>/dev/null | tr -d '\r' || true)
if [[ -f "$REPO_ROOT/.github/release-please-config.json" ]]; then
  if ! secrets=$(gh secret list --repo "$OWNER_REPO" --json name --jq '.[].name' 2>/dev/null); then
    echo "  ⚠ couldn't list repo secrets, so the release-please PR setting was left as it is ($can_approve)." >&2
  elif grep -qx RELEASE_PLEASE_TOKEN <<<"$(tr -d '\r' <<<"$secrets")"; then
    echo "  - release-please uses RELEASE_PLEASE_TOKEN; Actions PR setting left as it is ($can_approve)."
  else
    [[ "$can_approve" != "true" ]] && echo "  - release-please runs on the default token: allowing Actions to create pull requests."
    can_approve=true
  fi
fi
if [[ "$can_approve" == "true" || "$can_approve" == "false" ]]; then
  try "default GITHUB_TOKEN read-only (Actions may create PRs: $can_approve)" \
    gh api --method PUT "repos/$OWNER_REPO/actions/permissions/workflow" \
      -f default_workflow_permissions=read -F can_approve_pull_request_reviews="$can_approve"
else
  try "default GITHUB_TOKEN read-only" \
    gh api --method PUT "repos/$OWNER_REPO/actions/permissions/workflow" \
      -f default_workflow_permissions=read
fi

echo "→ Supply chain: protect release tags ..."
TAG_RULESET='{
  "name": "Protect release tags",
  "target": "tag",
  "enforcement": "active",
  "conditions": { "ref_name": { "include": ["refs/tags/v*", "refs/tags/*-v*"], "exclude": [] } },
  "rules": [
    { "type": "deletion" },
    { "type": "non_fast_forward" },
    { "type": "update", "parameters": { "update_allows_fetch_and_merge": false } }
  ]
}'
RULESETS_READ=1
if rulesets_json=$(gh api "repos/$OWNER_REPO/rulesets" 2>/dev/null); then
  existing_ruleset=$(jq -r '.[] | select(.name == "Protect release tags") | .id' <<<"$rulesets_json" | head -n1 | tr -d '\r')
  if [[ -n "$existing_ruleset" ]]; then
    BODY="$TAG_RULESET" try "tag ruleset (updated)" gh api --method PUT "repos/$OWNER_REPO/rulesets/$existing_ruleset" --input - <<<"$TAG_RULESET"
  else
    BODY="$TAG_RULESET" try "tag ruleset (created)" gh api --method POST "repos/$OWNER_REPO/rulesets" --input - <<<"$TAG_RULESET"
  fi
else
  RULESETS_READ=0
  rulesets_json='[]'  # on an error, gh prints the response body to stdout
  echo "  ⚠ tag ruleset: rulesets aren't available for this repo (plan or permissions); skipped." >&2
fi

echo "→ Supply chain: approval environments ..."
REVIEWER_ID=$(gh api user --jq .id)
existing_envs=$(gh api "repos/$OWNER_REPO/environments" --jq '.environments[].name' 2>/dev/null | tr -d '\r' || true)
env_with_reviewer() {
  # Environment names are case-insensitive. A same-named environment created
  # by an integration (Vercel's "Production") is left alone.
  local found
  found=$(awk -v n="$1" 'tolower($0) == tolower(n) { print; exit }' <<<"$existing_envs")
  if [[ -n "$found" && "$found" != "$1" ]]; then
    echo "  ⚠ environment '$1': '$found' already exists (likely created by an integration such as Vercel); left unchanged." >&2
    return 0
  fi
  local body="{ \"reviewers\": [ { \"type\": \"User\", \"id\": $REVIEWER_ID } ], \"prevent_self_review\": false }"
  BODY="$body" try "environment '$1' (requires your approval)" \
    gh api --method PUT "repos/$OWNER_REPO/environments/$1" --input - <<<"$body"
}
env_with_reviewer release
if [[ $TRUNK_ONLY -eq 0 ]]; then
  env_with_reviewer production
fi

echo "→ Free security features ..."
try "Dependabot alerts" gh api --method PUT "repos/$OWNER_REPO/vulnerability-alerts"
try "Dependabot security updates" gh api --method PUT "repos/$OWNER_REPO/automated-security-fixes"
if [[ "$VISIBILITY" == "PUBLIC" ]]; then
  SEC_BODY='{ "security_and_analysis": { "secret_scanning": { "status": "enabled" }, "secret_scanning_push_protection": { "status": "enabled" } } }'
  BODY="$SEC_BODY" try "secret scanning + push protection" gh api --method PATCH "repos/$OWNER_REPO" --input - <<<"$SEC_BODY"
else
  echo "  - secret scanning / push protection: skipped on a private repo (a paid"
  echo "    feature there). Check the cost before enabling it (standards v1)."
fi

# protect_branch: applies classic branch protection (trunk-only repos).
# On Free-plan private repos the GitHub API returns 403 with a clear
# "Upgrade to GitHub Pro" message; the script surfaces that and keeps going
# so merge-strategy config is still applied.
protect_branch() {
  local branch="$1"
  if ! branch_exists "$branch"; then
    echo "  ⚠ Branch '$branch' does not exist on remote yet. Push it first, then re-run this script."
    return 0
  fi
  echo "→ Protecting $branch ..."
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "  [dry-run] PUT repos/$OWNER_REPO/branches/$branch/protection"
    return 0
  fi
  local stderr_file
  stderr_file=$(mktemp)
  if gh api --method PUT "repos/$OWNER_REPO/branches/$branch/protection" --input - >/dev/null 2>"$stderr_file" <<EOF
{
  "required_status_checks": {
    "strict": true,
    "contexts": ["CI (required check)"]
  },
  "enforce_admins": true,
  "required_pull_request_reviews": {
    "required_approving_review_count": 0,
    "dismiss_stale_reviews": true
  },
  "required_linear_history": true,
  "allow_force_pushes": false,
  "allow_deletions": false,
  "restrictions": null
}
EOF
  then
    rm -f "$stderr_file"
    echo "  ✓ $branch protected."
  else
    local err
    err=$(cat "$stderr_file")
    rm -f "$stderr_file"
    if echo "$err" | grep -qi "upgrade to github pro"; then
      echo "  ✗ $branch NOT protected: account/org is on GitHub Free and the repo is private." >&2
      echo "    Branch protection on private repos requires GitHub Pro or Team." >&2
      echo "    Options: (1) make the repo public, (2) upgrade the account/org plan," >&2
      echo "             (3) move the repo to a namespace that is already on Pro/Team." >&2
    else
      echo "  ✗ $branch protection failed:" >&2
      echo "$err" | sed 's/^/    /' >&2
    fi
  fi
}

# branch_ruleset <branch> <merge|squash>: the ruleset body. `squash` branches
# also need a linear history and an up-to-date PR; see the header for why a
# `merge` branch can't have either.
branch_ruleset() {
  jq -n --arg branch "$1" --arg method "$2" '
    ($method == "squash") as $squash
    | {
        name: "Protect \($branch)",
        target: "branch",
        enforcement: "active",
        bypass_actors: [],
        conditions: { ref_name: { include: ["refs/heads/\($branch)"], exclude: [] } },
        rules: ([
          { type: "deletion" },
          { type: "non_fast_forward" },
          { type: "pull_request", parameters: {
              required_approving_review_count: 0,
              dismiss_stale_reviews_on_push: true,
              require_code_owner_review: false,
              require_last_push_approval: false,
              required_review_thread_resolution: false,
              allowed_merge_methods: [$method] } },
          { type: "required_status_checks", parameters: {
              strict_required_status_checks_policy: $squash,
              do_not_enforce_on_create: false,
              required_status_checks: [{ context: "CI (required check)" }] } }
        ] + (if $squash then [{ type: "required_linear_history" }] else [] end))
      }'
}

ruleset_id() {
  jq -r --arg name "Protect $1" '.[] | select(.name == $name and .target == "branch") | .id' \
    <<<"${rulesets_json:-[]}" | head -n1 | tr -d '\r'
}

# apply_ruleset <branch> <merge|squash>: create or replace the branch's
# ruleset. Returns non-zero if it isn't active afterwards.
apply_ruleset() {
  local branch="$1" body id err
  body=$(branch_ruleset "$1" "$2")
  id=$(ruleset_id "$branch")
  local call=(gh api --method POST "repos/$OWNER_REPO/rulesets" --input -)
  if [[ -n "$id" ]]; then
    call=(gh api --method PUT "repos/$OWNER_REPO/rulesets/$id" --input -)
    local bypass
    bypass=$(gh api "repos/$OWNER_REPO/rulesets/$id" --jq '.bypass_actors | length' 2>/dev/null | tr -d '\r' || true)
    [[ "$bypass" =~ ^[1-9] ]] && echo "  - 'Protect $branch' lets $bypass actor(s) bypass it; the standard allows none, so that is removed."
  fi
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "  [dry-run] ${call[*]}"
    sed 's/^/      /' <<<"$body"
    return 0
  fi
  if err=$("${call[@]}" 2>&1 >/dev/null <<<"$body"); then
    echo "  ✓ $branch protected by ruleset 'Protect $branch' ($2 only)."
  else
    echo "  ✗ ruleset 'Protect $branch' not applied: $(tail -n1 <<<"$err")" >&2
    return 1
  fi
}

# protect_two_tier <branch> <merge|squash>: the ruleset, then the classic
# protection goes. Never the other way round: a branch must not be left with
# neither.
protect_two_tier() {
  local branch="$1"
  if ! branch_exists "$branch"; then
    echo "  ⚠ Branch '$branch' does not exist on remote yet. Push it first, then re-run this script."
    return 0
  fi
  echo "→ Protecting $branch ..."
  if ! apply_ruleset "$branch" "$2"; then
    echo "    Its classic branch protection, if any, was left as it was. Rulesets on a private" >&2
    echo "    repo require GitHub Pro or Team." >&2
    return 0
  fi
  local err
  if err=$(gh api "repos/$OWNER_REPO/branches/$branch/protection" 2>&1 >/dev/null); then
    try "$branch: classic branch protection removed (the ruleset replaces it)" \
      gh api --method DELETE "repos/$OWNER_REPO/branches/$branch/protection"
  elif ! grep -q "HTTP 404" <<<"$err"; then
    echo "  ⚠ $branch: couldn't read its classic protection — $(tail -n1 <<<"$err")" >&2
    echo "    If it has any, both now apply and PRs can't merge. Re-run this script." >&2
  fi
}

if [[ $TRUNK_ONLY -eq 1 ]]; then
  protect_branch main
  # A repo that was two-tier has a ruleset allowing only merge commits, which
  # are now off: no PR could merge.
  if [[ $RULESETS_READ -eq 0 ]]; then
    echo "  ⚠ couldn't check for a 'Protect main' ruleset. If this repo was two-tier, it still allows" >&2
    echo "    merge commits only and no PR can merge: re-run this script." >&2
  elif [[ -n "$(ruleset_id main)" ]]; then
    apply_ruleset main squash || true
  fi
else
  if branch_exists develop; then
    echo "→ Setting default branch to develop ..."
    run gh repo edit "$OWNER_REPO" --default-branch develop
  else
    echo "  ⚠ 'develop' branch not yet on remote. Push it, then re-run to set it as default."
  fi
  protect_two_tier main merge
  protect_two_tier develop squash
fi

echo ""
echo "Done."
echo ""
echo "Notes:"
echo "  - 'CI (required check)' is the aggregate gate in .github/workflows/ci.yml."
echo "    If you rename that job, update this script to match and re-run it."
echo "  - The 'Protect release tags' ruleset has no bypass list: to fix a bad tag, set"
echo "    its enforcement to disabled in Settings -> Rules, fix the tag, then re-enable."
if [[ $TRUNK_ONLY -eq 1 ]]; then
  echo "  - enforce_admins=true means YOU can't bypass these rules either."
  echo "    To disable temporarily: gh api -X DELETE repos/$OWNER_REPO/branches/<branch>/protection/enforce_admins"
else
  echo "  - Merge feature PRs into develop with a squash. Merge develop -> main, and release-please's"
  echo "    PRs, with a merge commit: gh pr merge <num> --merge"
  echo "  - The branch rulesets have no bypass list, so YOU can't bypass them either. To lift one"
  echo "    temporarily, set its enforcement to disabled in Settings -> Rules."
fi
