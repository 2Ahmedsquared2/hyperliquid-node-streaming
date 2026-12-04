# AGENTS.md

Rules for every human and AI agent working in this repository.

## Secrets
- Secrets and config only in a gitignored `.env`; `.env.example` holds placeholders only.
- Never commit keys, tokens, account IDs, instance IDs, IAM names, bucket names or IPs (code, docs, logs, evidence, commit messages, PR bodies).
- The gitleaks pre-commit hook must pass before every commit. On a hit: stop, do not push, report it to CTO. Leak response per the secrets-hygiene skill: stop, report, rotate, purge history. Treat this repo as public, including infra identifiers.

## Workflow
- Tests first: write the failing test, then the code.
- No direct pushes to main. Branch, open a PR, get an independent review (CI/CD, different model family than the author), merge only when checks pass.
- Run the local checks (format, lint, typecheck, tests) before pushing. Never skip or weaken a check.
- Benchmarks back every performance claim.

## Project
Notes and tooling for running a Hyperliquid non-validator node with streaming output and measuring whether it beats the public WebSocket feed. Student project; see README.md.

- Layout: `scripts/` (setup-node.sh, capture.py, peer_health.py, peer_rank.py, prune-node-data.sh), `config/` (example gossip config), `tests/` (pytest, synthetic fixtures, no network).
- Test: `pip install pytest && pytest -q`
- No build step; Python scripts and shell only.
