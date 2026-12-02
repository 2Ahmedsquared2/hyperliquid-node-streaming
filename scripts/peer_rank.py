#!/usr/bin/env python3
"""Rank candidate peers with short single-peer trials, then write the top ones to the
node's gossip override file in rank order.

Trial for one candidate: write a config with only that peer, restart the node, wait until
it is live (a candidate that answers "Peer full" is logged and skipped), run capture.py for
`--minutes`, and score the capture CSV: median lead over the public WebSocket, share of
blocks the node saw first, and node arrival minus block time. Rank by median lead.

All node-specific steps are shell commands you pass in, so nothing here knows your paths.
Standard library only.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import statistics
import subprocess
import sys
import time

from capture import parse_iso_ns


def score_rows(rows) -> dict:
    """rows: dicts with block_time, node_recv_ns, lead_ms ('' when the block was not matched)."""
    leads, ages = [], []
    for r in rows:
        try:
            ages.append(int(r["node_recv_ns"]) / 1e6 - parse_iso_ns(r["block_time"]) / 1e6)
        except (KeyError, ValueError, TypeError):
            pass
        if r.get("lead_ms") not in (None, ""):
            leads.append(float(r["lead_ms"]))
    if not leads:
        return {"n": 0, "lead_p50": None, "first_pct": None, "feed_age_p50": None}
    return {"n": len(leads), "lead_p50": statistics.median(leads),
            "first_pct": 100.0 * sum(1 for x in leads if x > 0) / len(leads),
            "feed_age_p50": statistics.median(ages) if ages else None}


def score_csv(path: str) -> dict:
    with open(path, newline="") as f:
        return score_rows(list(csv.DictReader(f)))


def rank(results, top=None):
    ok = [r for r in results if r.get("n") and r.get("lead_p50") is not None]
    ok.sort(key=lambda r: -r["lead_p50"])
    return ok[:top] if top else ok


def write_gossip_config(ips, path: str, chain: str = "Mainnet") -> None:
    cfg = {"root_node_ips": [{"Ip": ip} for ip in ips], "try_new_peers": False, "chain": chain}
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f)
    os.replace(tmp, path)


def next_peer(ranked, current, tried=()):
    """Next peer after `current` in rank order, wrapping, skipping peers already judged
    unhealthy (`tried`). None when no other usable peer is left."""
    skip = set(tried) | {current}
    start = ranked.index(current) + 1 if current in ranked else 0
    for i in range(len(ranked)):
        p = ranked[(start + i) % len(ranked)]
        if p not in skip:
            return p
    return None


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S ") + msg, flush=True)


def sh(cmd: str) -> int:
    return subprocess.call(cmd, shell=True)


def wait_live(live_cmd: str, full_cmd: str | None, timeout_s: int):
    """Returns 'live', 'peer_full' or 'timeout'."""
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        if sh(live_cmd) == 0:
            return "live"
        if full_cmd and sh(full_cmd) == 0:
            return "peer_full"
        time.sleep(2)
    return "timeout"


def switch_to(ips, a) -> float | None:
    """Write config, restart, wait live. Returns restart-to-live seconds or None."""
    write_gossip_config(ips, a.gossip_file)
    t0 = time.time()
    sh(a.restart_cmd)
    state = wait_live(a.live_cmd, a.full_cmd, a.live_timeout)
    secs = time.time() - t0
    log(f"switch to {ips}: {state}, restart-to-live {secs:.0f} s")
    return secs if state == "live" else None


def cmd_trial(a) -> int:
    results = []
    for ip in a.candidates:
        log(f"trial {ip}")
        write_gossip_config([ip], a.gossip_file)
        t0 = time.time()
        sh(a.restart_cmd)
        state = wait_live(a.live_cmd, a.full_cmd, a.live_timeout)
        if state != "live":
            log(f"{ip} skipped: {state}")
            results.append({"peer": ip, "failed": state})
            continue
        secs = time.time() - t0
        out = os.path.join(a.out_dir, f"trial_{ip}.csv")
        sh(f"{a.capture_cmd} --name trial_{ip} --minutes {a.minutes} --out-dir {a.out_dir}")
        if not os.path.exists(out):
            results.append({"peer": ip, "failed": "no_capture"})
            continue
        s = score_csv(out)
        s.update(peer=ip, restart_to_live_s=round(secs))
        results.append(s)
        log(f"{ip}: {s}")
    ranked = rank(results, top=a.top)
    with open(os.path.join(a.out_dir, "peer_rank.json"), "w") as f:
        json.dump({"results": results, "ranked": ranked}, f, indent=1)
    if not ranked:
        log("no usable peer")
        return 3
    write_gossip_config([r["peer"] for r in ranked], a.gossip_file)
    log("gossip peers in rank order: " + " ".join(r["peer"] for r in ranked))
    return 0


def cmd_rotate(a) -> int:
    tried_path = os.path.join(a.out_dir, "tried.json")
    if a.reset:
        if os.path.exists(tried_path):
            os.remove(tried_path)
        return 0
    with open(os.path.join(a.out_dir, "peer_rank.json")) as f:
        ranked = [r["peer"] for r in json.load(f)["ranked"]]
    tried = set(json.load(open(tried_path))) if os.path.exists(tried_path) else set()
    if a.current:
        tried.add(a.current)
    nxt = next_peer(ranked, a.current, tried)
    if nxt is None:
        log("every ranked peer was judged unhealthy since the last good window; "
            "re-run `trial` instead of rotating")
        return 5
    json.dump(sorted(tried), open(tried_path, "w"))
    # Next peer first, then the rest in rank order, so the node tries it first.
    order = [nxt] + [p for p in ranked if p != nxt]
    return 0 if switch_to(order, a) is not None else 4


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--gossip-file", help="override_gossip_config.json path")
        p.add_argument("--restart-cmd", help="shell command that restarts the node")
        p.add_argument("--live-cmd", help="exit 0 when the node is live")
        p.add_argument("--full-cmd", help="exit 0 when the log shows 'Peer full' for the peer")
        p.add_argument("--live-timeout", type=int, default=360)
        p.add_argument("--out-dir", default=".")

    t = sub.add_parser("trial", help="trial each candidate and write the ranked config")
    common(t)
    t.add_argument("candidates", nargs="+")
    t.add_argument("--minutes", type=float, default=5.0)
    t.add_argument("--top", type=int, default=3)
    t.add_argument("--capture-cmd", default="python3 scripts/capture.py",
                   help="capture.py command; must accept --name --minutes --out-dir "
                        "(adjust to your capture.py options)")
    r = sub.add_parser("rotate", help="move to the next ranked peer")
    common(r)
    r.add_argument("--current", help="peer in use now (it is marked unhealthy)")
    r.add_argument("--reset", action="store_true", help="forget the unhealthy list "
                   "(run when a peer has been healthy again)")
    a = ap.parse_args(argv)
    if not (a.cmd == "rotate" and a.reset):
        for need in ("gossip_file", "restart_cmd", "live_cmd"):
            if not getattr(a, need):
                ap.error("--" + need.replace("_", "-") + " is required")
    return cmd_trial(a) if a.cmd == "trial" else cmd_rotate(a)


if __name__ == "__main__":
    sys.exit(main())
