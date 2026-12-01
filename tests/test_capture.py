import json

import capture as c


def node_line(h, tids, local="2025-01-02T03:04:05.500000000"):
    return json.dumps({"block_number": h, "block_time": "2025-01-02T03:04:05.400",
                       "local_time": local,
                       "events": [["0xabc", {"tid": t, "px": "1"}] for t in tids]})


def ws_msg(tids, snapshot=False, time_ms=2_000):
    data = [{"tid": t, "time": time_ms, **({"isSnapshot": True} if snapshot else {})}
            for t in tids]
    return json.dumps({"channel": "trades", "data": data})


def test_parse_iso_ns():
    assert c.parse_iso_ns("1970-01-01T00:00:01.5Z") == 1_500_000_000
    assert c.parse_iso_ns("1970-01-01T00:00:00.123456789") == 123_456_789
    assert c.parse_iso_ns("1970-01-01T00:00:02") == 2_000_000_000


def test_parse_node_line():
    assert c.parse_node_line(node_line(7, [1, 2]))[0::3] == (7, [1, 2])
    assert c.parse_node_line("not json") is None
    assert c.parse_node_line('{"no_block": 1}') is None
    assert c.parse_node_line(json.dumps({"block_number": 1, "events": [["x"], 5]}))[3] == []


def test_parse_ws_trades_filters():
    assert c.parse_ws_trades(ws_msg([1, 2])) == [1, 2]
    assert c.parse_ws_trades(ws_msg([1], snapshot=True)) == []
    assert c.parse_ws_trades(ws_msg([1], time_ms=100), min_time_ms=1000) == []
    assert c.parse_ws_trades('{"channel": "pong"}') == []
    assert c.parse_ws_trades("garbage") == []


def test_join_lead_and_first_seen():
    col = c.Collector()
    col.add_node_line(node_line(1, [10, 11]), 1_000_000_000)
    col.add_node_line(node_line(2, [20]), 2_000_000_000)
    col.add_node_line(node_line(3, [30]), 3_000_000_000)
    col.add_ws_message(ws_msg([11]), 1_050_000_000)  # 50 ms after node
    col.add_ws_message(ws_msg([10]), 1_090_000_000)  # later sighting of same block ignored (min)
    col.add_ws_message(ws_msg([20]), 1_990_000_000)  # WS earlier: -10 ms
    rows = col.rows()
    assert [r[0] for r in rows] == [1, 2, 3]
    assert rows[0][5] == 50.0 and rows[0][7] == 2
    assert rows[1][5] == -10.0
    assert rows[2][4] is None and rows[2][5] is None  # never seen on WS
    # first WS sighting per tid wins
    col.add_ws_message(ws_msg([30]), 3_100_000_000)
    col.add_ws_message(ws_msg([30]), 3_050_000_000)
    assert col.rows()[2][5] == 100.0


def test_node_block_first_line_stamp_kept():
    col = c.Collector()
    col.add_node_line(node_line(1, [1]), 100)
    col.add_node_line(node_line(1, [2]), 900)
    b = col.blocks[1]
    assert b["recv_ns"] == 100 and b["tids"] == {1, 2} and b["lines"] == 2


def test_summarize():
    rows = [[1, 0, 0, 0, 0, x, 1, 1, 1] for x in (10.0, 20.0, 30.0, -5.0)]
    rows.append([5, 0, 0, 0, None, None, 1, 0, 1])
    s = c.summarize(rows)
    assert s["blocks"] == 5 and s["blocks_with_ws"] == 4
    assert s["median_ms"] == 20.0 and s["share_node_first"] == 0.75
    assert c.summarize([]) == {"blocks": 0, "blocks_with_ws": 0}


def test_ws_frame_roundtrip():
    small = b"\x81\x05hello"
    big_payload = b"x" * 300
    big = b"\x81\x7e" + (300).to_bytes(2, "big") + big_payload
    frames, rest = c.parse_ws_frames(small + big + b"\x81\x05he")
    assert frames == [(1, b"hello"), (1, big_payload)]
    assert rest == b"\x81\x05he"  # partial frame kept


def test_encode_ws_text_masked():
    f = c.encode_ws_text("hi")
    assert f[0] == 0x81 and f[1] == 0x82
    mask, body = f[2:6], f[6:]
    assert bytes(b ^ mask[i % 4] for i, b in enumerate(body)) == b"hi"


def test_newest_file(tmp_path):
    for d, h in (("20250102", "9"), ("20250102", "10"), ("20250101", "23")):
        (tmp_path / d).mkdir(exist_ok=True)
        (tmp_path / d / h).write_text("")
    assert c.newest_file(str(tmp_path)).endswith("20250102/10")
    assert c.newest_file(str(tmp_path / "nope")) is None


def test_read_http_head_closed_raises():
    import pytest
    with pytest.raises(ConnectionError):
        c.read_http_head(lambda n: b"")


def test_read_http_head_too_large_raises():
    import pytest
    with pytest.raises(ConnectionError):
        c.read_http_head(lambda n: b"x" * n, max_bytes=100)


def test_read_http_head_ok():
    chunks = iter([b"HTTP/1.1 101 OK\r\nA: b\r\n", b"\r\nrest"])
    head, rest = c.read_http_head(lambda n: next(chunks))
    assert head.startswith(b"HTTP/1.1 101") and rest == b"rest"
