#!/usr/bin/env python3
"""Measure how far a local Hyperliquid node's fills output leads the public WebSocket feed.

The node arm tails the newest hourly file of the node's fills output and stamps each line
on arrival. The WebSocket arm subscribes to public `trades` for every coin and stamps each
frame on arrival. Fills are joined by trade id (`tid`). Both stamps use the same host clock
(CLOCK_REALTIME ns), so lead_ms = ws_first_recv - node_first_recv (positive: node earlier).

Standard library only. Run with --help for options.
"""
from __future__ import annotations

import argparse
import base64
import csv
import datetime
import glob
import json
import os
import socket
import ssl
import struct
import sys
import threading
import time
import urllib.request

WS_HOST = "api.hyperliquid.xyz"
INFO_URL = f"https://{WS_HOST}/info"
MODE_DIRS = {"batched": "node_fills_by_block", "streaming": "node_fills_streaming"}


# ---------------------------------------------------------------- parsing / join logic
def parse_iso_ns(s: str) -> int:
    """'2025-01-02T03:04:05.123456789' (optional Z) -> epoch ns, UTC. Fraction up to 9 digits."""
    s = s.rstrip("Z")
    base, _, frac = s.partition(".")
    dt = datetime.datetime.strptime(base, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=datetime.timezone.utc)
    frac_ns = int((frac + "000000000")[:9]) if frac else 0
    return int(dt.timestamp()) * 1_000_000_000 + frac_ns


def parse_node_line(line: bytes | str):
    """One node output line -> (height, block_time, local_time, [tids]) or None if unusable."""
    try:
        j = json.loads(line)
    except (ValueError, TypeError):
        return None
    if not isinstance(j, dict) or j.get("block_number") is None:
        return None
    tids = []
    for ev in j.get("events") or []:
        try:
            tids.append(ev[1]["tid"])
        except (KeyError, IndexError, TypeError):
            continue
    return j["block_number"], j.get("block_time"), j.get("local_time"), tids


def parse_ws_trades(msg: bytes | str, min_time_ms: float = 0):
    """Public WS message -> tids of live (non-snapshot) trades newer than min_time_ms."""
    try:
        j = json.loads(msg)
    except (ValueError, TypeError):
        return []
    if not isinstance(j, dict) or j.get("channel") != "trades":
        return []
    out = []
    for tr in j.get("data") or []:
        if not isinstance(tr, dict) or tr.get("isSnapshot") or "tid" not in tr:
            continue
        if tr.get("time", 0) < min_time_ms:
            continue
        out.append(tr["tid"])
    return out


class Collector:
    """Thread-safe store of first-seen stamps per block (node) and per tid (WS)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.blocks: dict = {}
        self.ws_tid: dict = {}
        self.stats = {"node_lines": 0, "ws_trades": 0, "ws_frames": 0, "ws_reconnects": 0}

    def add_node_line(self, line: bytes | str, recv_ns: int) -> None:
        p = parse_node_line(line)
        if p is None:
            return
        h, block_time, local_time, tids = p
        with self.lock:
            self.stats["node_lines"] += 1
            b = self.blocks.setdefault(
                h,
                {"block_time": block_time, "local_time": local_time, "recv_ns": recv_ns,
                 "tids": set(), "lines": 0},
            )
            b["lines"] += 1
            b["tids"].update(tids)

    def add_ws_message(self, msg: bytes | str, recv_ns: int, min_time_ms: float = 0) -> None:
        tids = parse_ws_trades(msg, min_time_ms)
        with self.lock:
            self.stats["ws_frames"] += 1
            for t in tids:
                self.stats["ws_trades"] += 1
                self.ws_tid.setdefault(t, recv_ns)

    def rows(self):
        """One row per node block: lead of the first WS sighting of any of its fills."""
        out = []
        with self.lock:
            for h in sorted(self.blocks):
                b = self.blocks[h]
                seen = [self.ws_tid[t] for t in b["tids"] if t in self.ws_tid]
                ws_first = min(seen) if seen else None
                lead = None if ws_first is None else round((ws_first - b["recv_ns"]) / 1e6, 3)
                out.append([h, b["block_time"], b["local_time"], b["recv_ns"], ws_first, lead,
                            len(b["tids"]), len(seen), b["lines"]])
        return out


CSV_HEADER = ["height", "block_time", "node_local_time", "node_recv_ns", "ws_first_recv_ns",
              "lead_ms", "n_tids", "n_tids_seen_on_ws", "node_lines"]


def summarize(rows) -> dict:
    """Median / p10 / p90 / share-positive of lead_ms over blocks that were seen on WS."""
    leads = sorted(r[5] for r in rows if r[5] is not None)
    if not leads:
        return {"blocks": len(rows), "blocks_with_ws": 0}

    def q(p):
        return leads[min(len(leads) - 1, int(p * len(leads)))]

    return {"blocks": len(rows), "blocks_with_ws": len(leads), "median_ms": q(0.5),
            "p10_ms": q(0.1), "p90_ms": q(0.9),
            "share_node_first": round(sum(1 for x in leads if x > 0) / len(leads), 4)}


# ---------------------------------------------------------------- minimal WebSocket client
def parse_ws_frames(buf: bytes):
    """Split server->client frames (unmasked) from buf -> ([(opcode, payload)], remaining)."""
    frames = []
    while len(buf) >= 2:
        op, ln, o = buf[0] & 15, buf[1] & 127, 2
        if ln == 126:
            if len(buf) < 4:
                break
            ln, o = struct.unpack(">H", buf[2:4])[0], 4
        elif ln == 127:
            if len(buf) < 10:
                break
            ln, o = struct.unpack(">Q", buf[2:10])[0], 10
        if len(buf) < o + ln:
            break
        frames.append((op, buf[o:o + ln]))
        buf = buf[o + ln:]
    return frames, buf


def encode_ws_text(txt: str) -> bytes:
    """Client->server masked text frame."""
    d, m, n = txt.encode(), os.urandom(4), len(txt.encode())
    hdr = bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n)
    return b"\x81" + hdr + m + bytes(b ^ m[i % 4] for i, b in enumerate(d))


def read_http_head(recv, max_bytes: int = 16384):
    """Read until the end of the HTTP header; raise if the peer closes or sends too much."""
    r = b""
    while b"\r\n\r\n" not in r:
        chunk = recv(4096)
        if not chunk:
            raise ConnectionError("connection closed during handshake")
        r += chunk
        if len(r) > max_bytes:
            raise ConnectionError("handshake header too large")
    head, rest = r.split(b"\r\n\r\n", 1)
    return head, rest


def ws_connect():
    s = socket.create_connection((WS_HOST, 443), timeout=10)
    s = ssl.create_default_context().wrap_socket(s, server_hostname=WS_HOST)
    key = base64.b64encode(os.urandom(16)).decode()
    s.sendall((f"GET /ws HTTP/1.1\r\nHost: {WS_HOST}\r\nUpgrade: websocket\r\n"
               f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
               "Sec-WebSocket-Version: 13\r\n\r\n").encode())
    head, rest = read_http_head(s.recv)
    if b" 101 " not in head.split(b"\r\n")[0]:
        raise ConnectionError(head[:80])
    s.settimeout(5)
    return s, rest


# ---------------------------------------------------------------- threads
def newest_file(base: str):
    files = glob.glob(os.path.join(base, "*", "*"))
    if not files:
        return None
    def key(p):
        hour = os.path.basename(p)
        return os.path.basename(os.path.dirname(p)), int(hour) if hour.isdigit() else -1

    return max(files, key=key)


def node_loop(col: Collector, base: str, stop: threading.Event):
    cur, f, buf = None, None, b""
    while not stop.is_set():
        p = newest_file(base)
        if p and p != cur:
            if f:  # drain the previous hour before switching
                buf += f.read()
                *lines, buf = buf.split(b"\n")
                now = time.time_ns()
                for ln in lines:
                    col.add_node_line(ln, now)
                f.close()
            f = open(p, "rb")
            if cur is None:
                f.seek(0, 2)  # first file: start at the end, ignore history
            cur, buf = p, b""
        if not f:
            time.sleep(0.05)
            continue
        chunk = f.read(1 << 20)
        if not chunk:
            time.sleep(0.0005)
            continue
        now = time.time_ns()
        *lines, buf = (buf + chunk).split(b"\n")
        for ln in lines:
            col.add_node_line(ln, now)


def ws_loop(col: Collector, coins, stop: threading.Event, t0_ns: int):
    while not stop.is_set():
        try:
            s, buf = ws_connect()
            for c in coins:
                s.sendall(encode_ws_text(json.dumps(
                    {"method": "subscribe", "subscription": {"type": "trades", "coin": c}})))
            recv_ns = time.time_ns()
            while not stop.is_set():
                frames, buf = parse_ws_frames(buf)
                for op, payload in frames:
                    if op in (0, 1):
                        col.add_ws_message(payload, recv_ns, t0_ns / 1e6 - 5000)
                try:
                    chunk = s.recv(1 << 16)
                except socket.timeout:
                    s.sendall(encode_ws_text('{"method":"ping"}'))
                    continue
                if not chunk:
                    raise EOFError
                recv_ns = time.time_ns()
                buf += chunk
        except Exception as e:  # reconnect on any transport error
            col.stats["ws_reconnects"] += 1
            sys.stderr.write(f"ws error: {e!r}\n")
            time.sleep(1)


def list_coins() -> list[str]:
    req = urllib.request.Request(INFO_URL, json.dumps({"type": "meta"}).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return [u["name"] for u in json.load(r)["universe"]]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--name", default="run", help="run label, used for output file names")
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--mode", choices=sorted(MODE_DIRS), default="batched",
                    help="which node output to tail (batched: node_fills_by_block, "
                         "streaming: node_fills_streaming)")
    ap.add_argument("--data-dir", default=os.path.expanduser("~/hl/data"),
                    help="node data root (default ~/hl/data)")
    ap.add_argument("--coins", default="all",
                    help="comma-separated coins, or 'all' for every perp in the universe")
    ap.add_argument("--out-dir", default="out")
    args = ap.parse_args(argv)

    base = os.path.join(args.data_dir, MODE_DIRS[args.mode], "hourly")
    coins = list_coins() if args.coins == "all" else [c for c in args.coins.split(",") if c]
    os.makedirs(args.out_dir, exist_ok=True)

    col, stop, t0 = Collector(), threading.Event(), time.time_ns()
    for fn, a in ((node_loop, (col, base, stop)), (ws_loop, (col, coins, stop, t0))):
        threading.Thread(target=fn, args=a, daemon=True).start()
    try:
        time.sleep(args.minutes * 60)
    except KeyboardInterrupt:
        pass
    stop.set()
    time.sleep(1.5)

    rows = col.rows()
    csv_path = os.path.join(args.out_dir, f"{args.name}.csv")
    with open(csv_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(CSV_HEADER)
        w.writerows(rows)
    result = {"run": args.name, "mode": args.mode, "minutes": args.minutes, **col.stats,
              **summarize(rows)}
    with open(os.path.join(args.out_dir, f"{args.name}.meta.json"), "w") as f:
        json.dump(result, f, indent=2)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
