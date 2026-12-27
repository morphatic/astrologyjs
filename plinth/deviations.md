# Deviations from the ecosystem standards

This repo follows the shared contract in `AGENTS.md` and the coding standards in `plinth/coding-standards-*.md`, synced from `new-project-scaffold` (version in `plinth/STANDARDS_VERSION`). Anything this repo does differently is recorded here, so the difference is a decision rather than drift. **Where this file and `AGENTS.md` disagree, this file wins for this repo.**

The standards sync (`tools/standards_sync.py`) reads one thing from this file mechanically: a line `sync-skip: <project path>` opts that file out of syncing entirely. That also hides the standard's future changes to the file, so add one only with Morgan's agreement, next to the reason. Everything else here is for whoever merges a sync or reads the weekday digest: keep a listed difference rather than reverting it.

## How to add a deviation

Propose it to Morgan with the reason; add a row only once he agrees. Keep each entry specific enough that an agent can apply it without asking. Project-specific *additions* to a coding standard (rules the shared standard doesn't cover, such as a domain-specific error model) also go here.

| Standard (file § section) | What this repo does instead | Why | Decided | Revisit |
| --- | --- | --- | --- | --- |
| `templates/github/workflows/release-please.yml` | No separate `release-please.yml`. release-please and the npm publish run as two jobs in `.github/workflows/publish.yml`, which also carries the standard's untagged-release guard. | npm trusted publishing validates the *calling* workflow's filename, and a tag or release created with `GITHUB_TOKEN` starts no other workflow, so a separate release workflow could never trigger the publish. See `plinth/runbooks/release-and-publish.md`. | Approved by Morgan 2026-12-26 (#42) | When npm or GitHub changes either rule |
| `AGENTS.md` § Testing: "Libraries have no Gherkin" | Keeps `features/` (33 cucumber-js scenarios, run in CI). | They predate standards v1 and test the consumer-facing surface. Removing tests needs Morgan's approval in a dedicated `test:` PR, with evidence that they duplicate the vitest suites. | Approved by Morgan 2026-12-26 (#42) | At the next twice-yearly test audit |
| `templates/github/workflows/ci.yml` § test, § lint | A Node 22/24/26 matrix running typecheck, lint, format, the unit suite with the coverage floor (`pnpm test:coverage`), BDD, and a check that the packed package loads by name (on the 22 job, at the exact `engines` floor). Extra `code` path filters for `test/**` and the toolchain configs. The lint job has no "pnpm version" step: `pnpm/action-setup` reads `packageManager`, so the step would output nothing. | The library supports every Node line that still gets security fixes, so it tests each of them. The repo's suites live in `test/`, not `tests/`. | Project customization of a review file, 2026-12-26 | — |
| `templates/github/release-please-config.json` | `release-type: node`, `include-component-in-tag: false`, `separate-pull-requests: true`. | The template's `simple` is a placeholder; this is an npm package. The other two settings stop the silent release wedge that hit 2.0.0 and 2.0.1. | Project customization of a review file, 2026-12-26 | — |
| `coding-standards-typescript.md`: `import-x/no-default-export` | Bans default exports with core ESLint's `no-restricted-syntax` (`ExportDefaultDeclaration`), with config files exempted. | Same rule with no plugin dependency. The unused `eslint-plugin-import` devDependency was removed. | 2026-12-26 (#42) | If the rule needs import-x's other checks |
| `.markdownlintignore` (exact, synced) | Ignores all of `plinth/`, so the finished NLSpec is not linted. | The file is synced verbatim; narrowing it here would show as drift. The standard's own note says to narrow it once specs are filled in, which needs a template change (a `when`-style opt-in) rather than a local edit. | 2026-12-26 (#42) | Next standards review |

## Files opted out of syncing

Approved by Morgan 2026-12-26 (see the first row above):

sync-skip: .github/workflows/release-please.yml
