#!/usr/bin/env python3
"""Peer-health monitor: decide when to move the node to the next ranked peer.

Every matched block gives a lead (ms, positive = node saw it before the public WebSocket).
Blocks are grouped into non-overlapping windows of `window` matched blocks (140, about 10 s).
Per window, X = number of blocks the node saw first. Test H0: p = 0.6 against H1: p = 0.4
(Neyman-Pearson, lower tail): flag the window when X <= threshold. With n = 140 and
alpha = 0.0066 the threshold is 69 (power against p = 0.4 is about 0.99).

Switch when the median lead over the last `horizon_s` seconds is below `min_lead_ms`, or
when `flagged_windows` windows in a row were flagged.

Input for the CLI is a stream of "recv_time_ms,lead_ms" lines (stdin or a file followed
like tail -f). Standard library only.
"""
from __future__ import annotations

import argparse
import collections
import dataclasses
import statistics
import subprocess
import sys
import time
from math import comb


def binom_cdf(k: int, n: int, p: float) -> float:
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))


def np_threshold(n: int, p0: float, alpha: float) -> int:
    """Largest k with P(X <= k | p0) <= alpha. -1 means never flag."""
    if n <= 0:
        raise ValueError("window must be positive")
    k = -1
    while k < n and binom_cdf(k + 1, n, p0) <= alpha:
        k += 1
    return k


@dataclasses.dataclass
class Window:
    n: int
    node_first: int
    median_lead_ms: float
    flagged: bool


@dataclasses.dataclass
class Decision:
    switch: bool
    reason: str


class PeerMonitor:
    def __init__(self, window=140, threshold=69, min_lead_ms=20.0, horizon_s=300.0,
                 flagged_windows=3):
        self.window, self.threshold = window, threshold
        self.min_lead_ms, self.horizon_ms = min_lead_ms, horizon_s * 1000.0
        self.flagged_windows = flagged_windows
        self.reset()

    def reset(self):
        self._cur = []
        self._samples = collections.deque()  # (t_ms, lead_ms) inside the horizon
        self._t0 = None
        self._streak = 0

    def add(self, t_ms: float, lead_ms: float):
        """Add one matched block. Returns a Window when this block completes one."""
        if self._t0 is None:
            self._t0 = t_ms
        self._samples.append((t_ms, lead_ms))
        while self._samples and self._samples[0][0] < t_ms - self.horizon_ms:
            self._samples.popleft()
        self._cur.append(lead_ms)
        if len(self._cur) < self.window:
            return None
        first = sum(1 for x in self._cur if x > 0)
        w = Window(len(self._cur), first, statistics.median(self._cur), first <= self.threshold)
        self._cur = []
        self._streak = self._streak + 1 if w.flagged else 0
        return w

    def decision(self, now_ms: float) -> Decision:
        if self._streak >= self.flagged_windows:
            return Decision(True, f"{self._streak} flagged windows in a row")
        covered = self._t0 is not None and now_ms - self._t0 >= self.horizon_ms
        if covered and self._samples:
            med = statistics.median(x for _, x in self._samples)
            if med < self.min_lead_ms:
                return Decision(True, f"median lead {med:.1f} ms < {self.min_lead_ms:g} ms "
                                      f"over {self.horizon_ms / 1000:g} s")
        return Decision(False, "ok")


def parse_stream_line(line: str):
    """'recv_time_ms,lead_ms' -> (float, float); None for headers, blanks and unmatched."""
    a, _, b = line.strip().partition(",")
    try:
        return float(a), float(b)
    except ValueError:
        return None


def follow(path: str):
    """Yield lines from a file, waiting for new ones (stdin when path is '-')."""
    if path == "-":
        yield from sys.stdin
        return
    with open(path) as f:
        while True:
            line = f.readline()
            if line:
                yield line
            else:
                time.sleep(0.2)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("stream", help="file of 'recv_time_ms,lead_ms' lines, or - for stdin")
    ap.add_argument("--window", type=int, default=140)
    ap.add_argument("--p0", type=float, default=0.6)
    ap.add_argument("--alpha", type=float, default=0.0066)
    ap.add_argument("--min-lead-ms", type=float, default=20.0)
    ap.add_argument("--horizon-s", type=float, default=300.0)
    ap.add_argument("--flagged-windows", type=int, default=3)
    ap.add_argument("--on-switch", help="shell command to run when a switch is decided "
                                        "(for example: peer_rank.py rotate ...); exit after it")
    a = ap.parse_args(argv)
    thr = np_threshold(a.window, a.p0, a.alpha)
    m = PeerMonitor(a.window, thr, a.min_lead_ms, a.horizon_s, a.flagged_windows)
    print(f"window={a.window} flag when node-first <= {thr}", flush=True)
    for line in follow(a.stream):
        rec = parse_stream_line(line)
        if rec is None:
            continue
        w = m.add(*rec)
        if w:
            print(f"window n={w.n} node_first={w.node_first} median={w.median_lead_ms:.1f} ms "
                  f"{'FLAG' if w.flagged else 'ok'}", flush=True)
        d = m.decision(rec[0])
        if d.switch:
            print(f"SWITCH: {d.reason}", flush=True)
            if a.on_switch:
                return subprocess.call(a.on_switch, shell=True)
            return 10
    return 0


if __name__ == "__main__":
    sys.exit(main())
