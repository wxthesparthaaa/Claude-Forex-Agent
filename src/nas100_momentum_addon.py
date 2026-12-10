"""
NAS100 Momentum (noise-area intraday momentum) -- a small-size FORWARD TEST on the PRACTICE account only. Built 2026-12-07 at the user's request
("yes build the NAS100 one into practice, switched on").

THE RULE (Zarattini, Aziz, Barbon 2024, as backtested in scripts/research_noise_area_momentum_2026_12_07.py), NAS100_USD, 5-minute bars, mid prices:
  sigma(time)  = the average distance |price / that day's 09:30 New York open - 1| at the same time of day over the previous 14 cash sessions
  upper line   = max(today's open, previous session's last price) x (1 + sigma);  lower line = min(of the two) x (1 - sigma)
  VWAP         = today's session average price, weighted by tick volume
  Decisions ONLY at 10:00, 10:30, ... 15:30 New York. Flat -> BUY if price > max(upper, VWAP), SELL if price < min(lower, VWAP).
  A long is closed when price < max(upper, VWAP), a short when price > min(lower, VWAP); the opposite side may be entered at the same check.
  Everything is closed at 16:00 New York (12:55 on US holidays and early-close days).

SAFETY STOP (added to the published rule, tested before building): 0.5 x the 14-session average daily range (D-ATR) from the entry, held at the broker. 1 R is that
distance. After a stop-out there is NO re-entry until the rule itself would have exited and then signals again.

WHAT THE RESEARCH SAID (real bid/ask 2016-01..2026-12-04, with this stop, after spreads; scripts/research_three_passes_R_2026_12_07.py): +0.050 R per trade
(se 0.014), 39% of trades win, average win +0.66 R against average loss -0.34 R, about 4.2 trades a week, +118 R in total, largest fall 19.6 R.
2016-2020 +0.046, 2021-2025 +0.056, 2025-26 +0.045 (not significant on its own). HONEST LIMITS: without its best 50 days the result is negative; the longest spell
below a previous high was 474 trading days; S&P 500 was weak and US30 showed nothing, so this is NAS100 only; nothing here has traded live.

PRE-REGISTERED FORWARD TEST (written before the first live trade): expected net mean about +0.05 R per trade. An edge that small needs roughly 500 to 700 closed
trades (2.5 to 3 years) to be told apart from zero, so a good or bad streak is NOT evidence and size is NOT to be enlarged on it. STOP EARLY (switch it off and
re-examine) if, after 100 closed trades, the mean R is below -0.10, or if the running total of R falls more than 25 R below its highest point (worse than anything
in 2016-2026). What a few weeks CAN show: whether live fills match the backtest.

MECHANICS: runs 5, 20 and 50 seconds after every 5-minute bar close (the 5-second pass since 2026-12-10). The rule's own position is recomputed from today's bars at every check, so a restart cannot
lose it. An entry is placed only within 8 minutes of the check that created it (never late); exits happen whenever the rule is no longer in the trade's direction.
Sized at 25% of the app's normal risk per trade, a take-profit 8 D-ATR away (the app requires one on every order; the research had none). The account nets
positions, so it never opens against an open NAS100 position of another strategy. Needs the toggle ON, autopilot active and OANDA_ENV = practice. Journal tag
NAS100_MOMENTUM, own log config/nas100_momentum_log.json.

KNOWN DIFFERENCES FROM THE RESEARCH: entries and exits fill a few seconds after the check (the research used the next bar's opening price; filling a full bar later
still passed); the 12:55 exit on short days is slightly earlier than the research's last bar; entries skipped because another strategy holds the opposite side did not
exist in the research.
"""
from __future__ import annotations

import os
import threading
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from autopilot import PhaseState, is_auto_execute_mode
from crypto_flow_addon import TransientSkip, size_units
from currency_exposure import currency_deltas_for_trade
from instrument_metadata import fetch_instrument_metadata, round_price
from oanda_client import OandaClient
from pricing import fetch_bid_ask, fetch_mid_price
from position_sizing import resolve_conversion_rate
from risk_engine import ProposedTrade, RiskViolation, risk_amount_for_trade, validate_trade
from state_paths import STATE_DIR, atomic_write_json, load_json_resilient
from telegram_notifier import send_message
from trade_execution import INDEX_ORDER_LOCK, opposite_position_open, place_and_record
from trade_journal import FAILED, JOURNAL_LOCK, SUCCESSFUL, load_journal, open_entries, save_journal

import rsi_breakout_addon as rb

NOISE_TAG = "NAS100_MOMENTUM"
NAME = "NAS100 Momentum"
INSTRUMENT = "NAS100_USD"
LOOKBACK, MIN_OBS = 14, 10
SLOTS, MIN_SESSION_BARS = 78, 36                  # a cash session is 78 five-minute slots from 09:30 New York
MARKS = list(range(5, 72, 6))                     # the slots that END at 10:00, 10:30, ... 15:30
STOP_DATR, TARGET_DATR = 0.5, 8.0
RISK_FRACTION = 0.25
SIGNAL_MAX_AGE_MINUTES = 8
MAX_OPEN_ATTEMPTS = 3
EXIT_FROM = (16, 0)
HISTORY_DAYS, CHUNK_DAYS = 42, 12                 # calendar days fetched, in pieces below OANDA's 5000-candle limit
FIRST_CHECK_TRADES, STOP_MEAN_R, STOP_FALL_R = 100, -0.10, 25.0
NEW_YORK = rb.NEW_YORK

NOISE_LOG_PATH = os.path.join(STATE_DIR, "nas100_momentum_log.json")
MAX_LOG_ENTRIES = 600
_lock = threading.Lock()
_LOG_LOCK = threading.Lock()
_history_cache = {}                               # {New York date: history_stats() result}

STATUS = rb.Status(NAME)


# ------------------------------------------------------------------ the rule (pure; checked trade for trade against the research code)

def parse_sessions(candles: list) -> dict:
    """{New York date: {slot: (open, high, low, close, volume)}} of complete cash-session bars, mid = (bid + ask) / 2."""
    out = {}
    for c in candles:
        if not c.get("complete"):
            continue
        ny = rb._parse(c["time"]).astimezone(NEW_YORK)
        minute = ny.hour * 60 + ny.minute
        if not 570 <= minute < 960:
            continue
        mid = tuple((float(c["bid"][k]) + float(c["ask"][k])) / 2 for k in "ohlc")
        out.setdefault(ny.date(), {})[(minute - 570) // 5] = mid + (float(c.get("volume", 0)),)
    return out


def usable(session: dict) -> bool:
    return 0 in session and len(session) >= MIN_SESSION_BARS


def history_stats(sessions: list):
    """From the earlier usable sessions, oldest first: sigma per slot, the last price and the average daily range. None if there are too few."""
    if len(sessions) < LOOKBACK + 1:
        return None
    recent = sessions[-LOOKBACK:]
    sigma = {}
    for k in range(SLOTS):
        moves = [abs(s[k][3] / s[0][0] - 1) for s in recent if k in s]
        if len(moves) >= MIN_OBS:
            sigma[k] = sum(moves) / len(moves)
    ranges = []
    for i in range(len(sessions) - LOOKBACK, len(sessions)):
        s, before = sessions[i], sessions[i - 1]
        prev = before[max(before)][3]
        high, low = max(b[1] for b in s.values()), min(b[2] for b in s.values())
        ranges.append(max(high - low, abs(high - prev), abs(low - prev)))
    last = sessions[-1]
    return {"sigma": sigma, "prev_close": last[max(last)][3], "datr": sum(ranges) / len(ranges)}


def vwap_through(today: dict, k: int) -> float:
    total = weight = 0.0
    for slot in sorted(today):
        if slot > k:
            break
        _, high, low, close, volume = today[slot]
        w = max(volume, 1.0)
        total += (high + low + close) / 3 * w
        weight += w
    return total / weight


def replay(today: dict, hist: dict, upto: int) -> dict:
    """The rule's own position after every decision up to slot `upto`: pos (+1 / -1 / 0), since (the slot at which that position was entered), and the
    last decision's price and the two lines. It knows nothing about stops or fills, which is what makes 'no re-entry after a stop' automatic."""
    top, bottom = max(today[0][0], hist["prev_close"]), min(today[0][0], hist["prev_close"])
    out = {"pos": 0, "since": None, "price": None, "buy_above": None, "sell_below": None}
    for k in MARKS:
        if k > upto:
            break
        if k not in today or k not in hist["sigma"]:
            continue
        price, vwap = today[k][3], vwap_through(today, k)
        hi = max(top * (1 + hist["sigma"][k]), vwap)
        lo = min(bottom * (1 - hist["sigma"][k]), vwap)
        closed = 0
        if out["pos"] == 1 and price < hi:
            out["pos"], out["since"], closed = 0, None, 1
        elif out["pos"] == -1 and price > lo:
            out["pos"], out["since"], closed = 0, None, -1
        if out["pos"] == 0:
            want = 1 if price > hi else (-1 if price < lo else 0)
            if want and want != closed:
                out["pos"], out["since"] = want, k
        out.update(price=price, buy_above=hi, sell_below=lo)
    return out


def mark_end(day, k: int) -> datetime:
    return datetime(day.year, day.month, day.day, 9, 30, tzinfo=NEW_YORK) + timedelta(minutes=5 * (k + 1))


def mark_label(k: int) -> str:
    return f"{(570 + 5 * (k + 1)) // 60:02d}:{(570 + 5 * (k + 1)) % 60:02d}"


def due_mark(now: datetime):
    """The latest decision time that has passed today (New York), or None."""
    ny = now.astimezone(NEW_YORK)
    passed = [k for k in MARKS if mark_end(ny.date(), k) <= ny]
    return passed[-1] if passed else None


def after_exit_time(now: datetime) -> bool:
    ny = now.astimezone(NEW_YORK)
    exit_from = rb.SHORT_DAY_EXIT_FROM if rb.is_short_session(ny) else EXIT_FROM
    return ny.weekday() >= 5 or (ny.hour, ny.minute) >= exit_from


def entry_window_open(now: datetime) -> bool:
    k = due_mark(now)
    return k is not None and not after_exit_time(now) and now - mark_end(now.astimezone(NEW_YORK).date(), k) <= timedelta(minutes=SIGNAL_MAX_AGE_MINUTES)


# ------------------------------------------------------------------ prices (read-only)

def _stamp(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _history(client, day):
    if day in _history_cache:
        return _history_cache[day]
    end = datetime(day.year, day.month, day.day, tzinfo=NEW_YORK)
    start = end - timedelta(days=HISTORY_DAYS)
    candles = []
    while start < end:
        stop = min(start + timedelta(days=CHUNK_DAYS), end)
        candles += client.get_candles(INSTRUMENT, "M5", from_time=_stamp(start), to_time=_stamp(stop), price="BA")
        start = stop
    sessions = parse_sessions(candles)
    hist = history_stats([sessions[d] for d in sorted(sessions) if d < day and usable(sessions[d])])
    if hist is None:
        raise TransientSkip("not enough earlier sessions in the price history")
    _history_cache.clear()
    _history_cache[day] = hist
    return hist


def evaluate(client, now: datetime) -> dict:
    """What the rule says right now. Reads prices only. {"ready": False, "reason": ...} when it cannot say."""
    ny = now.astimezone(NEW_YORK)
    k = due_mark(now)
    if k is None:
        return {"ready": False, "reason": "before the first check of the day (10:00 New York)"}
    hist = _history(client, ny.date())
    opening = datetime(ny.year, ny.month, ny.day, 9, 30, tzinfo=NEW_YORK)
    today = parse_sessions(client.get_candles(INSTRUMENT, "M5", from_time=_stamp(opening), to_time=_stamp(now), price="BA")).get(ny.date(), {})
    if 0 not in today:
        return {"ready": False, "reason": "no 09:30 bar today (market shut or feed late)"}
    if max(today) < k:
        return {"ready": False, "reason": f"waiting for the {mark_label(k)} bar"}
    return {"ready": True, "mark": k, "datr": hist["datr"], **replay(today, hist, k)}


def describe(rule: dict) -> str:
    if not rule.get("ready"):
        return rule.get("reason", "")
    if rule["price"] is None:
        return "no decision possible yet today"
    holding = {1: "the rule is LONG", -1: "the rule is SHORT", 0: "the rule is flat"}[rule["pos"]]
    since = f" since {mark_label(rule['since'])}" if rule["pos"] else ""
    return (f"{mark_label(rule['mark'])} New York: {holding}{since} (price {rule['price']:,.0f}; "
            f"buys above {rule['buy_above']:,.0f}, sells below {rule['sell_below']:,.0f})")


# ------------------------------------------------------------------ log

def load_log() -> list:
    return load_json_resilient(NOISE_LOG_PATH, [])


def _save_log(entries: list) -> None:
    atomic_write_json(NOISE_LOG_PATH, entries[-MAX_LOG_ENTRIES:])
    try:
        from github_state_sync import push_state_to_github
        push_state_to_github(NOISE_LOG_PATH)
    except Exception as e:
        print(f"WARNING: failed to push nas100_momentum_log.json to GitHub: {e}", flush=True)


def record_log(bar: str, result: str, detail: dict = None) -> None:
    with _LOG_LOCK:
        entries = load_log()
        entries.append({"instrument": INSTRUMENT, "bar": bar, "result": result, "at": datetime.now(timezone.utc).isoformat(), **(detail or {})})
        _save_log(entries)


# ------------------------------------------------------------------ orders

def _open_position(client, direction: str, rule: dict, risk_config, account, diag: dict) -> bool:
    """True when the trade was placed; False for a deliberate final skip (reason in diag["skip_reason"]); raises TransientSkip / API errors for retry."""
    meta = fetch_instrument_metadata(client, [INSTRUMENT]).get(INSTRUMENT)
    raw = next((i for i in client.get_instruments([INSTRUMENT]) if i["name"] == INSTRUMENT), None)
    if meta is None or raw is None:
        raise TransientSkip("instrument details unavailable")
    quote = fetch_bid_ask(client, INSTRUMENT)
    if quote is None:
        raise TransientSkip("no live price")
    bid, ask = quote
    fill_price = ask if direction == "LONG" else bid
    sign = 1 if direction == "LONG" else -1
    stop_loss = float(round_price(meta, fill_price - sign * STOP_DATR * rule["datr"]))
    take_profit = float(round_price(meta, fill_price + sign * TARGET_DATR * rule["datr"]))
    entry_price = float(round_price(meta, fill_price))
    if not ((0 < stop_loss < entry_price < take_profit) if direction == "LONG" else (0 < take_profit < entry_price < stop_loss)):
        diag["skip_reason"] = "stop/target not on the right sides of the entry"
        return False
    summary = client.get_account_summary()
    account_currency = summary.get("currency", "USD")
    try:
        conversion_rate = resolve_conversion_rate(meta.quote_currency, account_currency, lambda pair: fetch_mid_price(client, pair))
    except ValueError as e:
        raise TransientSkip(f"conversion rate failed: {e}")
    budget = risk_amount_for_trade(account.equity, risk_config) * RISK_FRACTION
    units = size_units(direction, int(raw.get("tradeUnitsPrecision", 2)), raw.get("minimumTradeSize", "0.01"), raw.get("maximumOrderUnits", "1000"),
                       fill_price, stop_loss, budget, conversion_rate, risk_ceiling=account.equity * risk_config.risk_per_trade_pct / 100.0)
    if units == 0:
        diag["skip_reason"] = "smallest tradeable size exceeds the risk budget"
        return False
    risk_amount = float(abs(Decimal(str(units))) * abs(Decimal(str(fill_price)) - Decimal(str(stop_loss))) * conversion_rate)   # the real risk, so R matches the research
    try:
        validate_trade(ProposedTrade(instrument=INSTRUMENT, direction=direction, risk_amount=risk_amount,
                                     currency_deltas=currency_deltas_for_trade(INSTRUMENT, direction)), account, risk_config)
    except RiskViolation as e:
        from dashboard_state import record_risk_limit_skip
        record_risk_limit_skip(NAME, str(e))
        diag["skip_reason"] = f"risk limit: {e}"
        return False
    line = rule["buy_above"] if direction == "LONG" else rule["sell_below"]
    candidate = {
        "instrument": INSTRUMENT, "direction": direction, "units": units, "entry_price": entry_price,
        "stop_loss": stop_loss, "take_profit": take_profit, "confidence_pct": 0.0,
        "rationale": [f"{NAME} (forward test): at {mark_label(rule['mark'])} New York price {rule['price']:.1f} was {'above' if direction == 'LONG' else 'below'} "
                      f"{line:.1f}; stop 0.5 x average daily range ({rule['datr']:.0f}); exits at a half-hour check when price returns through the line, or at the close"],
        "account_currency": account_currency, "risk_amount": risk_amount,
        "experiment_tag": NOISE_TAG, "parent_trade_id": None, "entry_z": None,
    }
    try:
        with INDEX_ORDER_LOCK:
            if opposite_position_open(client, INSTRUMENT, direction):
                diag["skip_reason"] = "another strategy holds NAS100 the other way (the account nets positions)"
                return False
            result = place_and_record(client, candidate, allow_duplicate=True)
    except Exception as e:
        raise TransientSkip(f"order request failed: {e}")
    if not result["success"]:
        diag["skip_reason"] = f"order not filled: {result.get('reason')}"
        return False
    try:
        send_message(f"\U0001F9ED <b>{NAME} (forward test)</b>: {direction} {INSTRUMENT} -- {units} units @ {entry_price}\n"
                     f"Broke {'above' if direction == 'LONG' else 'below'} {line:,.0f} at {mark_label(rule['mark'])} New York; SL {stop_loss}.")
    except Exception as e:
        print(f"WARNING: {NAME} open notification failed (trade already placed and journaled): {e}", flush=True)
    return True


def _close(client, entry: dict, why: str) -> bool:
    try:
        result = client.close_trade(entry["trade_id"])
    except Exception as e:
        print(f"WARNING: {NAME} close failed ({entry['trade_id']}): {e}", flush=True)
        return False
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
        send_message(f"\U0001F9ED <b>{NAME}</b> closed ({why}): {entry['direction']} {entry['instrument']} -- P&L {pnl:+.2f} {entry.get('account_currency', '')}")
    except Exception as e:
        print(f"WARNING: {NAME} close notification failed: {e}", flush=True)
    return True


# ------------------------------------------------------------------ the scheduled tick

def check_nas100_momentum(client: OandaClient = None, enabled: bool = None, now: datetime = None) -> list:
    if not _lock.acquire(blocking=False):
        return []
    try:
        return _check_unsafe(client, enabled, now)
    except Exception as e:
        print(f"WARNING: {NAME} tick failed: {e}", flush=True)
        STATUS.tick(f"FAILED: {type(e).__name__}: {e}"[:200])
        return []
    finally:
        _lock.release()


def _check_unsafe(client, enabled, now) -> list:
    from dashboard_state import account_state_from_tracked_capital, load_state, risk_config_from_state

    state = load_state()
    if not (enabled if enabled is not None else state.noise_momentum_enabled):
        STATUS.tick("the toggle is OFF: nothing runs")
        return []
    if not is_auto_execute_mode(PhaseState(**state.phase_state)):
        STATUS.tick("autopilot is not active: nothing runs")
        return []
    now = now or datetime.now(timezone.utc)
    journal_open = [e for e in open_entries(load_journal()) if e.get("experiment_tag") == NOISE_TAG]
    if not journal_open and not entry_window_open(now):
        STATUS.tick("between checks (10:00 to 15:30 New York, every half hour): no price requests")
        return []
    client = client or OandaClient()
    if getattr(client, "env", None) != "practice":
        STATUS.tick("this test only runs on a practice account: nothing runs")
        return []
    STATUS.tick("checking")

    # what the broker still holds: a journaled trade that is no longer there was stopped out and is left for the trade monitor to record
    at_broker = {t["id"] for t in client.get_open_trades()}
    held = [e for e in journal_open if e["trade_id"] in at_broker]

    # 1) the end of the day (or a position left over from an earlier day)
    today = now.astimezone(NEW_YORK).date()
    for entry in list(held):
        stale = datetime.fromisoformat(entry["opened_at"][:19]).replace(tzinfo=timezone.utc).astimezone(NEW_YORK).date() < today
        if stale or after_exit_time(now):
            if _close(client, entry, "left over from an earlier day" if stale else "session end"):
                held.remove(entry)
    if after_exit_time(now):
        STATUS.tick("the session is over")
        return []

    rule = evaluate(client, now)
    STATUS.set(INSTRUMENT, {"reason": describe(rule)})
    if not rule["ready"]:
        STATUS.tick("waiting for prices")
        return []

    # 2) exits: the rule is no longer in the trade's direction
    for entry in list(held):
        if rule["pos"] != (1 if entry["direction"] == "LONG" else -1):
            if _close(client, entry, f"price back through the line at {mark_label(rule['mark'])} New York"):
                held.remove(entry)

    # 3) entry: only on the check that created the rule's position, and never late
    if held or not rule["pos"] or rule["since"] != rule["mark"] or not entry_window_open(now):
        STATUS.tick("check finished, nothing to open")
        return []
    bar = f"{today.isoformat()} {mark_label(rule['mark'])}"
    log = load_log()
    if rb.bar_already_handled(log, INSTRUMENT, bar):
        STATUS.tick("check finished, this signal was already handled")
        return []
    direction = "LONG" if rule["pos"] == 1 else "SHORT"
    detail = {"direction": direction, "price": round(rule["price"], 1), "buy_above": round(rule["buy_above"], 1), "sell_below": round(rule["sell_below"], 1),
              "datr": round(rule["datr"], 1)}
    diag = {}
    try:
        ok = _open_position(client, direction, rule, risk_config_from_state(state), account_state_from_tracked_capital(state, load_journal()), diag)
    except Exception as e:
        print(f"WARNING: {NAME} order path failed: {e}", flush=True)
        final = rb.attempts_so_far(log, INSTRUMENT, bar) + 1 >= MAX_OPEN_ATTEMPTS
        record_log(bar, "skipped" if final else "retry", {**detail, "reason": f"{type(e).__name__}: {e}"[:200]})
        STATUS.tick("the order failed, will retry" if not final else "the order failed three times")
        return []
    record_log(bar, "opened" if ok else "skipped", {**detail, **({} if ok else {"reason": diag.get("skip_reason", "unknown")})})
    STATUS.tick("check finished, 1 opened" if ok else f"skipped: {diag.get('skip_reason', 'unknown')}")
    print(f"INFO: {NAME} tick finished -- {int(ok)} opened", flush=True)
    return [INSTRUMENT] if ok else []


# ------------------------------------------------------------------ stats for the Telegram digest

def noise_momentum_stats(entries: list = None, now: datetime = None) -> dict:
    """Closed trades, wins / losses, P&L, mean and total R (realized P&L / the risk at entry), the current fall from the best total, and the stop rule."""
    entries = load_journal() if entries is None else entries
    now = now or datetime.now(timezone.utc)
    mine = [e for e in entries if e.get("experiment_tag") == NOISE_TAG]
    closed = sorted((e for e in mine if e.get("status") in (SUCCESSFUL, FAILED) and e.get("realized_pnl") is not None), key=lambda e: e.get("closed_at") or "")
    rs = [e["realized_pnl"] / e["risk_amount"] for e in closed if e.get("risk_amount")]
    mean_r = sum(rs) / len(rs) if rs else None
    total = best = fall = 0.0
    for r in rs:
        total += r
        best = max(best, total)
        fall = best - total
    stop_rule = None
    if len(rs) >= FIRST_CHECK_TRADES and mean_r < STOP_MEAN_R:
        stop_rule = f"STOP RULE HIT: mean R {mean_r:+.2f} after {len(rs)} trades (limit {STOP_MEAN_R:+.2f})"
    elif fall > STOP_FALL_R:
        stop_rule = f"STOP RULE HIT: {fall:.1f} R below the best total (limit {STOP_FALL_R:.0f} R)"
    return {"closed": len(closed), "wins": sum(1 for e in closed if e["realized_pnl"] > 0), "losses": sum(1 for e in closed if e["realized_pnl"] < 0),
            "pnl": sum(e["realized_pnl"] for e in closed), "mean_r": mean_r, "total_r": total, "fall_r": fall, "stop_rule": stop_rule,
            "currency": next((e.get("account_currency") for e in mine if e.get("account_currency")), ""),
            "open": sum(1 for e in mine if e.get("status") == "OPEN"), "opened_today": sum(1 for e in mine if str(e.get("opened_at", ""))[:10] == now.strftime("%Y-%m-%d"))}
