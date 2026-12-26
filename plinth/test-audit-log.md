# Test audit log

Decisions about weak, redundant or obsolete tests in this repo (standards v1, `AGENTS.md` § Testing). Recording rejected proposals matters as much as accepted ones: an agent reads this before proposing a removal, so the same test isn't raised again.

## Process

- **When you touch a module,** flag weak tests in it: tests that fail the "meaningful test" bar in `AGENTS.md` (named for a behavior, independent expected value, seen failing, real assertions, public seam, boundary-only mocks, new information, reviewed snapshots).
- **Twice a year,** sweep the whole suite.
- **To remove a test,** bring evidence:
  - the same surviving mutants and the same coverage with and without it (`cargo mutants --in-diff` / Stryker incremental, plus the coverage report), **or**
  - the named test it duplicates.
- **Morgan approves each removal.** Removals land in a dedicated `test:` PR, never mixed with feature work.
- **Protected categories** need extra justification: parity tests, regression tests for a filed bug, DoD-evidence tests, and contract-pin tests.

## Log

| Date | Test (file :: name) | Proposal | Evidence | Decision | By |
| --- | --- | --- | --- | --- | --- |
| *(none yet)* | | | | | |

## Sweeps

| Date | Scope | Flagged | Removed | Notes |
| --- | --- | --- | --- | --- |
| *(none yet)* | | | | |
