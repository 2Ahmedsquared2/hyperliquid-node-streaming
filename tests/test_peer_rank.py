import json

import peer_rank as pr

BT = "2025-01-02T03:04:05.000000000"


def rows(leads, feed_ms=30.0):
    base = pr.parse_iso_ns(BT)
    out = []
    for i, ld in enumerate(leads):
        out.append({"block_time": BT, "node_recv_ns": str(base + int(feed_ms * 1e6)),
                    "lead_ms": "" if ld is None else str(ld)})
    return out


def test_score_median_pct_first_and_feed_age():
    s = pr.score_rows(rows([10, 20, 30, -5, None]))
    assert s["n"] == 4 and s["lead_p50"] == 15 and s["first_pct"] == 75.0
    assert abs(s["feed_age_p50"] - 30.0) < 1e-3


def test_score_empty():
    assert pr.score_rows(rows([None]))["n"] == 0


def test_rank_orders_by_median_and_drops_failed_and_empty():
    res = [{"peer": "a", "n": 50, "lead_p50": 10.0}, {"peer": "b", "n": 50, "lead_p50": 40.0},
           {"peer": "c", "n": 0, "lead_p50": None}, {"peer": "d", "n": 50, "lead_p50": 25.0},
           {"peer": "e", "n": 50, "lead_p50": 5.0}, {"peer": "f", "failed": "peer_full"}]
    assert [r["peer"] for r in pr.rank(res)] == ["b", "d", "a", "e"]
    assert [r["peer"] for r in pr.rank(res, top=3)] == ["b", "d", "a"]


def test_gossip_config_in_rank_order(tmp_path):
    p = tmp_path / "g.json"
    pr.write_gossip_config(["10.0.0.2", "10.0.0.1"], str(p))
    j = json.loads(p.read_text())
    assert j == {"root_node_ips": [{"Ip": "10.0.0.2"}, {"Ip": "10.0.0.1"}],
                 "try_new_peers": False, "chain": "Mainnet"}


def test_next_peer_skips_current_and_wraps():
    assert pr.next_peer(["a", "b", "c"], "a") == "b"
    assert pr.next_peer(["a", "b", "c"], "c") == "a"
    assert pr.next_peer(["a"], "a") is None
    assert pr.next_peer([], None) is None


def test_rank_ties_keep_input_order():
    res = [{"peer": "x", "n": 9, "lead_p50": 10.0}, {"peer": "y", "n": 9, "lead_p50": 10.0}]
    assert [r["peer"] for r in pr.rank(res)] == ["x", "y"]


def test_next_peer_skips_tried_and_stops_when_every_peer_is_unhealthy():
    assert pr.next_peer(["a", "b", "c"], "a", tried={"a", "b"}) == "c"
    assert pr.next_peer(["a", "b", "c"], "c", tried={"a", "b", "c"}) is None
