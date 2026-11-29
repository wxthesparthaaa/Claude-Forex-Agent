"""
Deterministic fixtures for the research engine v2 (scripts/engine_exits.py and the simulators that use it). Added 2026-11-29 after the external audit.
Each test builds a tiny hand-made candle series so the expected R can be computed by hand. The same fixtures run in LEGACY mode to show what the old engine did.
"""
import math
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import engine_exits as ENG  # noqa: E402
import research_channel_breakout_v2_2026_11_27 as V2  # noqa: E402

PC = V2.PC


def _series(bars, spread=0.0):
    """bars: list of (open, high, low, close) of the BID; ask = bid + spread."""
    a = np.array(bars, dtype=float)
    raw = {}
    for i, k in enumerate("ohlc"):
        raw["bid_" + k] = a[:, i]
        raw["ask_" + k] = a[:, i] + spread
    return raw


def _state(n, mid_h0, mid_l0):
    h = np.full(n, 100.0)
    l = np.full(n, 100.0)
    h[0], l[0] = mid_h0, mid_l0
    return {"n": n, "t": np.arange(n) * 900.0, "last": np.full(n, n - 1), "ls": 900, "atr": np.full(n, 1.0), "mid": {"h": h, "l": l}}


FLAT = (100.2, 100.3, 100.1, 100.2)
LONG_EV = {"dir": 1, "m": 0, "retest": 0, "levels": {"small": [100.5, 101.5, 102.0], "big": [104.0, 105.0, 106.0]}}   # tp1 101.5, tp2 105
SHORT_EV = {"dir": -1, "m": 0, "retest": 0, "levels": {"small": [99.5, 98.5, 98.0], "big": [96.0, 95.0, 94.0]}}      # tp1 98.5, tp2 95


def _long(path, n=12, **kw):
    bars = [(100.0, 100.0, 100.0, 100.0), (100.0, 100.4, 99.8, 100.2)] + path
    bars += [FLAT] * (n - len(bars))
    return V2.plan_and_sim(_state(n, 100.5, 99.0), _series(bars), LONG_EV, **kw)   # fill 100, risk 1.25, stop 98.75


def _short(path, n=12, **kw):
    bars = [(100.0, 100.0, 100.0, 100.0), (100.0, 100.2, 99.6, 100.0)] + path
    bars += [FLAT] * (n - len(bars))
    return V2.plan_and_sim(_state(n, 101.0, 99.5), _series(bars), SHORT_EV, **kw)   # fill 100, risk 1.25, stop 101.25


def test_geometry_of_the_fixture():
    p = _long([(100.2, 100.4, 100.0, 100.2)])
    assert p["fill"] == 100.0 and abs(p["risk"] - 1.25) < 1e-9 and abs(p["sl"] - 98.75) < 1e-9 and p["tp1"] == 101.5 and p["tp2"] == 105.0


def test_plain_stop_is_minus_one_in_both_engines(monkeypatch):
    for legacy in (False, True):
        monkeypatch.setattr(ENG, "LEGACY", legacy)
        p = _long([(100.2, 100.3, 98.5, 98.9)])           # opens above the stop, trades through it
        assert p["how"] == "stop" and abs(p["R"] + 1.0) < 1e-9


def test_gap_through_the_stop_loses_more_than_one_R_in_v2(monkeypatch):
    path = [(97.0, 97.5, 96.5, 97.0)]                      # opens 1.75 below the stop 98.75
    monkeypatch.setattr(ENG, "LEGACY", False)
    p = _long(path)
    assert p["how"] == "stop" and abs(p["R"] - (97.0 - 100.0) / 1.25) < 1e-9      # -2.4 R
    monkeypatch.setattr(ENG, "LEGACY", True)
    assert abs(_long(path)["R"] + 1.0) < 1e-9                                       # the old engine booked exactly -1 R


def test_short_gap_through_the_stop(monkeypatch):
    monkeypatch.setattr(ENG, "LEGACY", False)
    p = _short([(103.0, 103.5, 102.8, 103.0)])             # opens 1.75 above the stop 101.25
    assert p["how"] == "stop" and abs(p["R"] + 3.0 / 1.25) < 1e-9


def test_same_candle_tp1_tp2_with_a_return_to_entry(monkeypatch):
    path = [(100.5, 105.5, 99.6, 105.2)]                   # one candle: reaches TP1 and TP2 and also trades below the entry
    monkeypatch.setattr(ENG, "LEGACY", False)
    monkeypatch.setattr(ENG, "PESS_DEFAULT", True)
    p = _long(path)
    assert p["how"] == "breakeven" and abs(p["R"] - 0.5 * (1.5 / 1.25)) < 1e-9     # TP1 half only: +0.6 R
    monkeypatch.setattr(ENG, "PESS_DEFAULT", False)
    p = _long(path)
    assert p["how"] == "target" and abs(p["R"] - 0.5 * (1.5 / 1.25 + 5.0 / 1.25)) < 1e-9   # optimistic bound: +2.6 R


def test_same_candle_without_a_return_to_entry_is_a_target_in_both_modes(monkeypatch):
    path = [(100.5, 105.5, 100.4, 105.2)]                  # low stays above the entry: the order cannot matter
    for pess in (True, False):
        monkeypatch.setattr(ENG, "PESS_DEFAULT", pess)
        p = _long(path)
        assert p["how"] == "target" and abs(p["R"] - 2.6) < 1e-9


def test_tp1_then_clean_tp2_on_the_next_candle(monkeypatch):
    monkeypatch.setattr(ENG, "LEGACY", False)
    p = _long([(100.5, 102.0, 100.4, 101.8), (101.8, 105.5, 101.5, 105.0)])
    assert p["how"] == "target" and abs(p["R"] - 2.6) < 1e-9


def test_tp1_then_gap_below_the_entry_loses_a_little_in_v2(monkeypatch):
    path = [(100.5, 102.0, 100.4, 101.8), (99.0, 99.4, 98.8, 99.2)]     # next candle opens 1 below the entry
    monkeypatch.setattr(ENG, "LEGACY", False)
    p = _long(path)
    assert p["how"] == "breakeven" and abs(p["R"] - 0.5 * (1.5 / 1.25 + (99.0 - 100.0) / 1.25)) < 1e-9     # (+1.2 - 0.8) / 2 = +0.2
    monkeypatch.setattr(ENG, "LEGACY", True)
    assert abs(_long(path)["R"] - 0.6) < 1e-9


def test_no_tp1_credit_on_a_time_exit():
    # the regression of 2026-11-27: a trade that never reached TP1 and ends on the time stop must not be credited the TP1 half
    p = _long([(100.2, 100.4, 100.0, 100.2)] * 3, n=8)
    assert p["how"] == "time" and p["x1"] is None
    close_R = (p["fill"] * 0 + 100.2 - 100.0) / 1.25      # the last bar closes at the flat level 100.2
    assert abs(p["R"] - close_R) < 1e-9


def test_rsi_exit_uses_the_next_open(monkeypatch):
    raw = _series([(100 + i, 100.5 + i, 99.5 + i, 100.2 + i) for i in range(10)])
    monkeypatch.setattr(ENG, "LEGACY", False)
    assert ENG.rsi_exit_index_and_px(1, 3, 9, raw) == (4, 104.0)                     # the open of the next bar (bid)
    assert ENG.rsi_exit_index_and_px(-1, 3, 9, raw) == (4, 104.0)                    # ask = bid here (zero spread)
    assert ENG.rsi_exit_index_and_px(1, 9, 9, raw) == (9, 109.2)                     # last bar of the segment: the close
    monkeypatch.setattr(ENG, "LEGACY", True)
    assert ENG.rsi_exit_index_and_px(1, 3, 9, raw) == (3, 103.2)                     # the old engine: the close of the signal bar


def test_null_model_helpers(monkeypatch):
    monkeypatch.setattr(ENG, "LEGACY", False)
    assert ENG.null_log_mean(0.001, 40) == pytest.approx(-0.5 * 1e-6 / 40)
    op = np.array([10.0, 10.0])
    hi, lo = ENG.with_open_extrema(op, np.array([9.9, 11.0]), np.array([9.5, 10.5]))
    assert list(hi) == [10.0, 11.0] and list(lo) == [9.5, 10.0]
    monkeypatch.setattr(ENG, "LEGACY", True)
    assert ENG.null_log_mean(0.001, 40) == 0.0


def _rows(pairs_means, per_pair=200):
    """synthetic trades with an exact per-pair mean R, spread over discovery, holdout and fresh dates, both directions"""
    rows = []
    dates = ["2017-03-%02d" % (1 + i % 27) for i in range(50)] + ["2022-05-%02d" % (1 + i % 27) for i in range(120)] + ["2025-11-%02d" % (1 + i % 27) for i in range(30)]
    for p, mean in pairs_means.items():
        for i in range(per_pair):
            rows.append(dict(R=mean + (0.5 if i % 2 else -0.5), dir=1 if i % 4 < 2 else -1, date=dates[i], pair=p, how="stop", risk=1.0))
    return rows


def _cell(rows):
    return {"net": rows, "gross": rows, "stress": rows, "delay": rows}


def test_report_majority_of_instruments_gate(capsys):
    # strongly positive pooled gross, but positive on only 1 of 5 instruments -> must fail the majority gate and say so
    rows = _rows({"A": 2.0, "B": -0.1, "C": -0.1, "D": -0.1, "E": -0.1}, per_pair=200)
    assert sum(r["R"] for r in rows) > 0
    ok, prof = PC.report("fixture majority", _cell(rows), alpha=0.5)
    out = capsys.readouterr().out
    assert ok is False and "gross > 0 on only 1/5 instruments" in out


def test_report_benchmark_gate_is_enforced_and_named(capsys):
    rows = _rows({"A": 0.3, "B": 0.3, "C": 0.3, "D": 0.3}, per_pair=200)
    ok_no_bench, _ = PC.report("fixture no benchmark", _cell(rows), alpha=0.5)
    out1 = capsys.readouterr().out
    assert ok_no_bench is True and "benchmark gate NOT APPLIED" in out1
    ok, prof = PC.report("fixture benchmark", _cell(rows), alpha=0.5, bench=(0.3, 0.05))   # the random walk does as well as the strategy
    out2 = capsys.readouterr().out
    assert ok is False and "random-walk excess z" in out2
