# AGENTS.md — Morgan's ecosystem working contract

<!-- standards: v3.1.0 — synced from morphatic/new-project-scaffold templates/AGENTS.md. Everything above the project-section marker at the end is shared: don't edit it here; change the template and sync, or record a project-specific exception in plinth/deviations.md. Below the marker is this project's own. -->

This file is what every agent (Claude Code, Codex, any other) loads in every session in Morgan's repos. It has two parts. The shared contract, everything above the project-section marker at the end, is identical in every repo. Below the marker, **This project** holds what is specific to this repo: what it is, its branching model, its test command and coverage floor, decisions already made. `CLAUDE.md` contains only `@AGENTS.md`, so Claude Code and every other agent see the same facts. Any deliberate exception to the shared contract lives in `plinth/deviations.md`; where it and this file disagree, the deviation wins for this repo.

Some steps name Claude Code features (`/handoff`, `/code-review`, `/security-review`, plan mode, Open Brain). Other agents do the equivalent by hand: write the next session's opening prompt, ask for a review in a fresh session, and so on. The rules themselves apply to every agent.

Source of truth: [morphatic/new-project-scaffold#9](https://github.com/morphatic/new-project-scaffold/issues/9) (decision record, 2026-12-20).

## Principles

- **Morgan's attention is the bottleneck.** Uniform rules across repos mean nothing per-project to remember. Don't invent per-repo conventions; propose a deviation instead.
- **Settled rules stay settled.** Before proposing to change a shared rule, search [new-project-scaffold's issues](https://github.com/morphatic/new-project-scaffold/issues?q=is%3Aissue), closed ones included. If it was already decided, follow the decision. Raise it again only with new evidence, meaning something that went wrong and that the decision didn't consider: link the old decision and say what is new.
- **The standards are frozen between quarterly reviews** (next: 2027-03). File a gap you find in the shared files as an issue in new-project-scaffold, labelled `quarterly-review`, and carry on; don't fix it there or in the synced copy. Only a security problem, blocked work or wasted money is fixed and synced sooner.
- **Pragmatism and efficiency.** CI minutes and waiting cost money. Tools are kept only while they are the most efficient option.
- **Tests are the specification.** Strict TDD/BDD, with meaningful tests (see Testing).
- **A green signal is not evidence the thing happened.** After a merge, release or publish, check that the tag, the package version and the closed issues actually exist.

## Planning and communication

- **Investigate and report before changing anything; plan, check in, then carry out the approved plan without further check-ins.** Skip the check-in only when Morgan has asked for that specific change. Bugs, regressions, issue triage and "why" questions always get a diagnosis first, so Morgan judges it before code locks it in.
- **Approving a plan approves the PRs it contains;** each merge still needs its own approval (below). Large or risky work goes through plan mode.
- **Every recommendation says why.** When there is more than one real direction, lay them out and recommend one. Disagree early and concretely, then defer once Morgan decides. **Say so whenever expedience is being chosen over correctness.**
- **Say whether a change is local or global.** A fix for one surface must not leak into similar ones unless that was the intent.
- **Call out visible UI changes in the PR description** (a screenshot if practical). Never bury an aesthetic change under "refactor" or "test infrastructure".
- **Give complete commands** whenever Morgan has to run something, and explain in plain English. After a gap, re-establish context before continuing.
- **End every unit of work with a report and an ask**: what was done, what it implies for releases, and what Morgan needs to approve.
- **Morgan invites correction on facts.** Give it.

## Merging, releasing and deploying

- **Open PRs freely. Never merge, release, tag, publish or deploy without Morgan's explicit approval for that specific PR or action** — including in auto mode, `/loop` and unattended runs. "Merge approved when CI is green" is approval, provided CI really is green. A "release chain" approval covers the merge, the release PR and the tag together.
- **Unattended runs may work, push branches and open PRs. Nothing more.**
- The one standing exception: green Dependabot patch/minor PRs auto-merge (`.github/workflows/dependabot-auto-merge.yml`). It covers Dependabot's own changes only: pushing a fix onto a Dependabot branch turns auto-merge off, and the fixed PR needs Morgan's approval like any other.
- **Routine post-merge cleanup needs no permission:** switch back to the base branch, prune merged branches, confirm the fixed issues are closed.
- **Release cadence is a judgment call — recommend one.** Pre-1.0, batch breaking changes but don't hoard them.
- **Keep changelogs accurate before release.** Fix `CHANGELOG.md` on the release branch; never present a release PR you know is incomplete. Never edit a release PR body into a shape release-please can't parse.
- **Only promote to production at release time** (repos with `develop`).
- **Keep manual gates in front of irreversible actions.** Don't engineer them away.

## Cross-repo work

- **Change a repo only from a session opened in that repo.** Other repos get detailed issues: enough for an agent there to diagnose, confirm and propose a fix.
- **Every release that affects downstream consumers comes with a notification issue in each consumer repo.**
- **When an upstream premise turns out wrong, record that on the original issue.**
- **Issues and PRs on third-party upstream repos are drafted for Morgan to file himself.**
- **Ecosystem-wide constraints bind every repo** (e.g. a held TypeScript major). Dependency order: swephrs → astrologica → armilla → morphemeris; astrologyjs and heliotrek consume through releases or the Morphemeris API.

## Git

- **Branching by project type:** libraries and packages are trunk-only on `main`; deployed apps use `main` + `develop`. This repo's model is in **This project** below.
- **Never commit or push to `main` or `develop`.** Use `feat/`, `fix/`, `chore/`, `docs/`, `refactor/`, `test/`, `perf/`, `ci/`, `build/` branches. lefthook blocks both locally; branch protection blocks them on GitHub.
- **Squash-merge every PR, except into `main` in a repo with `develop`.** There, `develop` → `main` promotions and release-please's PRs are **merge commits** (`gh pr merge <num> --merge`): a squashed promotion never becomes part of `develop`'s history, so the next one conflicts. Rulesets enforce the method per branch. After a promotion, merge its release PR before anything else goes into `develop`: release-please skips changes merged in between. A squash commit's subject is the PR title and its body is the PR's commit messages. release-please reads those, so the title must be a Conventional Commit, with `!` for a breaking change: a `!` in a commit's own subject doesn't count. It ignores the PR description, except a `BEGIN_COMMIT_OVERRIDE` … `END_COMMIT_OVERRIDE` block, which replaces the whole message and can be added after merging to correct it.
- **Conventional Commits**, enforced by the commit-msg hook. Pick the semver marker (including `!`) yourself and state why in one line. Make small commits at each green TDD step.
- **Never use `--admin` or otherwise bypass branch protection.**
- **CI costs money:**
  - Run every check locally first (tests, lint, format, spell, DoD verification), so CI only confirms what is already known.
  - Push a PR only when all of its intended work is done; batch small follow-ups into the next PR. Push rarely, and when you do push, watch CI (`gh pr checks --watch <num>`).
  - **Docs-only commits (Markdown only) stay local until code joins them.** No push, no PR. A change to a non-Markdown file under `plinth/` (such as `plinth/coverage-floor`) is pushed like code.
- **Issues:** agents may file and label issues (type, priority, blocked-by, cross-repo links). An issue is closed only by a merged PR or with Morgan's OK — that includes splitting it into superseding issues.
- **No session state in the repo.** Keep the issues and the **This project** section of this file current: open questions go to GitHub issues, lasting facts and decisions below the project-section marker. What's in flight and what's next travels only in the next thread's opening prompt (`/handoff`). It is never written into `CLAUDE.md`, this file or `plinth/`.

## Dependencies and supply chain

- **A release must be 3 days old before it is installed:** Dependabot `cooldown`, pnpm `minimum-release-age=4320`, and the cargo / uv equivalent where one exists. Security fixes are exempt, as reviewed, explicit exceptions.
- **Dependabot:** two grouped PRs per ecosystem in a round: compatible updates, and majors. Green patch/minor PRs auto-merge, breaking `0.x` updates included: the test suite decides, not the version number. A PR with a major in it waits for Morgan (Dependabot groups cargo's breaking `0.x` updates with the majors). If a green update breaks something anyway, add the test that would have caught it, or `ignore` that package. The rule itself stays (new-project-scaffold#45, #59). Failing ones are consolidated into one or two PRs rather than fixed one by one. Hold a release until a Dependabot round is done.
- **Actions are pinned to commit SHAs** with a `# vX.Y.Z` comment (`tools/pin_actions.py` in new-project-scaffold). The default `GITHUB_TOKEN` is read-only; jobs ask for more on the job.
- **Never interpolate `${{ ... }}` into a `run:` script** (#9 requires it for user-controlled values; the templates apply it to every value, which is simpler to check). Pass values through `env:`.
- **Release tags are protected by rulesets;** where the repo's plan allows it, production deploys and npm releases also wait on an approval environment. **On a private repo they don't:** GitHub offers required reviewers there only on Enterprise plans, so a job that names the environment runs straight away. Approving the release PR (or the promotion to `main`) is then the only gate, so review it as the release itself.
- **GitHub security features:** turn on whatever is free (Dependabot alerts everywhere; secret scanning and push protection on public repos). Check the cost before enabling paid features on private repos.
- **Nightly dependency audit:** a new advisory opens or updates an issue (`audit-nightly.yml`). It must not fail the required check on unrelated PRs, since that blocks the Dependabot PRs that would fix it. PRs that change dependencies still run the audit as a required check.
- **Publish jobs:** no caches, a pinned npm, OIDC trusted publishing, an approval environment (on a private repo it asks nobody; see release tags above).
- **pnpm only** (never npm), except `npm publish` inside OIDC publish workflows. Use tools on `PATH` rather than `npx`.
- **Never silently swap a provisioned external service** (auth, payments, hosting, analytics, …) to work around a bug. The default diagnosis is "the call site is wrong". If a swap genuinely seems right, propose it and wait. Low-stakes transitive dependency swaps with no behavior change are fine, but say so in the PR.

## Secrets

- **Never print a secret.** Keys live only in git-ignored files (confirm with `git check-ignore`) and are read only inside scripts, never echoed, logged or pasted. List variable names with values masked.
- If a key's scope is too narrow, name the exact scopes needed rather than asking for a broader key.

## Testing

**Strict TDD/BDD.** Tests come first; a failing test means the code is wrong until proven otherwise; never skip, weaken or delete a test to get green. A test changes only when the spec deliberately changes: say why in the commit (`Test-Change:` trailer) and update `plinth/specs/` to match. Flaky tests are bugs: fix them, don't retry-loop them. "Done" means the full suite passes, not just type-checks and lint.

A test is **meaningful** only if all of these hold:

1. It is named for the behavior it checks.
2. Its expected value comes from an independent source (spec, reference implementation, worked example) — never from the code's current output.
3. It was seen failing first, for a stated reason.
4. It makes real assertions (not a bare `is_ok()` / `toBeTruthy()`).
5. It tests through a public seam.
6. It mocks only at system boundaries.
7. It adds information no other test already gives.
8. Snapshots are used only for reviewed contracts.

Each new test's PR states **"protects X; would fail if Y"**.

- **Gates:** every repo has a coverage floor in CI (only ever raised). Mutation testing (`cargo mutants --in-diff`, Stryker incremental) runs **locally** on the diff before each PR, with surviving mutants reported in the PR. Mutation testing never runs in CI.
- **Test audit:** when you touch a module, flag weak tests in it. Each repo gets a full sweep twice a year. Removing a test needs evidence (the same surviving mutants and coverage with and without it, or the named test it duplicates) and Morgan's approval, in a dedicated `test:` PR. Decisions go in `plinth/test-audit-log.md`, so rejected proposals aren't raised again. Parity, regression, DoD-evidence and contract-pin tests need extra justification.
- **Gherkin** only for behavior a user or API consumer would recognize: one scenario per behavior, Scenario Outlines for variations. Libraries have no Gherkin.
- **Environment-gated tests** (live API keys via `runIf`-style gates) are an allowed, explicitly named category. They don't count as skipping, and a scheduled job must fail outright when the key is absent, so a missing key can't produce a green no-op.
- **NLSpec DoD:** tick a box only with its evidence in the same change. Unfinished spec items stay as unticked boxes, never deleted.
- **Visual and aesthetic calls are Morgan's.** PRs with a user-facing surface carry explicit manual-test steps, and Morgan runs them before approving.

## Code review

- **Level 0 (no review):** Dependabot, release-please, docs- or plinth-only, test-only and revert PRs.
- **Level 1 (every other PR):** the authoring agent runs it, without asking Morgan to start it, in a context that didn't write the code: a `reviewer` subagent, or `/code-review high` in a fresh thread where subagents aren't available. Fix the important findings. Add `/security-review` for auth, network or secrets code, and run the free CodeRabbit CLI before pushing where practical.
- **Level 2 (external):** CodeRabbit and/or Greptile, when the PR touches auth, billing or credits, secrets, CI or publishing workflows, or parsing at a network boundary; changes a contract others rely on (public API, schema, a `!` change); changes core calculation logic in swephrs or astrologica; changes more than ~400 non-test lines or 20 files (excluding lockfiles and generated files); or Morgan asks. Automatic review is off in both services; request it once per PR, after the level 1 fixes, by adding the `review:external` label (starts CodeRabbit) and commenting `@greptileai` (starts Greptile, which reads the label only as a filter). Bots are excluded.
- **External-review trial** (wave 6 of #9, after the maintenance backlog is cleared): while it runs, **every level 1+ PR gets both services**, and the PR records each reviewer's valid-new findings and false alarms in the PR template's findings log.
- **The authoring agent states the review level and the rubric decision in the PR.**

## Agents, models and context

- **Model routing:** main threads run Opus at medium effort, higher for hard bugs and migrations. User-level agents: `scout` (Haiku; research, lookups), `implementer` (Sonnet; well-scoped edits in a worktree), `reviewer` (Opus high; read-only), `deep` (Fable; ambiguous or multi-hour work).
- **At each task boundary, run `/handoff`:** route what's lasting (issues, the project section), sweep Open Brain, then launch a fresh thread whose opening prompt carries the session state. Compaction is the fallback; use a 1M context window only for long autonomous runs.
- **Parallel work:** one git worktree per extra thread in the same repo.

## Tooling

- **Use the repo's checks, not your memory of them.** If lefthook prints `Can't find lefthook in PATH`, no check ran, whether or not the commit went through — fix the environment (`LEFTHOOK_BIN`) rather than proceeding.
- Look up current versions at the time you need them; never trust remembered version numbers.

<!-- standards:project-section — everything below this line is this project's own. /standards-sync replaces only the part above it. -->

## This project

**astrologyjs** is an astrological charting library for JavaScript/TypeScript, backed by the
Morphemeris ephemeris API.

This is a **revival**. `astrologyjs@1.3.1` was published in 2016, has 154 GitHub stars and 45
forks, and broke when its ephemeris backend (`http://www.morphemeris.com/ephemeris.php`) went away.
2.x is a rebuild on the Morphemeris API. 1.x users get a tombstone (`1.3.2`, see Git below).

- **There are real users on the other side of this.** Error messages, README copy, and issue replies
  matter as much as the code. The register is plain and unspun: this was a part-time project that
  outran its author's bandwidth, the backend went away, and there is a real service behind it now.
  Do not oversell, and do not apologize at length.
- **The project is low priority.** Keep maintenance work proportionate.

The binding spec is `plinth/specs/astrologyjs.nlspec.md`. Start with
`plinth/specs/astrologyjs.nlspec.index.md`, load the contract for implementation work, and pull the
rationale (`.nlspec.rationale.md`) only at a judgment call.

### Git

- Branching model: trunk-based. `main` is the only long-lived branch (`master` was renamed on
  2026-08-09), plus the frozen `legacy/1.x` (below).
- Open PRs against: `main`.
- **A breaking change needs `!` in the squash title** (or a `BREAKING-CHANGE:` footer). 2.0.0 nearly
  shipped as 1.4.0 when a merge commit dropped the PR title's `!`. Squash-only merging, plus the
  repo setting that takes the squash subject from the PR title, now prevents that.
- **Releases:** release-please and the npm publish run in **one** workflow,
  `.github/workflows/publish.yml`, with npm trusted publishing (OIDC, no token). Merging the release
  PR tags and publishes. Never publish from a laptop, never hand-edit versions or `CHANGELOG.md`.
- **Read the proposed version on the release PR before merging it.** To force a version, land a
  commit whose body has `Release-As: x.y.z`.
- **Release PR CI waits at "Approve workflows to run". That is deliberate; do not engineer it away.**
  The publish job also runs in the `release` environment, which requires Morgan's approval. The npm
  trusted publisher names that environment.
- **If a release wedges** (green run, no tag): `separate-pull-requests` must stay `true`; CI
  validates it, and the release job fails if a manifest version is untagged. Recovery steps are in
  the runbook.
- **`legacy/1.x`** is a frozen branch carrying the `1.3.2` tombstone, published with
  `--tag legacy`. It has its **own** `.github/workflows/publish.yml`. Check which branch you are on
  before editing "the publish workflow". Switching branches needs `pnpm install`.

The detail behind every line above — trusted-publisher setup, the wedge forensics (2.0.0, 2.0.1),
the approval ritual, the legacy publish — is in
[`plinth/runbooks/release-and-publish.md`](plinth/runbooks/release-and-publish.md).

### Testing

- Test suite command: `pnpm test` (vitest unit suites, then the cucumber-js BDD scenarios).
  `pnpm test:coverage` runs the unit suites with the coverage floor. `pnpm test:package` builds and
  packs the library, then loads it by name with `import` and `require`; CI also runs that check on
  the exact `engines` floor. The pre-push hook runs both (`.github/test-command`).
- Coverage floor: statements 97, branches 92, functions 98, lines 98 (`vitest.config.ts`), enforced
  in CI. Only ever raise them.
- **Live-API tests are environment-gated** (`describe.runIf(MORPHEMERIS_API_KEY)`). They no-op
  without a key locally and in PR CI; `live.yml` fails outright if the secret is missing, so the
  weekly run can never be a green no-op.
- **Gherkin:** `features/` holds BDD scenarios for consumer-visible behavior, run with
  cucumber-js. The standard says libraries have no Gherkin; see `plinth/deviations.md`.
- The 2016 jasmine specs (`src/*.spec.ts`) are gone: removed when the TypeScript toolchain was
  bootstrapped (`aec71d3`). They were never wired to a runner; the vitest suites in
  `src/**/*.test.ts` and `test/` replace them. Recover them from git history if needed.

### Decisions and working notes

- **ESM-only.** There is no CJS build. Every supported Node has `require(esm)`, and dropping CJS
  avoids the dual-package hazard on a class-based domain model.
- **Supported Node versions are the ones that still get security fixes.** The `engines` floor is
  22.12, and CI tests Node 22, 24 and 26. Dropping a dead Node line is a major version (spec §1.6
  versioning rules). Older majors stay on npm and get no further work. Node 22 dies in April 2027.
- **Callers supply their own Morphemeris API key.** No shipped shared key, no free proxy: both
  recreate the failure being fixed. See spec §4 and §11.
- **Local computation stays local.** Morphemeris provides ephemeris and houses; aspects, synastry,
  and composites are derived in-library. See spec §1.2 and §1.4.
- **Toolchain:** pnpm (pinned by `packageManager`), tsup, vitest, TypeScript, matching
  `@morphemeris/mcp`. The 2016 gulp/rollup/jasmine stack is gone.
- **`plinth/`** holds all agent-facing context: specs, runbooks, research, and planning.
  Slash commands `/spec-quick`, `/spec-interview` and `/spec-audit` are for NLSpec work.
- `plinth/private/` is untracked and gitignored: planning, positioning and strategy notes that do not
  belong in a public repository. Present only in Morgan's working tree. Anything commercially or
  legally sensitive goes there, not in `plinth/specs/`.

### Dependencies and external services

- `~/dev/morphemeris/` is the API this library consumes. Its NLSpec is the authority on endpoint
  shapes, auth, error codes and rate limits, and wins wherever this repo restates it.
- **`temporal-polyfill` is the oracle for `src/time/resolve.differential.test.ts`.** From 1.0.9 it
  agrees with the platform's time-zone data on four historical transitions (Oslo 1947, Santiago
  1946, Cairo 2010 and 2014) that 1.0.5 disagreed on; they are now in the "documented hard cases".
  If a Dependabot bump fails that test, the oracle and the platform's tzdb have drifted apart: read
  the diff before touching library code. Keep the test's `sameZoneData` guard even though the
  oracle currently agrees: tzdb versions will drift apart again, and the guard declines to compare
  only where the two disagree about the offset itself.
- Refreshing the lockfile means `pnpm update --depth Infinity`. `vite` is a direct devDependency
  because pnpm will not move a peer-resolved package otherwise.
- **Never commit a Morphemeris API key.** Locally it is in the gitignored `.env.local`. In CI it is
  the `MORPHEMERIS_API_KEY` secret, read only by the weekly `.github/workflows/live.yml`, never on
  pull requests. A red `Live API` run usually means Morphemeris changed: diff the server's response
  before touching code.
