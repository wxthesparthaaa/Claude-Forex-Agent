"""Tests for the RSI add-ons' status readout (display only) and the post-boot catch-up check added 2026-12-02."""
import os
import sys
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import rsi_breakout_addon as rb  # noqa: E402
import rsi_open_addon as ro  # noqa: E402


def _bars(n, end_start, closes=None, step=5):
    """n complete 5-minute bars ending with the bar that STARTS at end_start (UTC)."""
    out = []
    for k in range(n):
        st = end_start - timedelta(minutes=step * (n - 1 - k))
        c = closes[k] if closes else 100.0 + 0.01 * k
        out.append((st, c + 0.05, c - 0.05, c))
    return out


NOW = datetime(2026, 12, 1, 15, 0, 18, tzinfo=timezone.utc)          # a Tuesday, 10:00:18 New York
LAST_START = datetime(2026, 12, 1, 14, 55, tzinfo=timezone.utc)      # the bar that closed at 15:00


def test_reading_quiet_market():
    r = rb.reading(_bars(300, LAST_START), NOW)
    assert r["reason"] == "no 70/30 cross on the last bar" and r["bar"] == "14:55" and r["n_bars"] == 300


def test_reading_reports_a_signal_like_detect_signal():
    closes = [100.0 + (0.3 if k % 2 else -0.3) * 0.2 for k in range(299)] + [103.0]
    bars = _bars(300, LAST_START, closes)
    sig = rb.detect_signal(bars, NOW)
    r = rb.reading(bars, NOW)
    assert (sig is not None) == (r["reason"] == "SIGNAL")


def test_reading_explains_each_refusal_in_detect_signals_order():
    assert "only 100 bars" in rb.reading(_bars(100, LAST_START), NOW)["reason"]
    pre = datetime(2026, 12, 1, 13, 55, tzinfo=timezone.utc)          # 08:55 New York, before the open
    assert "outside the signal window" in rb.reading(_bars(300, pre), pre + timedelta(minutes=5, seconds=18))["reason"]
    assert "closed" in rb.reading(_bars(300, LAST_START), NOW + timedelta(minutes=20))["reason"]
    gap = _bars(300, LAST_START)
    gap[-1] = (gap[-1][0] + timedelta(minutes=0), *gap[-1][1:])
    gap[-2] = (gap[-2][0] - timedelta(minutes=30), *gap[-2][1:])
    assert rb.reading(gap, NOW)["reason"] == "a gap before the last bar"
    assert rb.reading([], NOW)["reason"] == "no complete bars returned"


def test_status_lines_say_when_nothing_has_run_and_when_it_is_late():
    s = rb.Status("Test")
    assert "no check has run since this process started" in s.lines()[0]
    s.tick("checking")
    s.set("SPX500_USD", {"rsi": 56.1, "bar": "14:55", "reason": "no 70/30 cross on the last bar"})
    lines = s.lines(datetime.now(timezone.utc))
    assert "last check" in lines[0] and "LATE" not in lines[0] and "SPX500 RSI 56.1 (bar 14:55)" in lines[1]
    late = s.lines(datetime.now(timezone.utc) + timedelta(minutes=30))
    assert "LATE" in late[0]


def test_ro_reading_uses_its_own_lines_label():
    r = rb.reading(_bars(300, LAST_START), NOW, cross=ro.cross_direction, window_ok=ro.opening_window_ok, label="75/25")
    assert "75/25" in r["reason"]


def test_checks_update_status_when_toggle_off():
    with patch("dashboard_state.load_state") as ls:
        ls.return_value.rsi_breakout_enabled = False
        rb._check_unsafe(None, None, NOW)
    assert "toggle is OFF" in rb.STATUS.note


def test_catch_up_pulls_state_then_runs_both_checks_and_survives_errors():
    import app
    calls = []
    with patch.object(app, "pull_state_from_github", side_effect=lambda: calls.append("pull")), \
         patch.object(app, "check_rsi_breakout", side_effect=lambda: calls.append("breakout") or (_ for _ in ()).throw(RuntimeError("boom"))), \
         patch.object(app, "check_rsi_open", side_effect=lambda: calls.append("open")),          patch.object(app, "check_nas100_momentum", side_effect=lambda: calls.append("momentum")):
        app.catch_up_rsi_checks()
    assert calls == ["pull", "breakout", "open", "momentum"]            # an exception in one check does not stop the other


def test_catch_up_is_scheduled_once_60_seconds_after_boot():
    import app
    from apscheduler.triggers.date import DateTrigger
    sch = app.start_scheduler()
    try:
        jobs = [j for j in sch.get_jobs() if j.func is app.catch_up_rsi_checks]
        assert len(jobs) == 1 and isinstance(jobs[0].trigger, DateTrigger)
        delta = (jobs[0].trigger.run_date - datetime.now(timezone.utc)).total_seconds()
        assert 0 < delta <= 61 and jobs[0].misfire_grace_time == 180
    finally:
        sch.shutdown(wait=False)


def test_render_ignores_research_only_paths_but_not_requirements():
    text = open(os.path.join(os.path.dirname(__file__), "..", "render.yaml"), encoding="utf-8").read()
    section = text.split("ignoredPaths:")[1].split("envVars:")[0]
    entries = [ln.strip()[2:].strip().strip('"') for ln in section.splitlines() if ln.strip().startswith("- ")]
    for p in ("scripts/**", "tests/**", "*.md", "**/*.md", "*.csv", "config/**"):
        assert p in entries
    for forbidden in ("requirements.txt", "*.txt", "app.py", "src/**", "templates/**", "render.yaml"):
        assert forbidden not in entries                      # anything the live app needs must still trigger a deploy


def test_rsi_checks_run_just_after_each_bar_close_whatever_the_boot_time():
    import app
    trig = app.rsi_bar_close_trigger()
    for boot in (datetime(2026, 12, 7, 14, 31, 7, tzinfo=timezone.utc), datetime(2026, 12, 7, 14, 34, 59, tzinfo=timezone.utc)):
        first = trig.get_next_fire_time(None, boot)
        assert (first.minute % 5, first.second) in ((0, 5), (0, 20), (0, 50))
    t = trig.get_next_fire_time(None, datetime(2026, 12, 7, 14, 35, 0, tzinfo=timezone.utc))
    assert (t.hour, t.minute, t.second) == (14, 35, 5)                        # 5 seconds after the 14:30 bar closes
    t1 = trig.get_next_fire_time(t, t + timedelta(seconds=1))
    assert (t1.minute, t1.second) == (35, 20)                                  # fallback if the bar was not yet published
    t2 = trig.get_next_fire_time(t1, t1 + timedelta(seconds=1))
    assert (t2.minute, t2.second) == (35, 50)                                  # last pass for a late-published bar
    t3 = trig.get_next_fire_time(t2, t2 + timedelta(seconds=1))
    assert (t3.minute, t3.second) == (40, 5)


def test_both_rsi_jobs_use_the_bar_close_trigger_and_other_jobs_do_not():
    import app
    from apscheduler.triggers.cron import CronTrigger
    sch = app.start_scheduler()
    try:
        by_func = {j.func.__name__: j for j in sch.get_jobs()}
        for name in ("check_rsi_breakout", "check_rsi_open"):
            assert isinstance(by_func[name].trigger, CronTrigger) and by_func[name].misfire_grace_time == 30
        assert not isinstance(by_func["check_open_trades"].trigger, CronTrigger)
    finally:
        sch.shutdown(wait=False)
