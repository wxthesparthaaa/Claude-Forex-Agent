"""The 2026-12-05 dashboard: strategy switches and capital reset have their own, narrow effects, and the page renders."""
import os
import re
import sys
from dataclasses import asdict

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))

import app as flask_app
import dashboard_state as ds
import trade_journal as tj
from autopilot import PhaseState

TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "templates", "dashboard.html")


def _setup(tmp_path, monkeypatch, phase="autopilot", kill=False):
    monkeypatch.setattr(tj, "STATE_DIR", str(tmp_path))
    monkeypatch.setattr(tj, "JOURNAL_PATH", str(tmp_path / "trade_journal.json"))
    monkeypatch.setattr(ds, "STATE_DIR", str(tmp_path))
    monkeypatch.setattr(ds, "STATE_PATH", str(tmp_path / "dashboard_state.json"))
    state = ds.default_state()
    state.phase_state = asdict(PhaseState(phase=phase, kill_switch_engaged=kill))
    state.rsi_breakout_enabled = state.rsi_open_enabled = True
    state.vwap_scalp_enabled = state.crypto_flow_enabled = False
    state.friday_preclose_cancel_enabled = True
    state.strategy_starting_capital, state.strategy_realized_pnl = 2000.0, -50.0
    rc = ds.risk_config_from_state(state)
    rc.half_size_mode_enabled = True
    state.risk_config = asdict(rc)
    ds.save_state(state)
    flask_app.app.testing = True
    return flask_app.app.test_client()


def _protected(state):
    return (state.rsi_breakout_enabled, state.rsi_open_enabled, state.vwap_scalp_enabled, state.crypto_flow_enabled,
            state.friday_preclose_cancel_enabled, state.risk_config["half_size_mode_enabled"], state.phase_state["phase"],
            state.phase_state["kill_switch_engaged"])


def test_reset_capital_changes_the_capital_and_nothing_else(tmp_path, monkeypatch):
    # Real incident, 2026-12-05: this exact request switched off autopilot, both RSI strategies, half size mode and the weekend close.
    client = _setup(tmp_path, monkeypatch)
    before = _protected(ds.load_state())
    client.post("/settings", data={"strategy_capital": "5000", "reset_capital": "1"})
    after = ds.load_state()
    assert after.strategy_starting_capital == 5000.0 and after.strategy_realized_pnl == 0.0 and after.peak_tracked_equity == 5000.0
    assert _protected(after) == before


def test_reset_capital_refuses_zero_and_negative_amounts(tmp_path, monkeypatch):
    client = _setup(tmp_path, monkeypatch)
    for bad in ("0", "-100"):
        client.post("/settings", data={"strategy_capital": bad, "reset_capital": "1"})
        assert ds.load_state().strategy_starting_capital == 2000.0


def test_save_strategies_sets_the_four_switches_and_turns_autopilot_on_only(tmp_path, monkeypatch):
    client = _setup(tmp_path, monkeypatch, phase="manual_paper")
    client.post("/strategies", data={"rsi_breakout_enabled": "on"})
    s = ds.load_state()
    assert (s.rsi_breakout_enabled, s.rsi_open_enabled, s.vwap_scalp_enabled, s.crypto_flow_enabled) == (True, False, False, False)
    assert s.phase_state["phase"] == "autopilot"
    assert s.strategy_starting_capital == 2000.0 and s.strategy_realized_pnl == -50.0
    assert s.friday_preclose_cancel_enabled and s.risk_config["half_size_mode_enabled"]


def test_save_strategies_keeps_a_pause_in_place(tmp_path, monkeypatch):
    client = _setup(tmp_path, monkeypatch, kill=True)
    client.post("/strategies", data={"rsi_open_enabled": "on"})
    assert ds.load_state().phase_state["kill_switch_engaged"] is True


def test_saving_safety_settings_never_touches_the_strategy_switches_autopilot_or_pause(tmp_path, monkeypatch):
    client = _setup(tmp_path, monkeypatch, kill=True)
    client.post("/settings", data={"half_size_mode_enabled": "on", "risk_per_trade_pct": "1.5", "friday_preclose_cancel_enabled": "on"})
    s = ds.load_state()
    assert s.rsi_breakout_enabled and s.rsi_open_enabled and s.phase_state["phase"] == "autopilot" and s.phase_state["kill_switch_engaged"]


def test_the_safety_form_sends_every_checkbox_its_handler_reads():
    # an absent checkbox is read as "off", so the form that posts to the safety handler must contain every one of them
    html = open(TEMPLATE, encoding="utf-8").read()
    form = next(f for f in re.findall(r'<form method="post" action="/settings".*?</form>', html, re.S) if "strategy_capital" not in f)
    source = open(os.path.join(os.path.dirname(TEMPLATE), "..", "app.py"), encoding="utf-8").read()
    handler = source[source.index('@app.route("/settings"'):source.index("def catch_up_rsi_checks")]
    for name in re.findall(r'request\.form\.get\("([a-z0-9_]+)"\) == "on"', handler):
        assert f'name="{name}"' in form, f"{name} is read by /settings but missing from the safety form: saving would switch it off"


def test_every_strategy_switch_is_on_the_page_in_the_strategy_form():
    html = open(TEMPLATE, encoding="utf-8").read()
    assert 'action="/strategies"' in html and 'name="{{ s.field }}"' in html


class _FakeClient:
    def get_account_summary(self):
        return {"NAV": "119336", "currency": "SGD"}


def test_dashboard_renders_with_the_headline_figures(tmp_path, monkeypatch):
    client = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(flask_app, "OandaClient", _FakeClient)
    monkeypatch.setattr(flask_app, "check_open_trades", lambda c: None)
    monkeypatch.setattr(flask_app, "reconcile_orphan_trades", lambda c: None)
    monkeypatch.setattr(flask_app, "live_trades_view", lambda c: [])
    tj.save_journal([{"trade_id": "1", "experiment_tag": "RSI_BREAKOUT", "status": tj.SUCCESSFUL, "realized_pnl": 12.5, "instrument": "US30_USD",
                      "direction": "LONG", "opened_at": "2026-12-01T15:00:00+00:00", "closed_at": "2026-12-01T16:00:00+00:00", "risk_amount": 9.0}])
    page = client.get("/").get_data(as_text=True)
    for text in ("Capital", "Gain this week", "Win rate", "Gain each week", "RSI Breakout", "RSI Open", "Reset capital", "Developer notes", "100<small>%", "+12.50"):
        assert text in page, text
