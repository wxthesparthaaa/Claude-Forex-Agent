import os
import sys
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import rsi_breakout_addon as rb
import rsi_forward_tracking as T
from notification_formats import format_scan_digest_message
from trade_journal import FAILED, SUCCESSFUL

T0 = datetime(2026, 12, 7, 14, 40, tzinfo=timezone.utc)


def _trade(instrument, pnl, minutes=0, tag="RSI_BREAKOUT", risk=10.0):
    return {"experiment_tag": tag, "instrument": instrument, "realized_pnl": pnl, "risk_amount": risk, "status": SUCCESSFUL if (pnl or 0) > 0 else FAILED,
            "opened_at": (T0 + timedelta(minutes=minutes)).isoformat()}


def _logrow(instrument, aligned, minutes=0, seconds=20):
    return {"instrument": instrument, "result": "opened", "gap_aligned": aligned, "at": (T0 + timedelta(minutes=minutes, seconds=seconds)).isoformat()}


def test_instrument_split_separates_nas100_from_the_others():
    entries = [_trade("NAS100_USD", 20), _trade("NAS100_USD", -10), _trade("SPX500_USD", -10), _trade("US30_USD", 30), _trade("NAS100_USD", 5, tag="RSI_OPEN")]
    sp = T.instrument_split(entries, "RSI_BREAKOUT")
    assert sp["NAS100"]["n"] == 2 and abs(sp["NAS100"]["mean_r"] - 0.5) < 1e-9
    assert sp["OTHERS"]["n"] == 2 and abs(sp["OTHERS"]["mean_r"] - 1.0) < 1e-9
    assert set(sp) == {"NAS100", "OTHERS", "NAS100_USD", "SPX500_USD", "US30_USD"}


def test_open_trades_and_missing_risk_are_not_counted():
    entries = [_trade("NAS100_USD", 20), {**_trade("NAS100_USD", 5), "status": "OPEN"}, {**_trade("NAS100_USD", 5), "risk_amount": None}, {**_trade("NAS100_USD", None)}]
    assert T.instrument_split(entries, "RSI_BREAKOUT")["NAS100"]["n"] == 1


def test_nas_verdict_needs_100_trades_and_a_positive_lower_bound():
    assert "too few" in T.nas_verdict(T.summarize([1.0] * 99))
    steady = [1.0, 0.5] * 60                                 # 120 trades, mean 0.75, tiny spread: lower bound clearly above 0
    assert T.nas_verdict(T.summarize(steady)) == "PASSES the live bar"
    noisy = [5.0, -4.0] * 60                                 # mean +0.5 but a huge spread: lower bound below 0
    assert T.nas_verdict(T.summarize(noisy)) == "does not pass the live bar"


def test_gap_split_matches_log_to_trade_and_needs_enough_trades():
    entries = [_trade("NAS100_USD", 30, 0), _trade("NAS100_USD", -10, 10), _trade("SPX500_USD", -10, 20)]
    log = [_logrow("NAS100_USD", True, 0), _logrow("NAS100_USD", False, 10), _logrow("SPX500_USD", False, 20)]
    g = T.gap_split(entries, log, "RSI_BREAKOUT")
    assert g["aligned"]["n"] == 1 and g["not_aligned"]["n"] == 2 and not g["ready"] and not g["supports_filter"]
    nas = T.gap_split(entries, log, "RSI_BREAKOUT", only_instrument="NAS100_USD")
    assert nas["aligned"]["n"] == 1 and nas["not_aligned"]["n"] == 1


def test_gap_split_ignores_untagged_log_rows_and_far_matches():
    entries = [_trade("NAS100_USD", 30, 0)]
    assert T.gap_split(entries, [{"instrument": "NAS100_USD", "result": "opened", "gap_aligned": None, "at": T0.isoformat()}], "RSI_BREAKOUT")["aligned"]["n"] == 0
    assert T.gap_split(entries, [_logrow("NAS100_USD", True, 0, seconds=600)], "RSI_BREAKOUT")["aligned"]["n"] == 0


def test_gap_filter_support_requires_the_preregistered_sample_and_z():
    rows_entries, rows_log = [], []
    for k in range(300):                                     # 200 aligned winners-ish, 100 against, clear difference
        aligned = k < 200
        rows_entries.append(_trade("NAS100_USD", (12 if k % 2 else -8) if aligned else (4 if k % 2 else -12), minutes=k))
        rows_log.append(_logrow("NAS100_USD", aligned, minutes=k))
    g = T.gap_split(rows_entries, rows_log, "RSI_BREAKOUT")
    assert g["ready"] and g["difference"] > 0 and g["z"] is not None and g["supports_filter"] == (g["z"] >= 2.0)


def test_gap_tag_never_raises_and_reports_alignment():
    signal = {"bar": "2026-12-07T14:35", "direction": "LONG"}            # 09:35 New York
    with patch("rsi_open_addon.fetch_gap", return_value=12.5):
        out = rb.gap_tag(object(), "NAS100_USD", signal, T0)
    assert out == {"gap": 12.5, "gap_aligned": True, "open_window": True}
    short = {"bar": "2026-12-07T14:35", "direction": "SHORT"}
    with patch("rsi_open_addon.fetch_gap", return_value=12.5):
        assert rb.gap_tag(object(), "NAS100_USD", short, T0)["gap_aligned"] is False
    late = {"bar": "2026-12-07T16:05", "direction": "LONG"}              # 11:05 New York: outside the first 30 minutes
    with patch("rsi_open_addon.fetch_gap", return_value=-3.0):
        assert rb.gap_tag(object(), "NAS100_USD", late, T0)["open_window"] is False
    with patch("rsi_open_addon.fetch_gap", side_effect=RuntimeError("feed down")):
        bad = rb.gap_tag(object(), "NAS100_USD", signal, T0)
    assert bad["gap"] is None and bad["gap_aligned"] is None and bad["open_window"] is True
    with patch("rsi_open_addon.fetch_gap", return_value=None):
        assert rb.gap_tag(object(), "NAS100_USD", signal, T0)["gap_aligned"] is None


def test_digest_shows_tracking_lines_when_present_and_not_otherwise():
    stats = {"closed": 3, "wins": 2, "losses": 1, "pnl": 5.0, "mean_r": 0.4, "currency": "SGD", "open": 0, "opened_today": 0, "stop_rule": None}
    assert "Tracking" not in format_scan_digest_message(1, ["EUR_USD"], rsi_stats=stats)
    with_tracking = {**stats, "tracking": ["  Tracking (nothing is switched by these):", "  Breakout: NAS100 2 closed, mean +0.50 R"]}
    assert "Tracking (nothing is switched" in format_scan_digest_message(1, ["EUR_USD"], rsi_stats=with_tracking)


def test_tracking_lines_empty_without_closed_trades_and_labelled_otherwise():
    assert T.tracking_lines([], {}) == []
    lines = T.tracking_lines([_trade("NAS100_USD", 20)], {"RSI_BREAKOUT": [_logrow("NAS100_USD", True)]})
    text = "\n".join(lines)
    assert "Breakout" in text and "NAS100" in text and "too few" in text and "nothing is switched" in text
