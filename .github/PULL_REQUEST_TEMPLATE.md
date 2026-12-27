<!-- markdownlint-disable-file MD041 -->

## What

<!-- one sentence: the change in user or system terms -->

## Why

<!-- link to NLSpec section, issue, or state the motivation briefly. "Closes #N" for each issue this fixes. -->

## Testing

<!-- commands you ran + results, or "N/A — docs only" -->

**New tests** — one line each: *protects X; would fail if Y*.

-

**Local checks before push** (AGENTS.md § Git: CI only confirms what's already known):

- [ ] Tests, lint, format and spell check pass locally
- [ ] Coverage at or above the floor
- [ ] Mutation testing on the diff (`cargo mutants --in-diff` / Stryker incremental) — surviving mutants: <!-- none, or list them with why they're acceptable -->

**Manual test steps** (user-facing changes only — Morgan runs these before approving):

<!-- numbered steps, or "N/A — no user-facing surface" -->

## Spec impact

- [ ] NLSpec unchanged
- [ ] NLSpec updated (contract / rationale / index) — link the section
- [ ] `/spec-audit` re-run (required if the contract changed)
- [ ] DoD boxes ticked only with their evidence in this PR

## Review

**Level:** <!-- 0 (Dependabot / release-please / docs / test-only / revert) · 1 (/code-review high in a fresh thread) · 2 (external) --> — **why:** <!-- the rubric line from AGENTS.md § Code review that applies -->

**Findings log** (external-review trial — one row per finding):

| Reviewer | Finding | Valid and new? | Acted on |
| --- | --- | --- | --- |
| | | | |

## Checklist

- [ ] Branch up to date with target
- [ ] CI passing
- [ ] No test skips introduced (or escape-hatched with `tdd-guard: allow-skip` + reason)
- [ ] Commits and the PR title follow Conventional Commits (`!` if breaking); the title becomes the squash commit that release-please reads
- [ ] The **This project** section of `AGENTS.md` updated if this changes a lasting project fact
