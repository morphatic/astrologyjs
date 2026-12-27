# Runbook: releasing and publishing astrologyjs

Moved out of `CLAUDE.md` on 2026-12-26 (#42). The **This project** section of `AGENTS.md` keeps one line
per topic and links here.
This is the detail: why the pipeline is shaped the way it is, what has broken before, and how to
recover. Read it before touching `.github/workflows/publish.yml`, `.github/release-please-config.json`
or a release PR.

## Pipeline

One workflow, `.github/workflows/publish.yml`, is the whole pipeline:

1. Land Conventional Commits on `main` (the commit-msg hook already enforces the format).
2. release-please maintains a release PR with the version bump and generated `CHANGELOG.md`.
3. Merging that PR tags the release **and publishes to npm in the same run**.

**Never publish from a laptop**, and never hand-edit `package.json` versions or `CHANGELOG.md`.

Publishing uses **npm trusted publishing (OIDC)**. There is no `NPM_TOKEN`: npm authenticates the
workflow itself against a trusted publisher configured on npmjs.com, so nothing expires, rotates, or
leaks, and provenance attestations are attached automatically.

The things this depends on, all easy to break:

- **The trusted publisher on npmjs.com** must name repository `morphatic/astrologyjs`, workflow
  `publish.yml` and environment `release`, with `npm publish` ticked as an allowed action.
  **Renaming the workflow file breaks releases.** Configurations created after 2026-05-20 require
  at least one allowed action, so leaving that box untouched is a publish failure. The environment
  must match the publish job's `environment: release`: the GitHub OIDC token carries it, and a
  mismatch fails the publish with an unhelpful 404.
- **"Allow GitHub Actions to create and approve pull requests" must stay on** (repo Settings →
  Actions → General; API field `can_approve_pull_request_reviews`). release-please runs on the
  default `GITHUB_TOKEN` and cannot open its release PR without it. #41's `setup-github.sh` turned
  it off on 2026-12-20; the standards v1 script leaves it alone, so it does not turn it back on.
- **The `release` environment requires Morgan's approval** before the publish job starts (standards
  v1). `.github/setup-github.sh` creates it. The job waits, visibly, at "Waiting for review".
- **Release and publish must stay in one workflow.** release-please creates the tag and release with
  the default `GITHUB_TOKEN`, and GitHub does not start workflow runs from `GITHUB_TOKEN` events, so
  a separate workflow on `push: tags` or `release: published` would never fire — silently, with no
  red run. Keeping both jobs here lets publish gate on release-please's own `release_created`
  output. Splitting them into a reusable workflow breaks it differently: npm validates the *calling*
  workflow's filename, so the called file's name is never what is checked.
- **The workflow upgrades npm before publishing**, because trusted publishing needs npm CLI ≥ 11.5.1
  and Node 22 ships npm 10.x. Removing that step produces an `ENEEDAUTH` failure that reads like a
  missing token. The version is pinned (standards v1: never `@latest` in a publish job) and bumped
  only by a reviewed commit. The publish job also uses no caches.
- **The publish step uses `npm publish`, not `pnpm publish`** — pnpm's OIDC support is unreliable
  across majors ([pnpm#11513](https://github.com/pnpm/pnpm/issues/11513)). Install, typecheck, lint,
  test, and build stay on pnpm.
- **pnpm's version comes from `packageManager` in `package.json`** (added 2026-12-26). Workflows give
  `pnpm/action-setup` no `version:` input: passing both fails with "Multiple versions of pnpm
  specified", and passing neither fails with "No pnpm version is specified".
- **The release job verifies every manifest version is tagged** (the standards' release guard,
  added for #29). A release that silently no-ops, as 2.0.0 and 2.0.1 did, now turns the run red.

A version number is spent permanently once published — npm does not allow replacing one — so before
the registry is touched the workflow runs the full gate, refuses outright if the version already
exists, and smoke-tests the packed tarball by installing and importing it. That last check exists
because 1.x's defining failure was a package that installed fine and did not work.

`workflow_dispatch` is the recovery hatch if a release is tagged but the publish fails. It is safe to
re-run: the republish guard makes it a no-op once the version is live.

## Approving the release PR's workflows is deliberate

Once branch protection is on, release-please's own pushes do not start workflow runs — GitHub does
not trigger workflows from `GITHUB_TOKEN` events — so CI on the release PR sits at
`action_required` with a "1 workflow awaiting approval" banner that names no workflow. Two ways
forward, both fine: click **Approve workflows to run**, or click **Update branch**, which pushes with
a human token and starts CI normally. Branch protection is `strict`, so the branch usually needs
updating anyway.

**Do not engineer this away.** Morgan has looked at it and wants it kept: it suppresses CI runs on a
release PR that is regenerated on every merge but not yet meant to ship, and it forces a human to
watch CI go green immediately before an irreversible publish. That is a ritual, not friction. The
same reasoning applies to any manual gate sitting in front of an action that cannot be taken back.

One banner is usually the `Dependabot auto-merge` workflow, which fires on every `pull_request` and
then skips, because its job is gated on `github.actor == 'dependabot[bot]'`. Approving it is
harmless and does nothing. It is not what gates the merge — the required context is
`CI (required check)`.

## If a release wedges

Symptom: the release PR merges, the workflow is green, and there is no tag, no GitHub release, and
no publish. The run says `There are untagged, merged release PRs outstanding - aborting`, alongside
`Expected 1 releases, only found 0` and `PR component: undefined does not match configured
component: astrologyjs`.

**That last line is the cause.** It wedged 2.0.0 and 2.0.1 identically, and an earlier version of
this section named the missing tag instead — the missing tag is a downstream symptom. The mechanism,
read out of release-please v17.6.0's `src/strategies/base.ts`:

- `BaseStrategy.buildRelease()` compares the merged PR's branch component against
  `getBranchComponent()`, and on mismatch does a bare `return` — no release, no error, no non-zero
  exit.
- `getBranchComponent()` is `this.component || getDefaultComponent()`, which **ignores**
  `include-component-in-tag`. `this.component` defaults to the `package.json` name, so it is always
  `astrologyjs`. (`getComponent()`, used for *tag* names, does honour the flag and returns `''` —
  which is why tags read `v2.0.1` and not `astrologyjs-v2.0.1`. Two methods, two answers.)
- `separate-pull-requests: false` enables the **Merge plugin** (`running plugin: Merge` in the log),
  which rebuilds the release PR on `release-please--branches--main` — a branch with no component
  segment. So the branch says `undefined` and the strategy says `astrologyjs`, forever.

Fixed by setting `separate-pull-requests: true` in `.github/release-please-config.json`. With one
package that still produces exactly one PR, and `include-component-in-tag: false` keeps tags as
`v<version>`. The PR title gains the version (`chore: release astrologyjs 2.0.2` rather than
`chore: release main`), which makes the version check below readable from the title alone.

The fix cannot rescue an already-wedged release: the merged PR's branch name is history and will
mismatch forever. Recover that one by hand, in order:

1. `gh release create v<version> --target <release commit> --notes-file <the new CHANGELOG section>`
2. Relabel the merged release PR `autorelease: pending` → `autorelease: tagged` (via
   `gh api -X DELETE/POST .../issues/<n>/labels`, since `gh pr edit` needs a `read:project` scope
   the local token lacks). Skipping this leaves release-please seeing outstanding work.
3. Publish with `workflow_dispatch`, since `release_created` never fired.

What the merge *does* get right is the version bump: `package.json`,
`.github/.release-please-manifest.json` and `CHANGELOG.md` are all correct on `main`.

Two red herrings, both of which cost time already. The `pullRequestTitlePattern miss the part of
'${component}'` warnings appear on every run in manifest mode and are **not** the problem; removing
the custom pattern changes nothing. Neither is the `commit could not be parsed` noise from 2016-era
commit messages — release-please logs one per unparseable commit and carries on.

## Getting the version right

release-please derives the version from commit messages, so the version is only as correct as the
messages that reached `main`.

**2.0.0 nearly shipped as 1.4.0.** PR #9 was titled `feat!: rebuild astrologyjs on the Morphemeris
API`, but it was merged as a *merge commit*, so only the branch's own commits landed — all `feat:`
and `fix:`, none marked breaking. release-please saw a minor bump and proposed 1.4.0 for a release
that is ESM-only, changes `Aspect.orb` semantics, and removes `Planet.symbol` and the `Chart`
constructor. Anyone on `^1.3.1` would have been upgraded into a rewrite without warning.

The root cause was that `.github/setup-github.sh` had not been run, so squash-only merging was not
enforced at the repo level and PR #9 landed as a merge commit. With squash merging the PR title
becomes the commit subject and the `!` survives. **This is fixed** — see below — so the specific
trap that produced it is closed, but the habits below still matter because a wrong version is only
free to fix before the release PR is merged.

Two habits that prevent a repeat:

- **Read the version on the release PR before merging it.** That PR is the checkpoint, and the
  proposed version is stated in its title and body. A wrong version there is free to fix; a wrong
  version on npm is permanent.
- To force a version regardless of what the commit history implies, land a commit on `main` whose
  **body** contains `Release-As: x.y.z` (case-insensitive). That is what corrected this one.

`.github/setup-github.sh --trunk-only` applies branch protection, merge strategy, labels, and
default-branch settings. It **was run on 2026-08-15**, and the settings are live: squash is the only
merge method (merge commits and rebase are both disabled), branches auto-delete on merge, and `main`
requires the `CI (required check)` status with `enforce_admins` on. Zero required reviewers, which is
correct for a single-maintainer repo — the human gate is Morgan's explicit approval, not GitHub's.

Two consequences worth knowing before you fight them:

- `enforce_admins` means `--admin` cannot bypass a red CI run. That is deliberate.
- Merge commits are no longer possible, and since standards 3.0.2 the script also makes a squash
  commit take its subject from the PR title (`squash_merge_commit_title=PR_TITLE`), so a title's
  `feat!` reaches `main`. Squash-only merging was not enough: under GitHub's default, a PR with one
  commit lands with that commit's own subject, as #17 and #55 did. To check the live setting:
  `gh api 'repos/{owner}/{repo}' --jq .squash_merge_commit_title`.

Since 2026-12-20 (#41) the script also sets the default workflow token to read-only and turns on
secret scanning with push protection, and both are live. Every workflow declares top-level
`permissions: contents: read`; a job that needs more (release-please, npm OIDC, Dependabot
auto-merge) asks for it at job level. Keep that shape when adding a workflow.

## Which Dependabot PRs merge themselves

**Patch and minor** updates, including grouped ones, once `CI (required check)` passes (standards
v1, morphatic/new-project-scaffold#9; until 2026-12-26 this repo auto-merged patch only). That
includes breaking npm `0.x` updates: the test suite decides, not the version number. Majors wait
for review. Failing PRs are consolidated by hand into one or two PRs rather than fixed one by one.
The workflow enables auto-merge only when Dependabot both opened the PR and triggered the run, and
only for the commit that run checked. If someone else pushes to the branch, the
`disable-on-foreign-push` job turns auto-merge off, and the PR then needs Morgan's approval like any
other. Dependabot waits 3 days after a release before
proposing it (`cooldown`), and pnpm refuses releases younger than 3 days (`minimumReleaseAge` in
`pnpm-workspace.yaml`). Security updates skip Dependabot's cooldown but not pnpm's: a security fix
younger than 3 days needs an explicit, reviewed `minimumReleaseAgeExclude: [<pkg>]` entry, never a
lowered global value.

Two things it depends on, both added to `setup-github.sh` and applied to the live repo on
2026-10-06 after #32 sat open: the repo's **Allow auto-merge** setting (without it every PR's
workflow fails with `Auto merge is not allowed for this repository`), and the `dependencies`/`npm`/
`github-actions` labels (Dependabot silently skips a label that does not exist).

The `audit` job runs in the required check only for PRs that change dependencies. New advisories on
`main` are reported by `audit-nightly.yml`, which opens or updates a `security` issue instead of
turning unrelated PRs red. (Before 2026-12-26 the daily audit was part of the required path, and
one new advisory blocked every PR, Dependabot's included.)

Refreshing the lockfile means `pnpm update --depth Infinity`; a bare `pnpm update` moves only
direct dependencies. `vite` is a direct devDependency for the same reason: it is a peer of
`vitest`, and pnpm will not move a peer-resolved package in the lockfile, so a vite advisory
otherwise stays put through every update and override.

## The `legacy/1.x` branch, and the second `publish.yml`

`legacy/1.x` is a frozen branch off `v1.3.1` carrying `astrologyjs@1.3.2`, a tombstone whose only
behavior is to throw an error explaining that 1.x is retired. It was published 2026-08-15. It is
never merged into `main` and shares no code, no toolchain, and no dependency tree with 2.x.

**There are two different files at `.github/workflows/publish.yml`.** `main`'s releases 2.x through
release-please. `legacy/1.x`'s publishes the 1.x tombstone by hand. They share a filename because
they have to: npm's trusted publisher names the workflow `publish.yml` and validates the filename of
the workflow that actually calls it, so `publish-legacy.yml` would not authenticate. They are told
apart by ref, and the legacy one's first step refuses to run unless `GITHUB_REF` is
`refs/heads/legacy/1.x`. Editing "the publish workflow" without checking which branch you are on is
the mistake this section exists to prevent.

Three things that were verified rather than assumed, so nobody has to re-derive them:

- **npm trusted publishing does not pin a branch.** The config names organization, repository,
  workflow filename, and optionally environment. `gh workflow run publish.yml --ref legacy/1.x`
  authenticates and attaches provenance normally.
- **`npm publish` moves `latest` to whatever was published most recently, ignoring semver.** A bare
  publish of 1.3.2 would have pointed every `npm install astrologyjs` at the tombstone and
  effectively unpublished 2.x. `--tag legacy` is load-bearing, and the workflow reads `latest`
  before and after and fails the run if it moved. Dist-tags do not affect range resolution, so
  `^1.3.1` still resolves to 1.3.2 — which is the entire point of shipping it.
- **Trusted publishing authorizes `npm publish` only.** `npm deprecate` and `npm dist-tag` still
  need an interactive login, so they stay manual.

Two consequences of the 2026-12-26 standards sync for any future tombstone publish (not yet
exercised):

- **The trusted publisher's environment applies to both branches.** Once npmjs.com names
  `release`, the `legacy/1.x` publish job needs `environment: release` too, or npm rejects it.
- **SHA-pinning enforcement is repo-wide.** `setup-github.sh` turns it on after checking only the
  current checkout, but `legacy/1.x`'s workflows use tag refs (`actions/checkout@v7`). Pin them
  (`tools/pin_actions.py` in new-project-scaffold) before running that workflow, or it fails at
  startup.

Working-tree note: `main` and `legacy/1.x` have completely different dependency trees. Switching
between them requires `pnpm install`.
