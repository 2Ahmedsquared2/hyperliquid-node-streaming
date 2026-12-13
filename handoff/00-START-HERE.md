# Claude Code overnight prompt: hyperliquid-node-streaming

You are taking over this repo from Reason (CTO). Ahmed is asleep. Work through the steps below in order, and finish with a morning report.

## Hard rules
- Never commit, print or log secrets. Run `gitleaks git --staged` before every commit (AGENTS.md section 4).
- Never place trades, move funds, or touch mainnet funds or keys. Running a non-validator node that reads mainnet is fine; signing anything is not.
- Never push to `main`. One small PR per fix. Write the failing test first, then the fix (AGENTS.md section 6).
- Never touch a `strat-xyz` repo.
- No AWS resources get created or changed. Scripts and dry runs are fine.

## Steps
1. **Repo audit.** Clone, `pip install pytest && pytest -q`, read AGENTS.md, check CI (`secret-scan.yml`), gitleaks over history, and open PRs and issues. Note anything that blocks work. Fix the small things first (PR each).
2. **Read docs 01-05** in this folder.
3. **Design review.** For every choice in `02-architecture-and-why.md`, read the reasoning and the code it describes, and ask whether the reasoning holds.
   - Logic flaw (a wrong measurement method, statistic or assumption, or a wrong conclusion): **do not fix it.** Write it up in the morning report for Ahmed, with the evidence and your recommendation.
   - Coding flaw (a bug, a missing check, a wrong edge case): fix it (step 5).
   `05-known-issues-and-decisions.md` lists suspects to start with.
4. **Latency / Rust-equivalent pass.** Review the three handoff projects (this repo, mastra-trading-agents and the Article 2 repo; see `05`, section "Latency pass scope") for latency problems: blocking I/O on hot paths, polling intervals, clock sources, buffering, and the places a Rust version would differ. Report the logic findings and fix the code findings.
5. **Fix, test, merge.** For each code fix: branch, failing test, fix, `pytest -q`, gitleaks, PR. Merge once the checks are green. A docs-only PR merges once checks are green or absent.
6. **Continue with the next work** from `03-progress.md` ("Next"), in order.
   - A small, reversible logic question: decide it against the end goal in `01-overview.md`, record the decision, and carry on.
   - A big or hard-to-reverse question (spend, AWS, a published result, a change to the measurement method, deleting history): stop that item, leave it for Ahmed, and move to the next one.
7. **Morning report** at `handoff/MORNING-REPORT.md` (docs-only PR, merged), containing:
   - Decisions you took, each with its reason and how to undo it.
   - The logic audit: every flaw you found, with evidence and a recommendation.
   - What merged (PR links), what is still open, and what waits on Ahmed.
