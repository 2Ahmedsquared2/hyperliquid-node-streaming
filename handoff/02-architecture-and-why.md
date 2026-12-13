# Architecture and why

| Part | What it does | Why it was built this way |
|---|---|---|
| `scripts/setup-node.sh` | Downloads hl-visor to `~/hl`, writes `visor.json`, can pin a peer | Runs as a normal user with no sudo (least privilege). The IPv4 regex check stops JSON injection into the gossip file. Downloads to a temp file then renames, so a failed download never leaves a broken binary. |
| Two run modes (batched / streaming) | `--batch-by-block` vs `--stream-with-block-info --disable-output-file-buffering` | Only the batching flags differ, so the comparison isolates output buffering. |
| `scripts/capture.py` | Tails the newest hourly fills file, subscribes to public `trades` WS for all perps, joins on `tid`, one row per node block | Standard library only (no dependency risk). Both stamps come from the same host clock (CLOCK_REALTIME), so no cross-machine clock error; it runs on the node with chrony. Joining on `tid` matches the same fill on both sides. The lead uses the *first* WS sighting of any fill in the block. |
| `summarize()` | median, p10, p90, share where the node was first | Blocks never seen on WS are counted but have no lead. |
| `scripts/peer_rank.py trial/rotate` | Tries each peer alone, scores it (median lead, share first, arrival minus block time), writes the top 3 | Peer choice drives latency, so each user measures their own. The node-specific steps are commands passed in (`--restart-cmd` etc.), so nothing is hardcoded. A "Peer full" answer is skipped. |
| `scripts/peer_health.py` | Windows of 140 matched blocks (~10 s), one-sided binomial test H0 p=0.6 vs H1 p=0.4, flag at <=69, alpha 0.0066, power ~0.99 | Switch when the median lead is under 20 ms for 5 min, or 3 flagged windows in a row. The design aims for few false switches, because a restart costs time to get live again. |
| `scripts/prune-node-data.sh` | Deletes output older than `KEEP_HOURS` (default 6) in known folders only | The node fills the disk fast. It touches only regular files under `$HL_DATA`, so it can't delete anything unexpected. |
| Machine | AWS m8i.4xlarge-class, Tokyo, ~1 TB gp3 | Tokyo sits close to the validators. |
| CI | gitleaks over the full history (pinned SHA + checksum) | The repo is public, so a leak is permanent. |
