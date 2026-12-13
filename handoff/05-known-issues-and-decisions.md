# Known issues and decisions

## Suspects for the design review (unverified; check each one)
- `summarize()` quantile uses `int(p*n)` with no interpolation, and there is no p99, though README section 7 promises one.
- The lead is measured from the moment `capture.py` *reads the file* (it polls the newest file), so the poll interval and file-rotation handling add delay on the node side. Is this a measurement bias, and how large is it?
- The join is on the WS *trades* feed vs the node's *fills*. Each trade has two fills (one per side) with the same `tid`; check that the counting doesn't double up.
- `peer_health.py` statistics: are the window's samples independent? Consecutive blocks are correlated, so the alpha/power figures may be optimistic. (Logic: report it, don't change it.)
- `newest_file()` at the hour rollover: is a block lost or duplicated?
- The units differ: README `lead_ms` vs the `recv_time_ms,lead_ms` stream format.

## Decisions already made (by Ahmed/CTO)
- Public repo, a student project, standard library only.
- Paid peering is not tested; vendor latency claims are quoted, not verified.
- Merges: docs-only once checks are green or absent; code after review once checks are green.

## Latency pass scope
Ahmed's answer: the pass covers the three handoff projects.
- `2Ahmedsquared2/hyperliquid-node-streaming` (this repo)
- `2Ahmedsquared2/mastra-trading-agents`
- The Article 2 repo: the async runtime latency study bench repo. Its notes are in `cto/knowledge/article2-runtime-study.md` in `2Ahmedsquared2/reason`; confirm the exact repo name there.

Each project has its own handoff folder, so keep the findings consistent across all three.
