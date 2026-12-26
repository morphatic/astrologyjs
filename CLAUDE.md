# astrologyjs

An astrological charting library for JavaScript/TypeScript, backed by the Morphemeris ephemeris API.

@AGENTS.md

`AGENTS.md` is the shared working contract (planning, merging, git, supply chain, testing, review),
synced from `new-project-scaffold`. This file holds only what is specific to astrologyjs.
Deliberate differences from the standard are in `plinth/deviations.md`.

## Project state — read this first

This is a **revival**. `astrologyjs@1.3.1` was published in 2016, has 154 GitHub stars and 45
forks, and broke when its ephemeris backend (`http://www.morphemeris.com/ephemeris.php`) went away.
2.x is a rebuild on the Morphemeris API. 1.x users get a tombstone (`1.3.2`, see below).

- **There are real users on the other side of this.** Error messages, README copy, and issue replies
  matter as much as the code. The register is plain and unspun: this was a part-time project that
  outran its author's bandwidth, the backend went away, and there is a real service behind it now.
  Do not oversell, and do not apologize at length.
- **The project is low priority.** Keep maintenance work proportionate.

The binding spec is `plinth/specs/astrologyjs.nlspec.md`. Start with
`plinth/specs/astrologyjs.nlspec.index.md`, load the contract for implementation work, and pull the
rationale (`.nlspec.rationale.md`) only at a judgment call.

### Decisions already made

- **ESM-only.** 2.x ships no CJS build. Node 20.19+/22.12+ support `require(esm)`, and dropping CJS
  avoids the dual-package hazard on a class-based domain model. CI tests Node 20, 22 and 24, because
  `engines` declares a floor of 20.19.
- **Callers supply their own Morphemeris API key.** No shipped shared key, no free proxy: both
  recreate the failure being fixed. See spec §4 and §11.
- **Local computation stays local.** Morphemeris provides ephemeris and houses; aspects, synastry,
  and composites are derived in-library. See spec §1.2 and §1.4.
- **Toolchain:** pnpm (pinned by `packageManager`), tsup, vitest, TypeScript, matching
  `@morphemeris/mcp`. The 2016 gulp/rollup/jasmine stack is gone.

## Working in this project

- **`plinth/`** holds all agent-facing context: specs, runbooks, research, and planning.
- **Slash commands:** `/spec-quick`, `/spec-interview`, `/spec-audit` for NLSpec work.
- `plinth/private/` is untracked and gitignored: planning, positioning and strategy notes that do not
  belong in a public repository. Present only in Morgan's working tree. Anything commercially or
  legally sensitive goes there, not in `plinth/specs/`.
- `~/dev/morphemeris/` is the API this library consumes. Its NLSpec is the authority on endpoint
  shapes, auth, error codes and rate limits, and wins wherever this repo restates it.

## Git and releases

- **Trunk-only:** `main` is the only long-lived branch (`master` was renamed on 2026-08-09).
- **A breaking change needs `!` in the squash title** (or a `BREAKING-CHANGE:` footer). 2.0.0 nearly
  shipped as 1.4.0 when a merge commit dropped the PR title's `!`; squash-only merging now prevents
  that.
- **Releases:** release-please and the npm publish run in **one** workflow,
  `.github/workflows/publish.yml`, with npm trusted publishing (OIDC, no token). Merging the release
  PR tags and publishes. Never publish from a laptop, never hand-edit versions or `CHANGELOG.md`.
- **Read the proposed version on the release PR before merging it.** To force a version, land a
  commit whose body has `Release-As: x.y.z`.
- **Release PR CI waits at "Approve workflows to run". That is deliberate; do not engineer it away.**
  The publish job also runs in the `release` environment, which requires Morgan's approval once
  `.github/setup-github.sh` has created it (until then GitHub creates it on first use, with no reviewers).
- **If a release wedges** (green run, no tag): `separate-pull-requests` must stay `true`; CI now
  validates it, and the release job fails if a manifest version is untagged. Recovery steps are in
  the runbook.
- **`legacy/1.x`** is a frozen branch carrying the `1.3.2` tombstone, published with
  `--tag legacy`. It has its **own** `.github/workflows/publish.yml`. Check which branch you are on
  before editing "the publish workflow". Switching branches needs `pnpm install`.

The detail behind every line above — trusted-publisher setup, the wedge forensics (2.0.0, 2.0.1),
the approval ritual, the legacy publish — is in
[`plinth/runbooks/release-and-publish.md`](plinth/runbooks/release-and-publish.md).

## Dependencies

- **Held back:** `temporal-polyfill` is pinned at `1.0.5`. 1.0.9 agrees with the platform's
  time-zone data on four historical transitions that `src/time/resolve.differential.test.ts` asserts
  it disagrees on (a deliberate tripwire). Moving it is a spec decision for Morgan, not a dependency
  bump.
- Refreshing the lockfile means `pnpm update --depth Infinity`. `vite` is a direct devDependency
  because pnpm will not move a peer-resolved package otherwise.

## External services

- **Never commit a Morphemeris API key.** Locally it is in the gitignored `.env.local`. In CI it is
  the `MORPHEMERIS_API_KEY` secret, read only by the weekly `.github/workflows/live.yml`, never on
  pull requests. A red `Live API` run usually means Morphemeris changed: diff the server's response
  before touching code.

## Testing

- **Live-API tests are environment-gated** (`describe.runIf(MORPHEMERIS_API_KEY)`), the category
  `AGENTS.md` § Testing allows. They no-op without a key locally and in PR CI; `live.yml` fails
  outright if the secret is missing, so the weekly run can never be a green no-op.
- **Coverage floor:** thresholds in `vitest.config.ts` (`pnpm test:coverage`), enforced in CI.
  Only ever raise them.
- **Gherkin:** `features/` holds BDD scenarios for consumer-visible behavior, run with
  cucumber-js on Node 22+. The standard says libraries have no Gherkin; see `plinth/deviations.md`.
- The 2016 jasmine specs (`src/*.spec.ts`) are gone: removed when the TypeScript toolchain was
  bootstrapped (`aec71d3`). They were never wired to a runner; the vitest suites in
  `src/**/*.test.ts` and `test/` replace them. Recover them from git history if needed.

## Current state

- **2.0.2 is live on npm** (`latest`); `1.3.2` is the tombstone (`legacy`). The NLSpec is complete
  and every Definition-of-Done box is ticked.
- **Standards v1** synced 2026-12-26 (#42): `AGENTS.md`, lefthook gates, SHA-pinned workflows,
  nightly audit issues, Dependabot cooldown, coverage floor, publish-job hardening.
- **Open:** #43 (external code review trial, wave 6), #30 (swephrs v0.17.0, transitive),
  and the `temporal-polyfill` tripwire decision above.
