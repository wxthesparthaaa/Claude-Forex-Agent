import os
import random
import sys
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import dashboard_state as ds
import nas100_momentum_addon as nm
import rsi_breakout_addon as rb
import trade_execution as te
import trade_journal as tj
from autopilot import PhaseState
from instrument_metadata import InstrumentMeta

DAY = date(2026, 11, 24)                          # a Tuesday; New York is UTC-5
META = InstrumentMeta(name="NAS100_USD", display_precision=1, pip_location=0, margin_rate=0.05)


def _ny(hour, minute, second=0, day=DAY):
    return datetime(day.year, day.month, day.day, hour, minute, second, tzinfo=nm.NEW_YORK).astimezone(timezone.utc)


def _flat_session(price=20000.0, wiggle=10.0):
    """A quiet day: closes alternate one wiggle around the price, so sigma is small and known."""
    return {k: (price, price + wiggle, price - wiggle, price + (wiggle if k % 2 else -wiggle) / 2, 100.0) for k in range(nm.SLOTS)}


def _hist():
    return nm.history_stats([_flat_session() for _ in range(nm.LOOKBACK + 1)])


def _today(closes: dict, upto: int):
    """A day opening at 20000 whose close is 20000 except where `closes` says otherwise (from that slot onwards)."""
    out, level = {}, 20000.0
    for k in range(upto + 1):
        level = closes.get(k, level)
        out[k] = (level, level + 5, level - 5, level, 100.0)
    return out


# ---- the rule

def test_history_needs_15_sessions_and_measures_sigma_and_the_daily_range():
    assert nm.history_stats([_flat_session()] * nm.LOOKBACK) is None
    hist = _hist()
    assert hist["sigma"][5] == pytest.approx(5.0 / 20000.0) and hist["datr"] == pytest.approx(20.0)
    assert hist["prev_close"] == pytest.approx(20005.0)


def test_a_break_above_the_lines_is_a_long_from_that_check_and_is_not_fresh_afterwards():
    hist = _hist()
    first = nm.replay(_today({11: 20200.0}, 11), hist, 11)
    assert (first["pos"], first["since"]) == (1, 11)
    later = nm.replay(_today({11: 20200.0, 12: 20400.0}, 17), hist, 17)
    assert (later["pos"], later["since"]) == (1, 11)


def test_between_checks_nothing_changes():
    hist = _hist()
    assert nm.replay(_today({8: 20500.0, 11: 20000.0}, 11), hist, 11)["pos"] == 0      # a spike between 10:00 and 10:30 that is gone by the check


def test_falling_back_through_the_line_closes_and_a_crash_reverses_at_the_same_check():
    hist = _hist()
    assert nm.replay(_today({11: 20200.0, 17: 20000.0}, 17), hist, 17)["pos"] == 0
    flipped = nm.replay(_today({11: 20200.0, 17: 19000.0}, 17), hist, 17)
    assert (flipped["pos"], flipped["since"]) == (-1, 17)


def test_the_live_rule_matches_the_research_code_trade_for_trade():
    np = pytest.importorskip("numpy")
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
    import research_noise_area_momentum_2026_12_07 as research

    rng = random.Random(7)
    price, day, rows = 20000.0, date(2026, 1, 5), []
    sessions = []
    while len(sessions) < 120:
        if day.weekday() < 5:
            price *= 1 + rng.gauss(0, 0.004)                  # overnight gap
            s = {}
            for k in range(nm.SLOTS):
                o = price
                price *= 1 + rng.gauss(0.0, 0.0012) + (0.0004 if (len(sessions) % 3 == 0) else 0.0)
                h, l = max(o, price) * (1 + abs(rng.gauss(0, 0.0003))), min(o, price) * (1 - abs(rng.gauss(0, 0.0003)))
                if k > 0 and rng.random() < 0.01:
                    continue                                   # a missing bar
                s[k] = (o, h, l, price, float(rng.randint(1, 500)))
            sessions.append(s)
            rows.append(day)
        day += timedelta(days=1)

    keys = ["bid_o", "bid_h", "bid_l", "bid_c", "ask_o", "ask_h", "ask_l", "ask_c"]
    A = {k: np.full((len(sessions), nm.SLOTS), np.nan) for k in keys}
    A["vol"] = np.zeros((len(sessions), nm.SLOTS))
    for d, s in enumerate(sessions):
        for k, (o, h, l, c, v) in s.items():
            for name, value in zip("ohlc", (o, h, l, c)):
                A["bid_" + name][d, k] = A["ask_" + name][d, k] = value
            A["vol"][d, k] = v
    A["date"] = [d.isoformat() for d in rows]
    expected = [(d, side, entry, exit_) for d, side, entry, exit_, _ in research.run(A, research.derived(A))]

    got = []
    for d in range(15, len(sessions)):
        today, hist = sessions[d], nm.history_stats(sessions[:d])
        pos, entry = 0, None
        next_bar = lambda k: min(s for s in today if s > k)
        for k in nm.MARKS:
            if k not in today or k not in hist["sigma"]:
                continue
            rule = nm.replay(today, hist, k)
            if pos and (rule["pos"] != pos or rule["since"] == k):
                got.append((d, pos, entry, next_bar(k)))
                pos = 0
            if rule["pos"] and rule["since"] == k:
                pos, entry = rule["pos"], next_bar(k)
        if pos:
            got.append((d, pos, entry, max(today)))
    assert len(expected) > 40
    assert got == expected


# ---- timing

def test_decision_times_entry_window_and_session_end():
    assert nm.due_mark(_ny(9, 59)) is None and nm.due_mark(_ny(10, 0, 20)) == 5 and nm.mark_label(5) == "10:00"
    assert nm.due_mark(_ny(15, 45)) == 71 and nm.mark_label(71) == "15:30"
    assert nm.entry_window_open(_ny(10, 0, 20)) and nm.entry_window_open(_ny(10, 7)) and not nm.entry_window_open(_ny(10, 9))
    assert not nm.after_exit_time(_ny(15, 55)) and nm.after_exit_time(_ny(16, 0, 20))
    assert nm.after_exit_time(_ny(12, 55, 20, day=date(2026, 11, 27)))               # the day after Thanksgiving


def test_parse_sessions_keeps_complete_cash_session_bars_as_mids():
    candle = lambda t, complete=True: {"time": t, "complete": complete, "volume": 7, "bid": {"o": "1", "h": "3", "l": "1", "c": "2"}, "ask": {"o": "3", "h": "5", "l": "3", "c": "4"}}
    out = nm.parse_sessions([candle("2026-11-24T14:25:00.000000000Z"), candle("2026-11-24T14:30:00.000000000Z"),
                             candle("2026-11-24T14:35:00.000000000Z", complete=False), candle("2026-11-24T21:00:00.000000000Z")])
    assert out == {DAY: {0: (2.0, 4.0, 2.0, 3.0, 7.0)}}


# ---- the tick

def _isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(tj, "STATE_DIR", str(tmp_path))
    monkeypatch.setattr(tj, "JOURNAL_PATH", str(tmp_path / "trade_journal.json"))
    monkeypatch.setattr(ds, "STATE_DIR", str(tmp_path))
    monkeypatch.setattr(ds, "STATE_PATH", str(tmp_path / "dashboard_state.json"))
    monkeypatch.setattr(nm, "NOISE_LOG_PATH", str(tmp_path / "nas100_momentum_log.json"))
    state = ds.default_state()
    state.phase_state = asdict(PhaseState(phase="autopilot"))
    ds.save_state(state)


def _client(open_trades=(), env="practice"):
    c = MagicMock()
    c.env = env
    c.get_open_trades.return_value = list(open_trades)
    c.get_instruments.return_value = [{"name": "NAS100_USD", "tradeUnitsPrecision": 2, "minimumTradeSize": "0.01", "maximumOrderUnits": "2000"}]
    c.get_account_summary.return_value = {"currency": "SGD"}
    c.close_trade.return_value = {"orderFillTransaction": {"pl": "12.5", "price": "20300.0"}}
    return c


def _rule(pos, since, mark=5):
    return {"ready": True, "mark": mark, "datr": 400.0, "pos": pos, "since": since, "price": 20200.0, "buy_above": 20100.0, "sell_below": 19900.0}


def _run(client, rule, now):
    sent = []

    def fake_place(client_, candidate, allow_duplicate=False):
        sent.append((candidate, allow_duplicate))
        tj.record_open_trade("500", candidate)
        return {"success": True, "trade_id": "500", "reason": None}
    with patch.object(nm, "evaluate", return_value=rule), patch.object(nm, "fetch_instrument_metadata", return_value={"NAS100_USD": META}), \
         patch.object(nm, "fetch_bid_ask", return_value=(20199.0, 20201.0)), patch.object(nm, "resolve_conversion_rate", return_value=Decimal("1.3")), \
         patch.object(nm, "place_and_record", side_effect=fake_place):
        opened = nm.check_nas100_momentum(client, now=now)
    return opened, sent


def test_it_is_on_by_default_also_for_state_saved_before_it_existed(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    assert ds.default_state().noise_momentum_enabled is True
    import json
    path = tmp_path / "dashboard_state.json"
    data = json.loads(path.read_text())
    del data["noise_momentum_enabled"]
    path.write_text(json.dumps(data))
    assert ds.load_state().noise_momentum_enabled is True


def test_a_fresh_signal_opens_with_a_half_range_stop_and_only_once(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    opened, sent = _run(_client(), _rule(1, 5), _ny(10, 0, 20))
    assert opened == ["NAS100_USD"]
    candidate, _ = sent[0]
    assert candidate["direction"] == "LONG" and candidate["stop_loss"] == 20001.0 and candidate["take_profit"] == 23401.0
    assert candidate["experiment_tag"] == "NAS100_MOMENTUM"
    assert candidate["risk_amount"] == pytest.approx(candidate["units"] * 200.0 * 1.3)       # the real risk, not the budget
    journal = tj.load_journal()
    journal[0]["status"] = "FAILED"                                                           # stopped out at once
    tj.save_journal(journal)
    assert _run(_client(), _rule(1, 5), _ny(10, 0, 50)) == ([], [])                           # the same check is never traded twice
    assert _run(_client(), _rule(1, 5, mark=11), _ny(10, 30, 20)) == ([], [])                 # and no re-entry while the rule stays long


def test_no_late_entry_and_nothing_between_checks(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = _client()
    assert _run(client, _rule(1, 5), _ny(10, 12)) == ([], [])
    client.get_open_trades.assert_not_called()


def test_never_trades_a_live_account(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = _client(env="live")
    assert _run(client, _rule(1, 5), _ny(10, 0, 20)) == ([], [])
    client.get_open_trades.assert_not_called()


def test_off_switch_and_autopilot_gate(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    state = ds.load_state()
    state.noise_momentum_enabled = False
    ds.save_state(state)
    assert _run(_client(), _rule(1, 5), _ny(10, 0, 20)) == ([], [])


def test_never_opens_against_another_strategys_position(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = _client([{"id": "1", "instrument": "NAS100_USD", "currentUnits": "-0.10"}])
    opened, sent = _run(client, _rule(1, 5), _ny(10, 0, 20))
    assert opened == [] and sent == []
    assert "other way" in nm.load_log()[-1]["reason"]


def test_it_may_join_another_strategys_position_the_same_way(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = _client([{"id": "1", "instrument": "NAS100_USD", "currentUnits": "0.10"}])
    opened, sent = _run(client, _rule(1, 5), _ny(10, 0, 20))
    assert opened == ["NAS100_USD"] and sent[0][1] is True


def _hold(direction="LONG", trade_id="77", opened_at=None):
    tj.record_open_trade(trade_id, {"instrument": "NAS100_USD", "direction": direction, "units": 0.1, "entry_price": 20200.0, "stop_loss": 20000.0, "take_profit": 23400.0,
                                    "confidence_pct": 0.0, "rationale": [], "account_currency": "SGD", "risk_amount": 26.0, "experiment_tag": nm.NOISE_TAG,
                                    "parent_trade_id": None, "entry_z": None})
    journal = tj.load_journal()
    journal[-1]["opened_at"] = (opened_at or _ny(10, 0, 20)).isoformat()
    tj.save_journal(journal)
    return [{"id": trade_id, "instrument": "NAS100_USD", "currentUnits": "0.1" if direction == "LONG" else "-0.1"}]


def test_holds_while_the_rule_agrees_and_closes_when_it_does_not(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = _client(_hold())
    assert _run(client, _rule(1, 5, mark=11), _ny(10, 30, 20)) == ([], [])
    client.close_trade.assert_not_called()
    _run(client, _rule(0, None, mark=17), _ny(11, 0, 20))
    client.close_trade.assert_called_once_with("77")
    assert tj.load_journal()[0]["status"] == "SUCCESSFUL"


def test_a_reversal_closes_then_opens_the_other_side(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = _client(_hold())
    client.get_open_trades.side_effect = [client.get_open_trades.return_value, []]
    opened, sent = _run(client, _rule(-1, 17, mark=17), _ny(11, 0, 20))
    client.close_trade.assert_called_once_with("77")
    assert opened == ["NAS100_USD"] and sent[0][0]["direction"] == "SHORT"


def test_closes_at_the_session_end_even_if_prices_cannot_be_read(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = _client(_hold())
    client.get_candles.side_effect = RuntimeError("down")
    assert nm.check_nas100_momentum(client, now=_ny(16, 0, 20)) == []
    client.close_trade.assert_called_once_with("77")


def test_a_stopped_out_trade_is_left_to_the_trade_monitor(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    _hold()
    client = _client([])
    _run(client, _rule(0, None, mark=17), _ny(11, 0, 20))
    client.close_trade.assert_not_called()


def test_stats_and_the_stop_rule():
    def closed(pnl, i):
        return {"experiment_tag": nm.NOISE_TAG, "status": "SUCCESSFUL" if pnl > 0 else "FAILED", "realized_pnl": pnl, "risk_amount": 10.0,
                "closed_at": f"2026-12-{i:04d}", "opened_at": "2026-12-08T15:00:00+00:00", "account_currency": "SGD"}
    fine = nm.noise_momentum_stats([closed(20, 1), closed(-10, 2)])
    assert fine["closed"] == 2 and fine["total_r"] == pytest.approx(1.0) and fine["fall_r"] == pytest.approx(1.0) and fine["stop_rule"] is None
    assert "below the best total" in nm.noise_momentum_stats([closed(-10, i) for i in range(30)])["stop_rule"]


# ---- RSI Breakout keeps trading NAS100 beside it

def _rsi_place(tmp_path, monkeypatch, open_trades, direction="LONG"):
    _isolate(tmp_path, monkeypatch)
    _hold()
    client = _client(open_trades)
    client.get_instruments.return_value = [{"name": "NAS100_USD", "tradeUnitsPrecision": 2, "minimumTradeSize": "0.01", "maximumOrderUnits": "2000"}]
    from risk_engine import AccountState, RiskConfig
    account = AccountState(equity=5000.0, peak_equity=5000.0, daily_realized_pnl=0.0, open_risk_amount=26.0, trades_today=1, currency_net_exposure_pct={})
    signal = {"direction": direction, "bar": "2026-11-24T15:00", "rsi": 74.0, "atr": 30.0, "close": 20200.0}
    calls = []

    def fake_place(client_, candidate, allow_duplicate=False):
        calls.append(allow_duplicate)
        return {"success": True, "trade_id": "9", "reason": None}
    with patch.object(rb, "fetch_instrument_metadata", return_value={"NAS100_USD": META}), patch.object(rb, "fetch_bid_ask", return_value=(20199.0, 20201.0)), \
         patch.object(rb, "resolve_conversion_rate", return_value=Decimal("1.3")), patch.object(rb, "place_and_record", side_effect=fake_place):
        rb._open_position(client, "NAS100_USD", signal, RiskConfig(), account, {})
    return calls


def test_rsi_breakout_is_not_blocked_by_a_same_way_momentum_trade(tmp_path, monkeypatch):
    assert _rsi_place(tmp_path, monkeypatch, [{"id": "77", "instrument": "NAS100_USD", "currentUnits": "0.1"}]) == [True]


def test_rsi_breakout_stays_blocked_the_other_way_or_beside_any_other_trade(tmp_path, monkeypatch):
    long_77 = {"id": "77", "instrument": "NAS100_USD", "currentUnits": "0.1"}
    assert _rsi_place(tmp_path, monkeypatch, [long_77], direction="SHORT") == [False]             # the usual duplicate guard then refuses it
    (tmp_path / "x").mkdir()
    assert _rsi_place(tmp_path / "x", monkeypatch, [long_77, {"id": "5", "instrument": "NAS100_USD", "currentUnits": "0.1"}]) == [False]


def test_opposite_position_helper_ignores_other_instruments():
    client = _client([{"id": "1", "instrument": "SPX500_USD", "currentUnits": "-1"}])
    assert not te.opposite_position_open(client, "NAS100_USD", "LONG") and te.opposite_position_open(client, "SPX500_USD", "LONG")


# ---- wiring

def test_dashboard_card_switch_scheduler_and_catch_up(tmp_path, monkeypatch):
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    import app as flask_app
    _isolate(tmp_path, monkeypatch)
    card = next(c for c in flask_app._strategy_cards(ds.load_state(), []) if c["field"] == "noise_momentum_enabled")
    assert card["enabled"] and card["main"] and card["name"] == "NAS100 Momentum" and card["last_check"]
    flask_app.app.testing = True
    client = flask_app.app.test_client()
    client.post("/settings", data={"strategy_capital": "4000", "reset_capital": "1"})
    assert ds.load_state().noise_momentum_enabled is True
    client.post("/strategies", data={"rsi_breakout_enabled": "on"})
    assert ds.load_state().noise_momentum_enabled is False                    # the dashboard switch turns it off, and it stays off

    with patch.object(flask_app, "BackgroundScheduler") as scheduler:
        flask_app.start_scheduler()
    assert any(c.args[0] is flask_app.check_nas100_momentum for c in scheduler.return_value.add_job.call_args_list)
    with patch.object(flask_app, "pull_state_from_github"), patch.object(flask_app, "check_rsi_breakout"), patch.object(flask_app, "check_rsi_open"), \
         patch.object(flask_app, "check_nas100_momentum") as check, patch.object(flask_app, "check_usdjpy_breakout"):
        flask_app.catch_up_rsi_checks()
    check.assert_called_once()


def test_the_digest_shows_the_forward_test():
    from notification_formats import format_scan_digest_message
    text = format_scan_digest_message(0, [], noise_stats=nm.noise_momentum_stats([]))
    assert "NAS100 Momentum" in text and "0/100 trades" in text
