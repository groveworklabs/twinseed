## Summary
<!-- Briefly describe what this PR changes and why. -->

## Linked Issue
<!-- Use `Closes #<number>` for the sub-issue this PR completes, or `Refs #<number>` if a later PR will complete it. -->
Closes #

## Type of Change
- [ ] `feat` — New feature or capability
- [ ] `fix` — Bug fix
- [ ] `docs` — Documentation only
- [ ] `refactor` — Code change without behavior change
- [ ] `test` — Tests or fixtures
- [ ] `ci` / `chore` — Tooling, CI, or repo maintenance
- [ ] `security` — Security hardening or vulnerability fix

## Testing & Verification
<!-- Describe how you tested these changes (unit tests, integration tests, manual verification). -->
- [ ] Added/updated automated tests
- [ ] Verified locally

## Project Invariants (check all that apply)
- [ ] A comparison still refuses more than one declared difference, budgets included (invariant 1)
- [ ] A live attempt is still checked against what its record says ran (invariant 2)
- [ ] Touched tasks are still qualified for their current digests and grader image (invariant 3)
- [ ] Evaluator-only files still cannot reach the agent (invariant 4)
- [ ] The grader still loads no configuration or plugin the candidate added (invariant 5)
- [ ] A pass still needs every required case run and passed, matching the exit status (invariant 6)
- [ ] Committed effects are still counted from the writer's listing (invariant 7)
- [ ] The ledger is still append-only and written before MLflow (invariant 8)
- [ ] Timeouts, missing tokens and retries are still counted as the rules say (invariant 9)
- [ ] The report still rebuilds from the export and agrees with the ledger tally (invariant 10)
- [ ] A held-out study still needs its committed, pushed protocol (invariant 11)
- [ ] No secrets, model reasoning or real personal data in code, fixtures, logs or archives
- [ ] N/A (docs or chore only)
