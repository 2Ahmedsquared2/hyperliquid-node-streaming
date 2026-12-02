import pytest

import peer_health as ph


def test_threshold_matches_article_numbers():
    assert ph.np_threshold(140, 0.6, 0.0066) == 69
    assert ph.binom_cdf(69, 140, 0.6) <= 0.0066 < ph.binom_cdf(70, 140, 0.6)
    assert ph.binom_cdf(69, 140, 0.4) == pytest.approx(0.99, abs=0.002)  # power


def test_threshold_edge_cases():
    assert ph.np_threshold(10, 0.5, 0.0) == -1  # never flag
    assert ph.np_threshold(10, 0.5, 1.0) == 10
    with pytest.raises(ValueError):
        ph.np_threshold(0, 0.6, 0.01)


def test_window_flags_only_at_or_below_threshold():
    m = ph.PeerMonitor(window=140, threshold=69)
    wins = [w for i in range(140) if (w := m.add(i * 70, 5.0 if i < 70 else -5.0))]
    assert len(wins) == 1 and wins[0].node_first == 70 and not wins[0].flagged
    m = ph.PeerMonitor(window=140, threshold=69)
    wins = [w for i in range(140) if (w := m.add(i * 70, 5.0 if i < 69 else -5.0))]
    assert wins[0].node_first == 69 and wins[0].flagged


def test_no_window_until_full_and_windows_do_not_overlap():
    m = ph.PeerMonitor(window=4, threshold=1)
    out = [m.add(t, 1.0) for t in range(0, 9000, 1000)]
    assert [w is not None for w in out] == [False, False, False, True, False, False, False, True, False]


def test_switch_when_median_lead_low_for_whole_horizon():
    m = ph.PeerMonitor(window=10, threshold=-1, min_lead_ms=20, horizon_s=300, flagged_windows=99)
    d = None
    for i in range(10 * 61):  # 610 blocks, 0.5 s apart = 305 s, lead 10 ms
        m.add(i * 500, 10.0)
        d = m.decision(i * 500)
    assert d.switch and "median lead" in d.reason


def test_no_switch_before_horizon_covered_or_when_lead_ok():
    m = ph.PeerMonitor(window=10, threshold=-1, min_lead_ms=20, horizon_s=300, flagged_windows=99)
    for i in range(100):  # 50 s only
        m.add(i * 500, 10.0)
    assert not m.decision(99 * 500).switch
    m = ph.PeerMonitor(window=10, threshold=-1, min_lead_ms=20, horizon_s=300, flagged_windows=99)
    for i in range(700):
        m.add(i * 500, 40.0)
    assert not m.decision(699 * 500).switch


def test_switch_after_consecutive_flagged_windows_and_reset():
    m = ph.PeerMonitor(window=4, threshold=1, min_lead_ms=-1e9, horizon_s=300, flagged_windows=2)
    for i in range(4):
        m.add(i, -1.0)
    assert not m.decision(4).switch
    for i in range(4, 8):
        m.add(i, -1.0)
    assert m.decision(8).switch
    m.reset()
    assert not m.decision(9).switch


def test_good_window_breaks_flag_streak():
    m = ph.PeerMonitor(window=4, threshold=1, min_lead_ms=-1e9, horizon_s=300, flagged_windows=2)
    for lead in [-1] * 4 + [1] * 4 + [-1] * 4:
        m.add(0, lead)
    assert not m.decision(0).switch


def test_stream_parsing_skips_unmatched_and_bad_lines():
    assert ph.parse_stream_line("1700000000000,12.5") == (1700000000000.0, 12.5)
    assert ph.parse_stream_line("1700000000000,") is None
    assert ph.parse_stream_line("t,lead") is None


def test_no_flapping_right_after_a_switch():
    m = ph.PeerMonitor(window=10, threshold=-1, min_lead_ms=20, horizon_s=300, flagged_windows=99)
    for i in range(700):
        m.add(i * 500, 10.0)
    assert m.decision(700 * 500).switch
    m.reset()  # switched: the new peer gets a full horizon before it can be judged
    for i in range(700, 760):
        m.add(i * 500, 10.0)
        assert not m.decision(i * 500).switch


def test_lead_exactly_at_limit_does_not_switch():
    m = ph.PeerMonitor(window=10, threshold=-1, min_lead_ms=20, horizon_s=300, flagged_windows=99)
    for i in range(700):
        m.add(i * 500, 20.0)
    assert not m.decision(699 * 500).switch
