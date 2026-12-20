import os
import sys
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import dashboard_state as ds
import trade_journal as tj
import usdjpy_breakout_addon as ub
from autopilot import PhaseState
from instrument_metadata import InstrumentMeta

DAY = date(2026, 11, 24)                          # a Tuesday evening; New York is UTC-5
META = InstrumentMeta(name="USD_JPY", display_precision=3, pip_location=-2, margin_rate=0.04)


def _ny(hour, minute, second=0, day=DAY):
    return datetime(day.year, day.month, day.day, hour, minute, second, tzinfo=ub.NEW_YORK).astimezone(timezone.utc)


def _candles(day=DAY, skip=(), drop_last=False):
    """The evening's 36 range bars, USD_JPY bid/ask. Mid high of the whole range 156.390 (bar 10), mid low 156.110 (bar 20)."""
    out = []
    for i in range(36):
        if i in skip or (drop_last and i == 35):
            continue
        bid_h, ask_h, bid_l, ask_l = 156.200, 156.220, 156.250, 156.270
        bid_l, ask_l = 156.150, 156.170
        if i == 10:
            bid_h, ask_h = 156.380, 156.400
        if i == 20:
            bid_l, ask_l = 156.100, 156.120
        start = _ny(20, 0, day=day) + timedelta(minutes=5 * i)
        out.append({"complete": True, "time": start.strftime("%Y-%m-%dT%H:%M:%S.000000000Z"), "volume": 50,
                    "bid": {"o": "156.2", "h": str(bid_h), "l": str(bid_l), "c": "156.2"}, "ask": {"o": "156.22", "h": str(ask_h), "l": str(ask_l), "c": "156.22"}})
    return out


# ---- the rule

def test_range_levels_are_the_mid_high_and_low_of_the_36_bars():
    levels = ub.range_levels(_candles(), DAY)
    assert levels["high"] == pytest.approx(156.390) and levels["low"] == pytest.approx(156.110) and levels["bars"] == 36


def test_range_needs_80_percent_of_the_bars_and_the_last_one():
    assert ub.range_levels(_candles(skip=range(0, 7)), DAY)["bars"] == 29           # 29 of 36 is enough
    assert ub.range_levels(_candles(skip=range(0, 8)), DAY) is None
    assert ub.range_levels(_candles(drop_last=True), DAY) is None                   # the 22:55 bar must be there
    assert ub.range_levels(_candles(), DAY + timedelta(days=1)) is None             # bars of another evening do not count
    incomplete = _candles()
    incomplete[3]["complete"] = False
    assert ub.range_levels(incomplete, DAY)["bars"] == 35


def test_times_the_evening_the_exit_and_the_deadline():
    assert ub.placing_evening(_ny(22, 59, 59)) is None
    assert ub.placing_evening(_ny(23, 0, 10)) == DAY and ub.placing_evening(_ny(23, 9, 59)) == DAY
    assert ub.placing_evening(_ny(23, 10)) is None
    friday, saturday, sunday = date(2026, 11, 27), date(2026, 11, 28), date(2026, 11, 29)
    assert ub.placing_evening(_ny(23, 0, 10, day=friday)) is None and ub.placing_evening(_ny(23, 0, 10, day=saturday)) is None   # Friday and Saturday evenings: no
    assert ub.placing_evening(_ny(23, 0, 10, day=sunday)) == sunday and ub.placing_evening(_ny(23, 0, 10, day=date(2026, 11, 26))) == date(2026, 11, 26)
    assert ub.exit_time(DAY) == _ny(11, 0, day=DAY + timedelta(days=1)).astimezone(ub.NEW_YORK)
    assert ub.deadline_after(_ny(23, 1)) == ub.exit_time(DAY) and ub.deadline_after(_ny(9, 0)) == ub.exit_time(DAY - timedelta(days=1))
    assert ub.deadline_after(datetime(2026, 11, 24, 23, 1)) == ub.exit_time(DAY)    # a naive time is read as UTC (18:01 New York)... still the next 11:00
    summer = date(2026, 7, 7)                                                         # daylight saving: the same New York clock times
    assert ub.placing_evening(_ny(23, 0, 10, day=summer)) == summer


DATA = os.path.join(os.path.expanduser("~"), "Downloads", "research_data", "m5")


@pytest.mark.skipif(not os.path.isdir(DATA), reason="the research M5 files are not on this machine")
def test_live_levels_equal_the_research_ranges_evening_for_evening():
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
    import numpy as np
    import research_italian_founder_2026_12_20 as M
    M.set_dir({"m5": DATA})
    X = M.load("USD_JPY")
    p = M.prep(X)
    checked = 0
    for di in range(len(p.ud) - 400, len(p.ud), 1):
        if p.wd[di] >= 5:
            continue
        s, e = p.first[di], p.ends[di]
        sm = p.smin[s:e]
        rb_idx = np.flatnonzero((sm >= 180) & (sm < 360))
        if len(rb_idx) < 29:
            continue
        ks = s + rb_idx
        candles = [{"complete": True, "time": datetime.fromtimestamp(int(X["t"][k]), timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000000000Z"),
                    "bid": {"h": str(X["bid_h"][k]), "l": str(X["bid_l"][k])}, "ask": {"h": str(X["ask_h"][k]), "l": str(X["ask_l"][k])}} for k in ks]
        evening = datetime.fromtimestamp(int(X["t"][ks[0]]), timezone.utc).astimezone(ub.NEW_YORK).date()
        levels = ub.range_levels(candles, evening)
        if levels is None:
            assert (sm[rb_idx] != 355).all() or len(rb_idx) < 29        # the live rule also wants the 22:55 bar; the research does not
            continue
        assert levels["high"] == pytest.approx(p.mh[ks].max(), abs=1e-9) and levels["low"] == pytest.approx(p.ml[ks].min(), abs=1e-9)
        checked += 1
    assert checked > 250


# ---- the tick

def _isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(tj, "STATE_DIR", str(tmp_path))
    monkeypatch.setattr(tj, "JOURNAL_PATH", str(tmp_path / "trade_journal.json"))
    monkeypatch.setattr(ds, "STATE_DIR", str(tmp_path))
    monkeypatch.setattr(ds, "STATE_PATH", str(tmp_path / "dashboard_state.json"))
    monkeypatch.setattr(ub, "BREAKOUT_LOG_PATH", str(tmp_path / "usdjpy_breakout_log.json"))
    state = ds.default_state()
    state.phase_state = asdict(PhaseState(phase="autopilot"))
    ds.save_state(state)


def _client(open_trades=(), env="practice"):
    c = MagicMock()
    c.env = env
    c.get_open_trades.return_value = list(open_trades)
    c.get_candles.return_value = _candles()
    c.get_instruments.return_value = [{"name": "USD_JPY", "tradeUnitsPrecision": 0, "minimumTradeSize": "1", "maximumOrderUnits": "100000000"}]
    c.get_account_summary.return_value = {"currency": "SGD"}
    c.place_stop_entry_order.side_effect = [{"orderCreateTransaction": {"id": "101"}}, {"orderCreateTransaction": {"id": "102"}}]
    c.close_trade.return_value = {"orderFillTransaction": {"pl": "7.5", "price": "156.50"}}
    c.get_trade.return_value = {"price": "156.395", "initialUnits": "4000", "stopLossOrder": {"price": "156.115"}, "takeProfitOrder": {"price": "161.99"}}
    return c


def _run(client, now):
    with patch.object(ub, "fetch_instrument_metadata", return_value={"USD_JPY": META}), patch.object(ub, "fetch_bid_ask", return_value=(156.250, 156.262)), \
         patch.object(ub, "resolve_conversion_rate", return_value=Decimal("0.0087")):
        return ub.check_usdjpy_breakout(client, now=now)


def test_it_is_on_by_default_also_for_state_saved_before_it_existed(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    assert ds.default_state().usdjpy_breakout_enabled is True
    import json
    path = tmp_path / "dashboard_state.json"
    data = json.loads(path.read_text())
    del data["usdjpy_breakout_enabled"]
    path.write_text(json.dumps(data))
    assert ds.load_state().usdjpy_breakout_enabled is True


def test_it_places_a_buy_stop_and_a_sell_stop_with_the_stop_on_fill_and_only_once(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = _client()
    assert _run(client, _ny(23, 0, 10)) == ["USD_JPY"]
    buy, sell = client.place_stop_entry_order.call_args_list
    (instrument, units, price, distance, target, gtd), _ = buy
    assert instrument == "USD_JPY" and int(units) > 0 and price == "156.390" and distance == "0.280" and target == "161.990"
    assert gtd == "2026-11-25T16:00:00.000000000Z"                                  # 11:00 New York the next day
    (_, sell_units, sell_price, sell_distance, sell_target, _), _ = sell
    assert int(sell_units) == -int(units) and sell_price == "156.110" and sell_distance == "0.280" and sell_target == "150.510"
    entry = ub.load_log()[-1]
    assert entry["result"] == "placed" and entry["buy_order"] == "101" and entry["sell_order"] == "102" and entry["risk_amount"] == pytest.approx(int(units) * 0.28 * 0.0087)
    assert _run(_client(), _ny(23, 1, 10)) == [] and len(ub.load_log()) == 1       # the same evening is never placed twice


def test_nothing_is_requested_outside_the_window_when_it_holds_nothing(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = _client()
    assert _run(client, _ny(14, 0, 10)) == [] and _run(client, _ny(23, 12, 10)) == []
    client.get_candles.assert_not_called()
    client.get_open_trades.assert_not_called()


def test_never_trades_a_live_account_and_respects_the_switch_and_autopilot(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    live = _client(env="live")
    assert _run(live, _ny(23, 0, 10)) == []
    live.place_stop_entry_order.assert_not_called()
    state = ds.load_state()
    state.usdjpy_breakout_enabled = False
    ds.save_state(state)
    off = _client()
    assert _run(off, _ny(23, 0, 10)) == []
    off.get_candles.assert_not_called()


def test_it_skips_the_evening_when_another_usdjpy_position_is_open(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = _client([{"id": "1", "instrument": "USD_JPY", "currentUnits": "500"}])
    assert _run(client, _ny(23, 0, 10)) == []
    client.place_stop_entry_order.assert_not_called()
    assert ub.load_log()[-1]["result"] == "skipped" and "nets" in ub.load_log()[-1]["reason"]


def test_it_skips_a_range_narrower_than_four_spreads(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = _client()
    with patch.object(ub, "range_levels", return_value={"high": 156.250, "low": 156.230, "bars": 36}):
        assert _run(client, _ny(23, 0, 10)) == []
    assert "narrower" in ub.load_log()[-1]["reason"]


def test_missing_bars_are_retried_then_the_evening_is_skipped(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = _client()
    client.get_candles.return_value = _candles(drop_last=True)
    for minute in range(5):
        _run(client, _ny(23, minute, 10))
    assert [e["result"] for e in ub.load_log()] == ["retry"] * 4 + ["skipped"]
    client.place_stop_entry_order.assert_not_called()
    _run(client, _ny(23, 6, 10))
    assert len(ub.load_log()) == 5


def test_if_the_sell_order_fails_the_buy_order_is_taken_back_and_it_retries(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = _client()
    client.place_stop_entry_order.side_effect = [{"orderCreateTransaction": {"id": "101"}}, {"orderRejectTransaction": {"rejectReason": "INSUFFICIENT_MARGIN"}}]
    client.get_order.return_value = {"state": "CANCELLED"}
    assert _run(client, _ny(23, 0, 10)) == []
    client.cancel_order.assert_called_once_with("101")
    assert ub.load_log()[-1]["result"] == "retry"


def _placed(client=None, now=None):
    client = client or _client()
    _run(client, now or _ny(23, 0, 10))
    return client


def test_a_fill_is_journaled_the_other_order_cancelled_and_nothing_more_is_asked(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = _placed()
    client.get_order.side_effect = lambda oid: {"state": "FILLED", "tradeOpenedID": "T1"} if oid == "101" else {"state": "PENDING"}
    _run(client, _ny(2, 14, 10, day=DAY + timedelta(days=1)))
    client.cancel_order.assert_called_once_with("102")
    entry = tj.load_journal()[0]
    assert entry["trade_id"] == "T1" and entry["experiment_tag"] == "USDJPY_BREAKOUT" and entry["direction"] == "LONG" and entry["entry_price"] == 156.395
    assert entry["stop_loss"] == 156.115 and entry["units"] == 4000.0 and entry["risk_amount"] == pytest.approx(4000 * 0.28 * 0.0087)
    assert ub.load_log()[-1]["result"] == "filled"
    calls = client.get_order.call_count
    _run(client, _ny(2, 15, 10, day=DAY + timedelta(days=1)))
    assert client.get_order.call_count == calls and len(tj.load_journal()) == 1


def test_a_failed_cancel_is_retried_and_the_trade_is_not_journaled_twice(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = _placed()
    client.get_order.side_effect = lambda oid: {"state": "FILLED", "tradeOpenedID": "T1"} if oid == "101" else {"state": "PENDING"}
    client.cancel_order.side_effect = [RuntimeError("down"), {}]
    _run(client, _ny(2, 14, 10, day=DAY + timedelta(days=1)))
    assert ub.load_log()[-1]["result"] == "placed"
    _run(client, _ny(2, 15, 10, day=DAY + timedelta(days=1)))
    assert ub.load_log()[-1]["result"] == "filled" and len(tj.load_journal()) == 1


def test_an_unfilled_evening_waits_then_closes_out_at_11(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = _placed()
    client.get_order.return_value = {"state": "PENDING"}
    nxt = DAY + timedelta(days=1)
    _run(client, _ny(5, 0, 10, day=nxt))
    client.cancel_order.assert_not_called()
    _run(client, _ny(11, 0, 10, day=nxt))
    assert client.cancel_order.call_count == 2 and ub.load_log()[-1]["result"] == "done"
    assert _run(client, _ny(11, 1, 10, day=nxt)) == [] and ub.load_log()[-1]["result"] == "done" and len(ub.load_log()) == 2


def test_the_position_is_closed_at_11_and_a_stopped_out_one_is_left_to_the_monitor(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = _placed()
    client.get_order.side_effect = lambda oid: {"state": "FILLED", "tradeOpenedID": "T1"} if oid == "101" else {"state": "CANCELLED"}
    nxt = DAY + timedelta(days=1)
    _run(client, _ny(2, 14, 10, day=nxt))
    client.get_open_trades.return_value = [{"id": "T1", "instrument": "USD_JPY", "currentUnits": "4000"}]
    _run(client, _ny(11, 0, 10, day=nxt))
    client.close_trade.assert_called_once_with("T1")
    assert tj.load_journal()[0]["status"] == "SUCCESSFUL" and tj.load_journal()[0]["realized_pnl"] == 7.5

    other = tmp_path / "x"
    other.mkdir()
    _isolate(other, monkeypatch)
    stopped = _placed()
    stopped.get_order.side_effect = lambda oid: {"state": "FILLED", "tradeOpenedID": "T2"} if oid == "101" else {"state": "CANCELLED"}
    _run(stopped, _ny(2, 14, 10, day=nxt))
    stopped.get_open_trades.return_value = []                                        # the broker's own stop already closed it
    _run(stopped, _ny(11, 0, 10, day=nxt))
    stopped.close_trade.assert_not_called()


def test_a_position_left_over_past_11_is_closed_even_without_a_log(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    tj.record_open_trade("T9", {"instrument": "USD_JPY", "direction": "SHORT", "units": -4000.0, "entry_price": 156.1, "stop_loss": 156.4, "take_profit": 150.0,
                                "confidence_pct": 0.0, "rationale": [], "account_currency": "SGD", "risk_amount": 10.0, "experiment_tag": ub.BREAKOUT_TAG,
                                "parent_trade_id": None, "entry_z": None})
    journal = tj.load_journal()
    journal[0]["opened_at"] = _ny(23, 30).isoformat()
    tj.save_journal(journal)
    client = _client([{"id": "T9", "instrument": "USD_JPY", "currentUnits": "-4000"}])
    _run(client, _ny(10, 59, 10, day=DAY + timedelta(days=1)))
    client.close_trade.assert_not_called()
    _run(client, _ny(11, 0, 10, day=DAY + timedelta(days=1)))
    client.close_trade.assert_called_once_with("T9")


def test_stats_and_the_stop_rule():
    def closed(pnl, i):
        return {"experiment_tag": ub.BREAKOUT_TAG, "status": "SUCCESSFUL" if pnl > 0 else "FAILED", "realized_pnl": pnl, "risk_amount": 10.0,
                "closed_at": f"2026-12-{i:04d}", "opened_at": "2026-12-08T15:00:00+00:00", "account_currency": "SGD"}
    fine = ub.usdjpy_breakout_stats([closed(20, 1), closed(-10, 2)])
    assert fine["closed"] == 2 and fine["total_r"] == pytest.approx(1.0) and fine["stop_rule"] is None
    assert "below the best total" in ub.usdjpy_breakout_stats([closed(-10, i) for i in range(70)])["stop_rule"]
    assert "mean R" in ub.usdjpy_breakout_stats([closed(-10, i) if i % 6 else closed(5, i) for i in range(150)])["stop_rule"]


# ---- wiring

def test_dashboard_card_switch_scheduler_and_catch_up(tmp_path, monkeypatch):
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    import app as flask_app
    _isolate(tmp_path, monkeypatch)
    card = next(c for c in flask_app._strategy_cards(ds.load_state(), []) if c["field"] == "usdjpy_breakout_enabled")
    assert card["enabled"] and card["main"] and card["name"] == "USD/JPY Breakout" and card["last_check"]
    flask_app.app.testing = True
    client = flask_app.app.test_client()
    client.post("/settings", data={"strategy_capital": "4000", "reset_capital": "1"})
    assert ds.load_state().usdjpy_breakout_enabled is True
    client.post("/strategies", data={"rsi_breakout_enabled": "on"})
    assert ds.load_state().usdjpy_breakout_enabled is False                   # the dashboard switch turns it off, and it stays off

    with patch.object(flask_app, "BackgroundScheduler") as scheduler:
        flask_app.start_scheduler()
    assert any(c.args[0] is flask_app.check_usdjpy_breakout for c in scheduler.return_value.add_job.call_args_list)
    with patch.object(flask_app, "pull_state_from_github"), patch.object(flask_app, "check_rsi_breakout"), patch.object(flask_app, "check_rsi_open"), \
         patch.object(flask_app, "check_nas100_momentum"), patch.object(flask_app, "check_usdjpy_breakout") as check:
        flask_app.catch_up_rsi_checks()
    check.assert_called_once()


def test_the_digest_shows_the_forward_test():
    from notification_formats import format_scan_digest_message
    text = format_scan_digest_message(0, [], breakout_stats=ub.usdjpy_breakout_stats([]))
    assert "USD/JPY Breakout" in text and "0/150 trades" in text
