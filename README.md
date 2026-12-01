# hyperliquid-node-streaming

How I set up a Hyperliquid **non-validator node with streaming output**, and how I measured how far it leads the public WebSocket feed. Everything here is the streaming setup only: install, run flags, peers, disk pruning and the capture script.

## 1. Machine

What I used (adjust to taste):

| | |
|---|---|
| Instance | AWS m8i.4xlarge class (16 vCPU, 64 GiB RAM) |
| Disk | ~1 TB gp3 |
| Region | Tokyo (ap-northeast-1), chosen for network distance to the Hyperliquid validators |
| OS | Ubuntu LTS, run as a normal user |

Open inbound TCP 4001-4010 in the security group/firewall (gossip) and keep SSH closed to the world.

### Cost

| Item | Price |
|---|---|
| Instance, on-demand | $1.09368 / h |
| gp3 storage | $0.096 / GB-month |
| Data transfer | ~$0.19 / box-hour |
| Public IPv4 | $0.005 / h |

## 2. Install (mainnet non-validator)

```bash
scripts/setup-node.sh            # downloads hl-visor to ~/hl, writes ~/visor.json
scripts/setup-node.sh 203.0.113.7  # same, and pins one peer (see Peers)
```

The script refuses to run as root and uses no `sudo`; the only thing it needs from you is a writable home directory and the firewall rule above. It downloads `hl-visor` from `binaries.hyperliquid.xyz`; check Hyperliquid's docs for how to verify the binary signature before running it.

## 3. Run flags

Two modes. Output lands in `~/hl/data/`.

**Batched** – the node writes fills in buffered per-block batches:

```bash
cd ~/hl && ./hl-visor run-non-validator --write-trades --write-fills --write-order-statuses --write-raw-book-diffs --replica-cmds-style actions-and-responses --batch-by-block
# read: ~/hl/data/node_fills_by_block/hourly/<YYYYMMDD>/<hour>
```

**Streaming** – each block's data is written as soon as it is produced, unbuffered:

```bash
cd ~/hl && ./hl-visor run-non-validator --write-trades --write-fills --write-order-statuses --write-raw-book-diffs --replica-cmds-style actions-and-responses \
    --stream-with-block-info --disable-output-file-buffering
# read: ~/hl/data/node_fills_streaming/hourly/<YYYYMMDD>/<hour>
```

Run it under tmux/screen or a user-level service so it survives your SSH session. These are the flags used on the measurement box (both modes share the same write flags; only `--batch-by-block` vs `--stream-with-block-info --disable-output-file-buffering` differs); run `./hl-visor run-non-validator --help` if yours differs.

## 4. Peers

By default the node gossips with a changing set of peers. To pin a public peer, create `~/hl/override_gossip_config.json` (template: [`config/override_gossip_config.example.json`](config/override_gossip_config.example.json)):

```json
{ "root_node_ips": [{ "Ip": "<PUBLIC_PEER_IP>" }], "try_new_peers": false, "chain": "Mainnet" }
```

Replace `<PUBLIC_PEER_IP>` with a peer you have chosen; `setup-node.sh <ip>` writes the same file. Restart the node after changing it. Peer choice affects latency, so measure with your peer, not mine.

**Paid peering.** Paid peering such as [0xArchive](https://0xarchive.io) costs about $200/month per node IP and would likely be faster. This is an estimate, not a measurement: I did not test it, so there is no number here.

## 5. Disk pruning

The node writes a lot. [`scripts/prune-node-data.sh`](scripts/prune-node-data.sh) deletes output files older than `KEEP_HOURS` (default 6) in the known output folders, then empty directories:

```bash
scripts/prune-node-data.sh --dry-run          # list what would go
KEEP_HOURS=12 scripts/prune-node-data.sh
# e.g. hourly via cron:  7 * * * * /path/to/scripts/prune-node-data.sh
```

It only touches regular files under `$HL_DATA` (default `~/hl/data`) subfolders it knows about.

## 6. Capture: node vs public WebSocket

[`scripts/capture.py`](scripts/capture.py) (standard library only, Python 3.10+) tails the newest hourly file of the node's fills output, subscribes to the public `trades` WebSocket for every perp, joins by fill `tid`, and writes one row per node block. Both sides are stamped with the same host clock, so run it on the node itself and keep the clock synced (chrony).

```bash
# batched node
python3 scripts/capture.py --name batched --mode batched --minutes 30 --out-dir out
# streaming node (restart the node with the streaming flags first)
python3 scripts/capture.py --name streaming --mode streaming --minutes 30 --out-dir out
```

Options: `--data-dir` (default `~/hl/data`), `--coins BTC,ETH` (default `all`), `--out-dir`.

### Reading the output

`out/<name>.csv` has one row per node block:

- `node_recv_ns`: when the capture first read a line of that block from disk.
- `ws_first_recv_ns`: first time any fill of that block arrived on the public WS (empty if never seen).
- `lead_ms` = `ws_first_recv_ns - node_recv_ns`. **Positive = node was earlier.**

`out/<name>.meta.json` and stdout hold counts plus median, p10, p90 and the share of blocks where the node was first. Blocks never seen on the WS are counted but have no lead.

## 7. Results

Open question: **is running your own Hyperliquid node worth it?** That the node beats the public API is the premise here, not the finding. Unit of analysis is the run (at least 5 interleaved runs per setup). Report p50, p90, p99 and the share of blocks where the node was first; the claim is a lead in the slow tail, not a typical lead.

> TODO: numbers will be added when the study finishes. Measured comparisons:
> 1. Node vs public SDK/API (baseline).
> 2. Default peer vs pinned peer vs public.
> 3. Pinned peer, batched vs streaming output.
>
> Estimate, **not measured**: a paid peer (see section 4). Its gain stays blank until it has a cited source.

### Is it worth it?

- **Data:** the node gives L4 (full order book) data and fills, which enables strategies the public feed cannot.
- **HFT:** clearly worth it.
- **Medium frequency:** probably not for latency. Worth it only if you need L4 data, which you can also buy from a provider such as 0xArchive, possibly for less.
- **Cost:** compute, storage and transfer, see the cost table in section 1, against provider prices.

## Tests

```bash
pip install pytest ruff && pytest -q && ruff check .
```

Tests use small synthetic fixtures and need no network. CI also runs shellcheck and a gitleaks secret scan.

## License

MIT
