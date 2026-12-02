# hyperliquid-node-streaming

This repo is how I set up a Hyperliquid non-validator node with streaming output, and how I tested whether it is faster than the public WebSocket feed. The question I'm trying to answer is whether running your own Hyperliquid node is worth it. It's a student project, so treat it as notes rather than a product. It assumes you already know the basics.

## 1. Machine

What I used, adjust as you like:

| | |
|---|---|
| Instance | AWS m8i.4xlarge class (16 vCPU, 64 GiB RAM) |
| Disk | about 1 TB gp3 |
| Region | Tokyo (ap-northeast-1), close to the Hyperliquid validators |
| OS | Ubuntu LTS, normal user |

Open inbound TCP 4001-4010 for gossip and keep SSH closed to the world.

Costs:

| Item | Price |
|---|---|
| Instance, on-demand | $1.09368 / h |
| gp3 storage | $0.096 / GB-month |
| Data transfer | about $0.19 / box-hour |
| Public IPv4 | $0.005 / h |

## 2. Install (mainnet non-validator)

```bash
scripts/setup-node.sh              # downloads hl-visor to ~/hl, writes ~/visor.json
scripts/setup-node.sh 203.0.113.7  # same, and pins one peer (see Peers)
```

The script refuses to run as root and doesn't use sudo. It downloads `hl-visor` from `binaries.hyperliquid.xyz`; check Hyperliquid's docs for how to verify the signature before you run it.

## 3. Run flags

There are two modes. Output goes to `~/hl/data/`.

Batched: fills are written in buffered per-block batches.

```bash
cd ~/hl && ./hl-visor run-non-validator --write-trades --write-fills --write-order-statuses --write-raw-book-diffs --replica-cmds-style actions-and-responses --batch-by-block
# read: ~/hl/data/node_fills_by_block/hourly/<YYYYMMDD>/<hour>
```

Streaming: each block is written as soon as it is produced, unbuffered.

```bash
cd ~/hl && ./hl-visor run-non-validator --write-trades --write-fills --write-order-statuses --write-raw-book-diffs --replica-cmds-style actions-and-responses \
    --stream-with-block-info --disable-output-file-buffering
# read: ~/hl/data/node_fills_streaming/hourly/<YYYYMMDD>/<hour>
```

Run it under tmux, screen or a user service so it survives your SSH session. These are the flags I used on the measurement box. Only the batching flags differ between the two modes. If yours behaves differently, check `./hl-visor run-non-validator --help`.

## 4. Peers

By default the node gossips with a changing set of peers. To pin one, create `~/hl/override_gossip_config.json` (template in [`config/override_gossip_config.example.json`](config/override_gossip_config.example.json)):

```json
{ "root_node_ips": [{ "Ip": "<PUBLIC_PEER_IP>" }], "try_new_peers": false, "chain": "Mainnet" }
```

Put in a peer you picked yourself; `setup-node.sh <ip>` writes the same file. Restart the node after changing it. Peer choice changes latency, so measure with your own peer rather than trusting mine.

I did not test paid peering. [0xArchive](https://0xarchive.io) sells it for about $200 per node IP per month and says it is faster. That figure is theirs, see section 7.

### Peer ranking and rotation

`scripts/peer_rank.py trial` tries each candidate peer on its own for a few minutes (restart the node with only that peer, wait until it is live, run `capture.py`), scores it by median lead over the public WebSocket, share of blocks the node saw first, and node arrival minus block time, and writes the top 3 into the gossip file in rank order. A peer that answers "Peer full" is logged and skipped. The node-specific steps are shell commands you pass in (`--restart-cmd`, `--live-cmd`, `--full-cmd`), so nothing is hardcoded.

`scripts/peer_health.py` watches a stream of `recv_time_ms,lead_ms` lines. It cuts it into windows of 140 matched blocks (about 10 s) and counts how many the node saw first. The test is H0 p=0.6 against H1 p=0.4; a window is flagged when that count is 69 or less (alpha 0.0066, power about 0.99). It asks for a switch when the median lead stays under 20 ms for 5 minutes, or when 3 windows in a row are flagged. `peer_rank.py rotate --current <ip>` then moves to the next ranked peer and logs the restart-to-live seconds; if every ranked peer has been judged unhealthy it stops and tells you to re-run `trial`.

Usage (adjust the commands to your setup; `--capture-cmd` must accept `--name --minutes --out-dir`):

```bash
# rank candidates, 5 minutes each, keep the top 3
python3 scripts/peer_rank.py trial 203.0.113.7 203.0.113.8 203.0.113.9 \
    --minutes 5 --top 3 --gossip-file ~/hl/override_gossip_config.json \
    --restart-cmd "tmux kill-session -t hl; tmux new -d -s hl ~/run-node.sh" \
    --live-cmd "./check-live.sh" --full-cmd "grep -q 'Peer full' ~/node.log"

# watch a live stream; run rotate when a switch is decided
python3 scripts/peer_health.py stream.csv \
    --on-switch "python3 scripts/peer_rank.py rotate --gossip-file ~/hl/override_gossip_config.json --current 203.0.113.7 --restart-cmd '...' --live-cmd '...'"
# options: --window 140 --p0 0.6 --alpha 0.0066 --min-lead-ms 20 --horizon-s 300 --flagged-windows 3
# forget the unhealthy list once a peer is healthy again: peer_rank.py rotate --reset
```

Not done: `capture.py` only writes its CSV at the end of a run, so nothing produces the live `recv_time_ms,lead_ms` stream yet. The monitor logic is tested on synthetic data; I have not run any of this against a real node.

## 5. Disk pruning

The node writes a lot. [`scripts/prune-node-data.sh`](scripts/prune-node-data.sh) deletes output files older than `KEEP_HOURS` (default 6) in the known output folders, then empty directories:

```bash
scripts/prune-node-data.sh --dry-run
KEEP_HOURS=12 scripts/prune-node-data.sh
# hourly via cron:  7 * * * * /path/to/scripts/prune-node-data.sh
```

It only touches regular files under `$HL_DATA` (default `~/hl/data`) in folders it knows about.

## 6. Capture: node vs public WebSocket

[`scripts/capture.py`](scripts/capture.py) uses only the standard library (Python 3.10+). It tails the newest hourly fills file from the node, subscribes to the public `trades` WebSocket for every perp, joins on the fill `tid`, and writes one row per node block. Both sides use the same host clock, so run it on the node and keep the clock synced with chrony.

```bash
# batched node
python3 scripts/capture.py --name batched --mode batched --minutes 30 --out-dir out
# streaming node (restart the node with the streaming flags first)
python3 scripts/capture.py --name streaming --mode streaming --minutes 30 --out-dir out
```

Options: `--data-dir` (default `~/hl/data`), `--coins BTC,ETH` (default `all`), `--out-dir`.

`out/<name>.csv` has one row per node block:

- `node_recv_ns`: when the capture first read a line of that block from disk.
- `ws_first_recv_ns`: when a fill of that block first arrived on the public WebSocket (empty if it never did).
- `lead_ms` = `ws_first_recv_ns - node_recv_ns`. Positive means the node was earlier.

`out/<name>.meta.json` and stdout hold the counts, the median, p10, p90 and the share of blocks where the node was first. Blocks never seen on the WebSocket are counted but have no lead.

## 7. Results

The numbers aren't in yet. I'm treating "the node beats the public API" as the starting assumption, not a finding. The unit is the run, with at least 5 interleaved runs per setup. I'll report p50, p90, p99 and the share of blocks where the node was first, and the claim I care about is the lead in the slow tail, not the typical lead.

Still to do:

1. Node vs the public SDK/API.
2. Default peer vs pinned peer vs public.
3. Pinned peer, batched vs streaming.

For a paid peer, 0xArchive reports a median lead of about 300-340 ms over the public feed (their tweets of 28 Oct and 16 Nov). I did not measure that. It is a lead on pending orders, not finished blocks, so it can't be compared directly with the block leads above.

## 8. Is it worth it?

My current view, not tested here:

- The node gives you L4 (full order book) data and fills with wallet addresses, which opens strategies the public feed can't support.
- Copy trading: public fills and positions already decode most slow wallets, so you don't need a node to copy them. L4 adds resting orders and cancels, which shows intent before the fills and helps with maker wallets. The edge is thin though. A published study of 22 accounts, with a 10 s delay and fees, found a mean net return of -6.96 bp per episode ([SSRN 7684880](https://doi.org/10.2139/ssrn.7684880); exploratory, and the accounts were picked on past profit). I wouldn't run a node for copy trading alone, but it makes sense for wallet-level flow research and rebuilding the book.
- HFT: yes, clearly.
- Medium frequency: probably not for latency. It only pays off if you need L4 data, and you can buy that from a provider like 0xArchive, possibly for less.
- Cost is compute, storage and transfer (section 1) against the provider prices below.

### Provider and peer prices

List prices read on 1 Dec 2026 from each provider's own page or docs. Speed claims are the vendors' and I haven't checked them. Prices change, so check the source.

Paid peers for your own node (Tokyo):

| Provider | Price | Notes |
|---|---|---|
| [0xArchive](https://0xarchive.io/hyperliquid/peering) | $200 / node IP / month | Allowlisted Tokyo peer plus mempool. Docs give no latency figures. |
| Allium Sentry Peer | $200 / IP / month | Peers with the Foundation node, no SLA, no latency figure. |
| Alchemy HyperCore peering | $499 / month | Reserved Tokyo peers, 99.99% SLA. Says it won't make your node faster than other peers. |
| QuickNode | $500+ / month plus a plan | 3 dedicated Tokyo sentry IPs, 99.99% SLA, no latency figure. |
| Free public root peers | $0 | Committed blocks only, contended slots, they rotate. |

Hosted L4 or order-level data, instead of running a node:

| Provider | Price | Notes |
|---|---|---|
| [0xArchive](https://0xarchive.io/pricing) | Free / $49 / $199 / $799 per month; L4 exports $4/GB (min $12.50) | Historical L2/L3/L4 plus a live API. |
| [Hydromancer](https://hydromancer.xyz/pricing) | From $300 / month | Live L4 stream with the user address on each order. |
| [Dwellir](https://www.dwellir.com/docs/hyperliquid/pricing) | $199 / month order-book add-on plus usage | Dedicated cluster from $4,000 / month. |
| [QuickNode](https://www.quicknode.com/pricing) | Plans $49-$249+ / month | No public price for the L4 stream. |
| [CoinAPI](https://www.coinapi.io/datasets/hyperliquid-order-book-l4-data) | No public price | L4 over WebSocket and S3 flat files. |
| [Tardis.dev](https://docs.tardis.dev/historical-data-details/hyperliquid) | No Hyperliquid-specific price | L2 only, no order-level data. |
| [Allium](https://docs.allium.so/historical-data/supported-blockchains/hyperliquid/overview) | No public price | Fills and positions, not order-book-first. |

A hosted provider adds its own network hop, so only your own node (or a Tokyo peer) gives the block-level lead I'm measuring.

## Tests

```bash
pip install pytest && pytest -q
```

The tests use small synthetic fixtures and need no network.

## License

MIT
