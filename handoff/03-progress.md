# Progress (as of handoff)

## Done (merged to main)
- #1 node setup, capture script, tests, CI
- #2 README: purpose, worth-it notes, price tables
- #3 peer ranking + peer-health monitor (30 tests then, synthetic only)
- #4 README usage examples
- #5 secret-scan setup (gitignore, .env.example, gitleaks, pre-commit, CI)
- This PR: the `handoff/` folder

## In progress / open PRs
- None in this repo at handoff. Check `gh pr list` at the audit step.

## Blockers
- No live node has been run, so there are no results yet. That needs an AWS box (Ahmed's sign-off plus the AWS owner); don't create one.
- On other repos, GitHub Actions billing has blocked remote checks before. If CI is red for billing reasons, run the checks locally and say so.

## Next
1. Live stream for `peer_health.py`: `capture.py` writes its CSV only at the end, so nothing produces `recv_time_ms,lead_ms` lines live. Add a streaming output mode (tests first).
2. Add p99 to `summarize()`; README section 7 promises it.
3. A run-plan script for the 5 interleaved runs per setup and the 3 comparisons, as a dry run.
4. After Ahmed approves a box: real runs, then fill in README section 7, then the article.
