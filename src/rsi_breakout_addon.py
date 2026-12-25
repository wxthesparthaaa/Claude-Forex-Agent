"""
RSI Breakout (US indices) -- a small-size FORWARD TEST, switched off by default (Settings -> Advanced). Built 2026-11-24 at the user's request
to test the one rule that survived the day's research with REAL practice-account fills.

THE RULE, stated plainly (scripts/research_rsi_breakout_2026_11_24.py, variant B, and its follow-ups): on 5-minute bars of SPX500_USD, NAS100_USD
and US30_USD, take the NEXT-BAR entry after RSI(14) of the mid close crosses ABOVE 70 (LONG) or BELOW 30 (SHORT), inside the US cash session
(09:30-16:00 New York). Hard stop 1.5 x ATR14 from the fill; exit when RSI crosses back through 50 against the position, or at the session end.
Momentum, not reversal: it buys strength and sells weakness.

WHAT THE RESEARCH SAID, and what it did not. Real bid/ask history 2016-2026 on these three indices: about 22 trades a week, gross +0.138 R per
trade (p < 0.0001), net +0.045 R pooled, +0.131 R in the 2021-2025 holdout (p 0.0005), +0.097 R on the fresh 2025-10.. data, positive gross in every
year and on all three indices, and the same sign on 15-minute bars (net +0.083) and on 13 never-seen non-US indices (gross +0.069, but their larger
spreads leave it net negative). BUT: the 2016-2020 NET result was negative (-0.045 R), dozens of other tests were run around this one that the
significance corrections do not cover, nothing here has ever traded live, and it did NOT work on forex (gross about 0, net -0.2 R). Tested and NOT
adopted: waiting for 2-3 confirming closes, a 2 ATR stop, a VWAP filter -- none improved the per-trade result significantly, so the plain rule is used.

PRE-REGISTERED FORWARD TEST (written before the first live trade):
  expected net mean about +0.05 to +0.13 R per trade (R = the stop distance), about 20 trades a week while the toggle is on; at ~22 a week it takes about
  20 weeks (about 450 trades) before a +0.1 R mean can be told from zero; an early streak, good or bad, is NOT evidence, and size is NOT to be enlarged on it.
  STOP EARLY (switch it off and re-examine) if, after 100 closed trades, the mean R is below -0.10, or the 30 most recent trades' mean R is below -0.30.
  What a few weeks CAN show: whether live fills match the backtest (entry slippage, the stop being hit by a spread spike, the 5-minute scheduler delay) --
  compare the journal's entry_price with the signal bar's close and the realized R with the research's +0.05..+0.13 on the same hours.

MECHANICS (fixed here, not tuned):
  * Runs 5, 20 and 50 seconds after every 5-minute bar close (5 s since 2026-12-10, 20 and 50 s since 2026-12-05; before that on an interval whose phase depended on the last restart, so orders went in
    14-275 seconds late). For each index it reads the latest ~300 COMPLETE 5-minute bars, computes Wilder RSI(14) and ATR14 on the
    mid prices, and looks at the LAST complete bar only. A signal needs: RSI crossed 70 (up) or 30 (down) on that bar, the bar started 09:30-15:50 New York
    on a weekday (so the entry bar is still inside the session), and the bar closed no more than 8 minutes ago (otherwise the entry would be late; a
    stale bar also means the market is shut). Each (instrument, bar) is acted on once, whatever happens (the log), except that an order that FAILED to
    reach OANDA is retried on the next tick (up to 3 attempts) while the bar is still fresh.
  * Entry at the live ask (long) / bid (short); stop 1.5 x ATR14 beyond it; a take-profit 100 ATR away (10 ATR until 2026-12-26, when it turned out to be hit and to cut winners short: LIVE_REVIEW_2026_12_25.md; the app requires one on every order; the research
    had none and this is far beyond any normal move). One position per index; the usual risk gates (heat, trades per day, daily loss) apply.
  * Sized at 25% of the app's normal risk per trade (RISK_FRACTION; Half size mode applies on top), in the instrument's own unit step (0.01 units).
    A trade may be rounded UP to the smallest tradeable size as long as it never risks more than one normal trade.
  * Exits, checked every tick: RSI of the latest complete bar back through 50 against the position; or 15:55 New York or later; or held more than 7
    hours (a safety net for a missed tick). Closed at market and journaled. The position's own stop is the only other exit.
  * Needs the toggle ON and autopilot active. Nothing runs, and nothing is fetched, while the toggle is off.

KNOWN DIFFERENCES FROM THE RESEARCH: RSI here is seeded from the last ~300 bars instead of the full history (the Wilder smoothing forgets the seed within
about 100 bars; the difference is far below a point of RSI); the entry happens at the first tick after the bar closes (up to ~5 minutes later; the
research's one-extra-bar delay still gave net +0.113 R in the holdout); the exit at the session end is the first tick at or after 15:55 New York (12:55 on US holidays and early-close days, when the futures halt at
13:00-13:15; signals there stop at the 12:40 bar; the research ended those days' trades at the last bar before the halt).
"""
from __future__ import annotations

import math
import threading
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from autopilot import PhaseState, is_auto_execute_mode
from crypto_flow_addon import TransientSkip, size_units
from currency_exposure import currency_deltas_for_trade
from instrument_metadata import fetch_instrument_metadata, round_price
from oanda_client import OandaClient
from pricing import fetch_bid_ask, fetch_mid_price
from position_sizing import resolve_conversion_rate
from risk_engine import AccountState, ProposedTrade, RiskConfig, RiskViolation, validate_trade, risk_amount_for_trade
from state_paths import STATE_DIR, atomic_write_json, load_json_resilient
from telegram_notifier import send_message
from trade_execution import INDEX_ORDER_LOCK, only_these_open, place_and_record
from trade_journal import FAILED, JOURNAL_LOCK, SUCCESSFUL, load_journal, open_entries, save_journal

import os

RSI_BREAKOUT_TAG = "RSI_BREAKOUT"
INSTRUMENTS = ["SPX500_USD", "NAS100_USD", "US30_USD"]
RSI_N, RSI_HIGH, RSI_LOW, RSI_EXIT, ATR_N = 14, 70.0, 30.0, 50.0, 14
STOP_ATR, TARGET_ATR = 1.5, 100.0        # the target is only there because every order needs one; 100 ATR is meant never to be hit (was 10 until 2026-12-26)
BAR_MINUTES = 5
HISTORY_BARS = 300
SIGNAL_MAX_AGE_MINUTES = 8          # the signal bar must have closed this recently
MAX_HOLD_HOURS = 7                  # safety net
MAX_OPEN_ATTEMPTS = 3
RISK_FRACTION = 0.25
NEW_YORK = ZoneInfo("America/New_York")
SESSION_OPEN = (9, 30)              # bar START times allowed for a signal: 09:30 .. 15:50
LAST_SIGNAL_START = (15, 50)
EXIT_FROM = (15, 55)                # close positions at or after this New York time

RSI_BREAKOUT_LOG_PATH = os.path.join(STATE_DIR, "rsi_breakout_log.json")
MAX_LOG_ENTRIES = 600
_lock = threading.Lock()
_LOG_LOCK = threading.Lock()


# ------------------------------------------------------------------ signal maths (pure, unit-tested)

def rsi_series(closes: list, n: int = RSI_N) -> list:
    """Wilder RSI; None until index n (the same recursion as the research's rsi_arr)."""
    out = [None] * len(closes)
    if len(closes) <= n:
        return out
    ups = [max(closes[i] - closes[i - 1], 0.0) for i in range(1, len(closes))]
    dns = [max(closes[i - 1] - closes[i], 0.0) for i in range(1, len(closes))]
    ag, al = sum(ups[:n]) / n, sum(dns[:n]) / n
    out[n] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    for i in range(n, len(ups)):
        ag = (ag * (n - 1) + ups[i]) / n
        al = (al * (n - 1) + dns[i]) / n
        out[i + 1] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def atr_at(highs: list, lows: list, closes: list, i: int, n: int = ATR_N):
    """Mean true range of the n bars ending at bar i (inclusive), as the research (needs i >= n)."""
    if i < n:
        return None
    trs = [max(highs[k] - lows[k], abs(highs[k] - closes[k - 1]), abs(lows[k] - closes[k - 1])) for k in range(i - n + 1, i + 1)]
    return sum(trs) / n


def cross_direction(prev_rsi, cur_rsi):
    if prev_rsi is None or cur_rsi is None:
        return None
    if prev_rsi <= RSI_HIGH < cur_rsi:
        return "LONG"
    if prev_rsi >= RSI_LOW > cur_rsi:
        return "SHORT"
    return None


def should_exit(direction: str, rsi_now) -> bool:
    if rsi_now is None:
        return False
    return rsi_now < RSI_EXIT if direction == "LONG" else rsi_now > RSI_EXIT


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts[:19]).replace(tzinfo=timezone.utc)


def parse_bars(candles: list) -> list:
    """Complete mid bars as (start datetime UTC, high, low, close), oldest first."""
    return [(_parse(c["time"]), float(c["mid"]["h"]), float(c["mid"]["l"]), float(c["mid"]["c"])) for c in candles if c.get("complete")]


def _hm(dt_ny: datetime) -> tuple:
    return (dt_ny.hour, dt_ny.minute)


# US market holidays and early closes. On these days CME equity-index futures (which OANDA's index CFDs follow) halt at 13:00 New York (holidays) or
# 13:15 (early closes such as the day after Thanksgiving), and the research's trades ended at the last bar before that halt. Without this the module
# would hold a position through the halt (on the day after Thanksgiving: through the whole weekend) and only try to close it at 15:55.
SHORT_DAY_LAST_SIGNAL_START = (12, 40)
SHORT_DAY_EXIT_FROM = (12, 55)


def _nth_weekday(year: int, month: int, weekday: int, n: int):
    from datetime import date
    d = date(year, month, 1)
    d += timedelta(days=(weekday - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def _last_weekday(year: int, month: int, weekday: int):
    from datetime import date
    d = date(year, month + 1, 1) - timedelta(days=1) if month < 12 else date(year, 12, 31)
    return d - timedelta(days=(d.weekday() - weekday) % 7)


def _observed(d):
    return d + timedelta(days=1) if d.weekday() == 6 else (d - timedelta(days=1) if d.weekday() == 5 else d)


def _easter(year: int):
    from datetime import date
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    return date(year, month, (h + l - 7 * m + 114) % 31 + 1)


def us_short_session_days(year: int) -> set:
    """NYSE holidays (observed) plus its 13:00 early-close days, for one year."""
    from datetime import date
    days = {
        _observed(date(year, 1, 1)), _nth_weekday(year, 1, 0, 3), _nth_weekday(year, 2, 0, 3), _easter(year) - timedelta(days=2),
        _last_weekday(year, 5, 0), _observed(date(year, 6, 19)), _observed(date(year, 7, 4)), _nth_weekday(year, 9, 0, 1),
        _nth_weekday(year, 11, 3, 4), _observed(date(year, 12, 25)),
    }
    days.add(_nth_weekday(year, 11, 3, 4) + timedelta(days=1))           # day after Thanksgiving
    for early in (date(year, 7, 3), date(year, 12, 24)):
        if early.weekday() < 4 and early not in days:                    # Mon-Thu only (a Friday one is the observed holiday itself)
            days.add(early)
    return days


def is_short_session(ny_dt: datetime) -> bool:
    return ny_dt.date() in us_short_session_days(ny_dt.year)


def signal_window_ok(bar_start_utc: datetime) -> bool:
    ny = bar_start_utc.astimezone(NEW_YORK)
    last = SHORT_DAY_LAST_SIGNAL_START if is_short_session(ny) else LAST_SIGNAL_START
    return ny.weekday() < 5 and SESSION_OPEN <= _hm(ny) <= last


def after_exit_time(now: datetime) -> bool:
    ny = now.astimezone(NEW_YORK)
    exit_from = SHORT_DAY_EXIT_FROM if is_short_session(ny) else EXIT_FROM
    return ny.weekday() >= 5 or _hm(ny) >= exit_from


def detect_signal(bars: list, now: datetime):
    """The signal on the LAST complete bar, or None. bars: parse_bars() output."""
    if len(bars) < HISTORY_BARS // 2:
        return None
    closes = [b[3] for b in bars]
    last = len(bars) - 1
    start = bars[last][0]
    if (bars[last][0] - bars[last - 1][0]) > timedelta(minutes=3 * BAR_MINUTES):
        return None                                           # a gap before the signal bar (the research required contiguous bars)
    if not signal_window_ok(start):
        return None
    if now - (start + timedelta(minutes=BAR_MINUTES)) > timedelta(minutes=SIGNAL_MAX_AGE_MINUTES):
        return None                                           # stale: the entry would be late (or the market is shut)
    rsi = rsi_series(closes)
    direction = cross_direction(rsi[last - 1], rsi[last])
    atr = atr_at([b[1] for b in bars], [b[2] for b in bars], closes, last)
    if direction is None or atr is None or atr <= 0:
        return None
    return {"direction": direction, "bar": start.strftime("%Y-%m-%dT%H:%M"), "rsi": rsi[last], "atr": atr, "close": closes[last]}


# ------------------------------------------------------------------ what the last check saw (display only: it never changes a decision)

def reading(bars: list, now: datetime, cross=None, window_ok=None, label: str = "70/30") -> dict:
    """What the last complete bar says and WHY it is or is not a signal, in the same order of checks as detect_signal (this is for the dashboard
    so that 'quiet' and 'broken' can be told apart). cross / window_ok default to this module's rule; the RSI Open add-on passes its own."""
    cross = cross or cross_direction
    window_ok = window_ok or signal_window_ok
    if not bars:
        return {"reason": "no complete bars returned"}
    last = len(bars) - 1
    start = bars[last][0]
    rsi = rsi_series([b[3] for b in bars])
    cur = rsi[last]
    age = (now - (start + timedelta(minutes=BAR_MINUTES))).total_seconds() / 60.0
    out = {"bar": start.strftime("%H:%M"), "rsi": None if cur is None else round(cur, 1), "age_min": round(age, 1), "n_bars": len(bars)}
    if len(bars) < HISTORY_BARS // 2:
        out["reason"] = f"only {len(bars)} bars fetched (needs {HISTORY_BARS // 2})"
    elif last >= 1 and (bars[last][0] - bars[last - 1][0]) > timedelta(minutes=3 * BAR_MINUTES):
        out["reason"] = "a gap before the last bar"
    elif not window_ok(start):
        out["reason"] = "last bar is outside the signal window (pre-market, after the window, a weekend or a holiday)"
    elif age > SIGNAL_MAX_AGE_MINUTES:
        out["reason"] = f"last bar closed {age:.0f} min ago (market shut or feed late)"
    elif last >= 1 and cross(rsi[last - 1], rsi[last]):
        out["reason"] = "SIGNAL"
    else:
        out["reason"] = f"no {label} cross on the last bar"
    return out


class Status:
    """In-memory record of the latest check of one add-on: when it ran, a note, and the last reading per instrument. Not persisted (a restart resets
    it, which is itself informative: the page then says no check has run since boot)."""

    STALE_MINUTES = 12            # a healthy add-on checks every 5 minutes

    def __init__(self, name: str):
        self.name = name
        self.booted_at = datetime.now(timezone.utc)
        self.tick_at = None
        self.note = "no check has run since this process started"
        self.instruments = {}
        self._lock = threading.Lock()

    def tick(self, note: str = None) -> None:
        with self._lock:
            self.tick_at = datetime.now(timezone.utc)
            if note is not None:
                self.note = note

    def set(self, instrument: str, info: dict) -> None:
        with self._lock:
            self.instruments[instrument] = info

    def lines(self, now: datetime = None) -> list:
        now = now or datetime.now(timezone.utc)
        with self._lock:
            if self.tick_at is None:
                return [f"{self.name}: no check has run since this process started at {self.booted_at.strftime('%H:%M')} UTC"]
            age = (now - self.tick_at).total_seconds() / 60.0
            head = f"{self.name}: last check {self.tick_at.strftime('%H:%M:%S')} UTC ({age:.0f} min ago)" + (" -- LATE, the 5-minute check may not be running" if age > self.STALE_MINUTES else "") + f" -- {self.note}"
            rows = []
            for ins in INSTRUMENTS:
                i = self.instruments.get(ins)
                if i:
                    rsi = "" if i.get("rsi") is None else f"RSI {i['rsi']} (bar {i.get('bar', '?')}): "
                    rows.append(f"{ins[:6]} {rsi}{i.get('reason', '')}")
            return [head] + rows


STATUS = Status("RSI Breakout")


# ------------------------------------------------------------------ log of acted-on signals

def load_log() -> list:
    return load_json_resilient(RSI_BREAKOUT_LOG_PATH, [])


def _save_log(entries: list) -> None:
    atomic_write_json(RSI_BREAKOUT_LOG_PATH, entries[-MAX_LOG_ENTRIES:])
    try:
        from github_state_sync import push_state_to_github
        push_state_to_github(RSI_BREAKOUT_LOG_PATH)
    except Exception as e:
        print(f"WARNING: failed to push rsi_breakout_log.json to GitHub: {e}", flush=True)


def record_log(instrument: str, bar: str, result: str, detail: dict = None) -> None:
    with _LOG_LOCK:
        entries = load_log()
        entries.append({"instrument": instrument, "bar": bar, "result": result, "at": datetime.now(timezone.utc).isoformat(), **(detail or {})})
        _save_log(entries)


def bar_already_handled(entries: list, instrument: str, bar: str) -> bool:
    return any(e["instrument"] == instrument and e["bar"] == bar and e["result"] != "retry" for e in entries)


def attempts_so_far(entries: list, instrument: str, bar: str) -> int:
    return sum(1 for e in entries if e["instrument"] == instrument and e["bar"] == bar and e["result"] == "retry")


# ------------------------------------------------------------------ orders

def _open_position(client, instrument: str, signal: dict, risk_config: RiskConfig, account: AccountState, diag: dict) -> bool:
    """True when the trade was placed; False for a deliberate final skip (reason in diag["skip_reason"]); raises TransientSkip / API errors for retry."""
    direction = signal["direction"]
    meta = fetch_instrument_metadata(client, [instrument]).get(instrument)
    raw = next((i for i in client.get_instruments([instrument]) if i["name"] == instrument), None)
    if meta is None or raw is None:
        raise TransientSkip("instrument details unavailable")
    quote = fetch_bid_ask(client, instrument)
    if quote is None:
        raise TransientSkip("no live price")
    bid, ask = quote
    fill_price = ask if direction == "LONG" else bid
    sign = 1 if direction == "LONG" else -1
    stop_loss = float(round_price(meta, fill_price - sign * STOP_ATR * signal["atr"]))
    take_profit = float(round_price(meta, fill_price + sign * TARGET_ATR * signal["atr"]))
    entry_price = float(round_price(meta, fill_price))
    if not ((stop_loss < entry_price < take_profit) if direction == "LONG" else (take_profit < entry_price < stop_loss)):
        diag["skip_reason"] = "stop/target not on the right sides of the entry"
        return False
    summary = client.get_account_summary()
    account_currency = summary.get("currency", "USD")
    try:
        conversion_rate = resolve_conversion_rate(meta.quote_currency, account_currency, lambda pair: fetch_mid_price(client, pair))
    except ValueError as e:
        raise TransientSkip(f"conversion rate failed: {e}")
    risk_amount = risk_amount_for_trade(account.equity, risk_config) * RISK_FRACTION
    normal_risk_cap = account.equity * risk_config.risk_per_trade_pct / 100.0
    units = size_units(direction, int(raw.get("tradeUnitsPrecision", 2)), raw.get("minimumTradeSize", "0.01"), raw.get("maximumOrderUnits", "1000"),
                       fill_price, stop_loss, risk_amount, conversion_rate, risk_ceiling=normal_risk_cap)
    if units == 0:
        diag["skip_reason"] = "smallest tradeable size exceeds the risk budget"
        return False
    risk_amount = max(risk_amount, float(abs(Decimal(str(units))) * abs(Decimal(str(fill_price)) - Decimal(str(stop_loss))) * conversion_rate))
    proposed = ProposedTrade(instrument=instrument, direction=direction, risk_amount=risk_amount,
                              currency_deltas=currency_deltas_for_trade(instrument, direction))
    try:
        validate_trade(proposed, account, risk_config)
    except RiskViolation as e:
        from dashboard_state import record_risk_limit_skip
        record_risk_limit_skip("RSI Breakout", str(e))
        diag["skip_reason"] = f"risk limit: {e}"
        return False
    candidate = {
        "instrument": instrument, "direction": direction, "units": units, "entry_price": entry_price,
        "stop_loss": stop_loss, "take_profit": take_profit,
        "confidence_pct": 0.0,  # a forward test with no calibrated win probability
        "rationale": [f"RSI Breakout (forward test): RSI(14) crossed {'above 70' if direction == 'LONG' else 'below 30'} on the {signal['bar']} UTC 5-minute bar "
                      f"(RSI {signal['rsi']:.1f}); stop 1.5 x ATR14 ({signal['atr']:.2f}); exits when RSI crosses back through 50 or at 15:55 New York"],
        "account_currency": account_currency, "risk_amount": risk_amount,
        "experiment_tag": RSI_BREAKOUT_TAG, "parent_trade_id": None, "entry_z": signal["rsi"],
    }
    try:
        with INDEX_ORDER_LOCK:
            # A NAS100 Momentum position the SAME way does not block this strategy (it traded NAS100 on its own before that one existed); anything else does.
            theirs = {e["trade_id"] for e in open_entries(load_journal()) if e.get("experiment_tag") == "NAS100_MOMENTUM" and e["instrument"] == instrument}
            if theirs and only_these_open(client, instrument, direction, theirs):
                result = place_and_record(client, candidate, allow_duplicate=True)
            else:
                result = place_and_record(client, candidate)
    except Exception as e:
        raise TransientSkip(f"order request failed: {e}")
    if not result["success"]:
        diag["skip_reason"] = f"order not filled: {result.get('reason')}"
        return False
    try:
        send_message(f"\U0001F9EA <b>RSI Breakout (forward test)</b>: {direction} {instrument} -- {units} units @ {entry_price}\n"
                     f"RSI {signal['rsi']:.1f} crossed {'70' if direction == 'LONG' else '30'}; SL {stop_loss}; exits when RSI crosses back through 50 or at 15:55 New York.")
    except Exception as e:
        print(f"WARNING: RSI Breakout open notification failed for {instrument} (trade already placed and journaled): {e}", flush=True)
    return True


def gap_tag(client, instrument: str, signal: dict, now: datetime) -> dict:
    """Forward-test TRACKING only (2026-12-06): the overnight gap (today's 09:30 New York open minus the previous cash session's last close, mid prices) and whether it is aligned with the trade
    (long: gap >= 0, short: gap <= 0), plus whether the signal bar is inside the first 30 minutes (the window the research covered). Called after the order has been placed; any failure gives None
    values and never raises, so it cannot change a trade. Used by rsi_forward_tracking."""
    out = {"gap": None, "gap_aligned": None, "open_window": None}
    try:
        start = datetime.strptime(signal["bar"], "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
        out["open_window"] = SESSION_OPEN <= _hm(start.astimezone(NEW_YORK)) < (10, 0)
    except Exception:
        pass
    try:
        from rsi_open_addon import fetch_gap, gap_aligned
        gap = fetch_gap(client, instrument, now)
        out["gap"] = None if gap is None else round(gap, 4)
        out["gap_aligned"] = gap_aligned(signal["direction"], gap)
    except Exception as e:
        print(f"WARNING: RSI Breakout could not read the overnight gap for {instrument} (tracking only): {e}", flush=True)
    return out


def _close(client, entry: dict, why: str) -> None:
    try:
        result = client.close_trade(entry["trade_id"])
    except Exception as e:
        print(f"WARNING: RSI Breakout close failed for {entry['instrument']} ({entry['trade_id']}): {e}", flush=True)
        return
    fill = result.get("orderFillTransaction", {})
    try:
        pnl = float(fill.get("pl", 0))
    except (TypeError, ValueError):
        pnl = 0.0
    exit_price = fill.get("price")
    with JOURNAL_LOCK:
        entries = load_journal()
        for e in entries:
            if e["trade_id"] == entry["trade_id"]:
                e["realized_pnl"] = pnl
                e["exit_price"] = float(exit_price) if exit_price is not None else None
                e["closed_at"] = datetime.now(timezone.utc).isoformat()
                e["status"] = SUCCESSFUL if pnl > 0 else FAILED
                break
        save_journal(entries)
    try:
        send_message(f"\U0001F9EA <b>RSI Breakout</b> closed ({why}): {entry['direction']} {entry['instrument']} -- P&L {pnl:+.2f} {entry.get('account_currency', '')}")
    except Exception as e:
        print(f"WARNING: RSI Breakout close notification failed for {entry['instrument']}: {e}", flush=True)


# ------------------------------------------------------------------ the scheduled tick

def _fetch_bars(client, instrument: str, now: datetime) -> list:
    start = (now - timedelta(minutes=BAR_MINUTES * (HISTORY_BARS + 20))).strftime("%Y-%m-%dT%H:%M:%SZ")
    end = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    return parse_bars(client.get_candles(instrument, f"M{BAR_MINUTES}", from_time=start, to_time=end))


def check_rsi_breakout(client: OandaClient = None, enabled: bool = None, now: datetime = None) -> list:
    if not _lock.acquire(blocking=False):
        return []
    try:
        return _check_unsafe(client, enabled, now)
    finally:
        _lock.release()


def _check_unsafe(client, enabled, now) -> list:
    from dashboard_state import account_state_from_tracked_capital, load_state, risk_config_from_state

    state = load_state()
    if not (enabled if enabled is not None else state.rsi_breakout_enabled):
        STATUS.tick("the toggle is OFF: nothing runs")
        return []
    if not is_auto_execute_mode(PhaseState(**state.phase_state)):
        STATUS.tick("autopilot is not active: nothing runs")
        return []
    STATUS.tick("checking")
    client = client or OandaClient()
    now = now or datetime.now(timezone.utc)
    opened = []

    # 1) exits for every open RSI Breakout position
    open_now = [e for e in open_entries(load_journal()) if e.get("experiment_tag") == RSI_BREAKOUT_TAG]
    for entry in open_now:
        try:
            held = now - datetime.fromisoformat(entry["opened_at"])
            if after_exit_time(now):
                _close(client, entry, "session end")
            elif held > timedelta(hours=MAX_HOLD_HOURS):
                _close(client, entry, f"held over {MAX_HOLD_HOURS}h")
            else:
                bars = _fetch_bars(client, entry["instrument"], now)
                if bars and now - (bars[-1][0] + timedelta(minutes=BAR_MINUTES)) <= timedelta(minutes=SIGNAL_MAX_AGE_MINUTES + 7):
                    rsi_now = rsi_series([b[3] for b in bars])[-1]
                    if should_exit(entry["direction"], rsi_now):
                        _close(client, entry, f"RSI back through {RSI_EXIT:.0f} ({rsi_now:.1f})")
        except Exception as e:
            print(f"WARNING: RSI Breakout exit check failed for {entry['instrument']}: {e}", flush=True)

    # 2) entries
    log = load_log()
    held_instruments = {e["instrument"] for e in open_entries(load_journal()) if e.get("experiment_tag") == RSI_BREAKOUT_TAG}
    try:
        account = account_state_from_tracked_capital(state, load_journal())
        risk_config = risk_config_from_state(state)
    except Exception as e:
        print(f"WARNING: RSI Breakout tick failed before opening: {e}", flush=True)
        STATUS.tick(f"FAILED before looking for entries: {type(e).__name__}: {e}"[:200])
        return opened
    for instrument in INSTRUMENTS:
        if instrument in held_instruments:
            STATUS.set(instrument, {"reason": "a position is open: no new entry until it closes"})
            continue
        try:
            bars = _fetch_bars(client, instrument, now)
            signal = detect_signal(bars, now)
            STATUS.set(instrument, reading(bars, now))
        except Exception as e:
            print(f"WARNING: RSI Breakout could not read {instrument}: {e}", flush=True)
            STATUS.set(instrument, {"reason": f"COULD NOT READ PRICES: {type(e).__name__}"})
            continue
        if signal is None or bar_already_handled(log, instrument, signal["bar"]):
            continue
        detail = {"direction": signal["direction"], "rsi": round(signal["rsi"], 2), "atr": round(signal["atr"], 4)}
        diag = {}
        try:
            ok = _open_position(client, instrument, signal, risk_config, account, diag)
        except Exception as e:
            print(f"WARNING: RSI Breakout order path failed for {instrument}: {e}", flush=True)
            final = attempts_so_far(log, instrument, signal["bar"]) + 1 >= MAX_OPEN_ATTEMPTS
            record_log(instrument, signal["bar"], "skipped" if final else "retry", {**detail, "reason": f"{type(e).__name__}: {e}"[:200]})
            log = load_log()
            continue
        tag_extra = gap_tag(client, instrument, signal, now) if ok else {}      # AFTER the order: tracking only, can never delay or block an entry
        record_log(instrument, signal["bar"], "opened" if ok else "skipped", {**detail, **tag_extra, **({} if ok else {"reason": diag.get("skip_reason", "unknown")})})
        log = load_log()
        if ok:
            opened.append(instrument)
            try:
                account = account_state_from_tracked_capital(state, load_journal())
            except Exception:
                pass
    STATUS.tick(f"check finished, {len(opened)} opened")
    print(f"INFO: RSI Breakout tick finished -- {len(opened)} opened", flush=True)
    return opened


# ------------------------------------------------------------------ stats for the Telegram digest

FIRST_CHECK_TRADES = 100
STOP_MEAN_R = -0.10          # stop early if the mean R after FIRST_CHECK_TRADES closed trades is below this
RECENT_N, RECENT_STOP_R = 30, -0.30


def rsi_breakout_stats(entries: list = None, now: datetime = None) -> dict:
    """Summary of this forward test for the periodic Telegram digest: closed trades, wins/losses, P&L, mean R (realized P&L / the risk at entry), open
    positions, trades opened today (UTC) and where it stands against the pre-registered stop rule."""
    entries = load_journal() if entries is None else entries
    now = now or datetime.now(timezone.utc)
    mine = [e for e in entries if e.get("experiment_tag") == RSI_BREAKOUT_TAG]
    closed = [e for e in mine if e.get("status") in (SUCCESSFUL, FAILED) and e.get("realized_pnl") is not None]
    closed.sort(key=lambda e: e.get("closed_at") or "")
    wins = sum(1 for e in closed if e["realized_pnl"] > 0)
    losses = sum(1 for e in closed if e["realized_pnl"] < 0)
    rs = [e["realized_pnl"] / e["risk_amount"] for e in closed if e.get("risk_amount")]
    mean_r = sum(rs) / len(rs) if rs else None
    recent = rs[-RECENT_N:]
    recent_mean = sum(recent) / len(recent) if len(recent) >= RECENT_N else None
    today = now.strftime("%Y-%m-%d")
    stop_rule = None
    if len(rs) >= FIRST_CHECK_TRADES and mean_r is not None and mean_r < STOP_MEAN_R:
        stop_rule = f"STOP RULE HIT: mean R {mean_r:+.2f} after {len(rs)} trades (limit {STOP_MEAN_R:+.2f})"
    elif recent_mean is not None and recent_mean < RECENT_STOP_R:
        stop_rule = f"STOP RULE HIT: mean R {recent_mean:+.2f} over the last {RECENT_N} trades (limit {RECENT_STOP_R:+.2f})"
    tracking = []
    try:                                                    # 2026-12-06 forward-test tracking (NAS100 vs the others, gap-aligned vs not); display only
        from rsi_forward_tracking import tracking_lines
        from rsi_open_addon import load_log as load_open_log
        tracking = tracking_lines(entries, {RSI_BREAKOUT_TAG: load_log(), "RSI_OPEN": load_open_log()})
    except Exception as e:
        print(f"WARNING: RSI forward-test tracking lines failed (display only): {e}", flush=True)
    return {"closed": len(closed), "wins": wins, "losses": losses, "pnl": sum(e["realized_pnl"] for e in closed), "mean_r": mean_r,
            "currency": next((e.get("account_currency") for e in mine if e.get("account_currency")), ""),
            "open": sum(1 for e in mine if e.get("status") == "OPEN"), "opened_today": sum(1 for e in mine if str(e.get("opened_at", ""))[:10] == today),
            "stop_rule": stop_rule, "tracking": tracking}
