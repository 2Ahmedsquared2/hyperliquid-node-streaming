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
- This repo, plus: PENDING AHMED (asked which 3 repos are meant by "latency and rust equivalent"; candidates: `async-runtime-latency-study`, `rust-async-runtime-latency`, `low-latency-market-data-feed`).
