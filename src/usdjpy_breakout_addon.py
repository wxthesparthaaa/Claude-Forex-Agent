"""
USD/JPY Breakout (overnight range breakout) -- a small-size FORWARD TEST on the PRACTICE account only. Built 2026-12-20 at the user's request ("yes build it as
practice-only, ON by default").

THE RULE (rule S3 of the 2026-12-20 reel research, scripts/research_italian_founder_2026_12_20.py), USD_JPY, 5-minute bars, mid prices:
  range   = the high and low of the 36 five-minute bars that START between 20:00 and 22:55 New York (03:00-06:00 server time), on Sunday to Thursday evenings
  orders  = from 23:00 New York a BUY STOP at the range high and a SELL STOP at the range low; the first one to fill cancels the other
  stop    = the width of the range (1.0 x width) from the fill price, held at the broker; no profit target in the research
  exit    = 11:00 New York the next day (18:00 server time), at the market; the unfilled orders expire then
About one trade every weekday evening (4.9 a week).

WHAT THE RESEARCH SAID (real bid/ask, after spreads): 2016-2026 +0.088 R per trade (n 2801) and 2006-2015 +0.117 R (n 2560, REPLICATED on an untouched decade under a
pre-registration, scripts/research_usdjpy_breakout_2006_2015_2026_12_20.py): about +0.10 R per trade over roughly 5,360 trades in 21 years, positive in 9 of the 10 years
tested in each decade, still +0.10 with 20% wider spreads. 45% of trades win, one trade's standard deviation is 1.5 R, the worst 150-trade stretch averaged -0.19 R, the
longest losing run was 13 trades and the largest fall 51.8 R. HONEST LIMITS: it is about a third of RSI Open's edge; it is USD/JPY only (the same rule loses on the other
majors and is flat on the yen crosses); the +0.10 R is an average, not a promise for any month.

PRE-REGISTERED FORWARD TEST (written before the first live trade): expected net mean about +0.10 R per trade. An edge that small needs about 900 closed trades (3.5 years)
to be told apart from zero, so a good or bad streak is NOT evidence and size is NOT to be enlarged on it. STOP EARLY (switch it off and re-examine) if, after 150 closed
trades, the mean R is below -0.15 (worse than 99% of 150-trade stretches in 2006-2026), or if the running total of R falls more than 60 R below its highest point (worse than
anything in 2006-2026). What a few weeks CAN show: whether live stop fills match the backtest.

MECHANICS: the job runs every minute at second 10 but makes NO price requests unless it is 23:00-23:10 New York on a trading evening, or it holds orders / a position of its own.
At the first run from 23:00 it reads the evening's bars, places both stop orders with the stop-loss (distance = width, from the real fill) and a take-profit 20 widths away
(the app requires one on every order; the research had none) attached ON FILL, and goes on to journal whichever fills and cancel the other within a minute (the account
nets positions, so a second fill would close the first trade). Sized at 25% of the app's normal risk per trade. Needs the toggle ON, autopilot active and
OANDA_ENV = practice. Journal tag USDJPY_BREAKOUT, own log config/usdjpy_breakout_log.json.

KNOWN DIFFERENCES FROM THE RESEARCH: the other order is cancelled up to a minute after the first one fills (a reversal through the whole range inside that minute would
leave a second position; vanishingly rare overnight); an evening is skipped when another USD_JPY position is open (the account nets), when the range is narrower than 4
spreads (0.3% of evenings), or when the orders cannot be placed within 10 minutes of 23:00; the journal records the fill up to a minute late.
"""
from __future__ import annotations

import os
import threading
from datetime import date, datetime, timedelta, timezone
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
from trade_execution import _verify_protective_orders_attached
from trade_journal import FAILED, JOURNAL_LOCK, SUCCESSFUL, load_journal, open_entries, record_open_trade, save_journal

import rsi_breakout_addon as rb

BREAKOUT_TAG = "USDJPY_BREAKOUT"
NAME = "USD/JPY Breakout"
INSTRUMENT = "USD_JPY"
RANGE_FROM, RANGE_TO = 20 * 60, 23 * 60           # New York minutes: bars starting from 20:00 up to (not including) 23:00
RANGE_BARS, MIN_RANGE_BARS = 36, 29               # the research needs 80% of the 36 bars
LAST_RANGE_BAR = 22 * 60 + 55
PLACE_WINDOW_MINUTES = 10
EXIT_AT = (11, 0)                                 # New York, the morning after
EVENING_WEEKDAYS = (6, 0, 1, 2, 3)                # Sunday .. Thursday evenings (Monday .. Friday server days)
TARGET_WIDTHS = 20.0
MIN_WIDTH_SPREADS = 4.0
RISK_FRACTION = 0.25
MAX_PLACE_ATTEMPTS = 5
FIRST_CHECK_TRADES, STOP_MEAN_R, STOP_FALL_R = 150, -0.15, 60.0
NEW_YORK = rb.NEW_YORK

BREAKOUT_LOG_PATH = os.path.join(STATE_DIR, "usdjpy_breakout_log.json")
MAX_LOG_ENTRIES = 600
_lock = threading.Lock()
_LOG_LOCK = threading.Lock()

STATUS = rb.Status(NAME)


# ------------------------------------------------------------------ the rule (pure; checked against the research code evening for evening)

def range_levels(candles: list, evening: date):
    """High and low of the mid prices of the evening's range bars from bid/ask candles (the research's mid high = (bid high + ask high) / 2), or None when too few bars exist or
    the last one (22:55) is missing: {"high", "low", "bars"}."""
    highs, lows, starts = [], [], set()
    for c in candles:
        if not c.get("complete"):
            continue
        ny = rb._parse(c["time"]).replace(tzinfo=timezone.utc).astimezone(NEW_YORK)
        minute = ny.hour * 60 + ny.minute
        if ny.date() != evening or not RANGE_FROM <= minute < RANGE_TO or minute in starts:
            continue
        starts.add(minute)
        highs.append((float(c["bid"]["h"]) + float(c["ask"]["h"])) / 2)
        lows.append((float(c["bid"]["l"]) + float(c["ask"]["l"])) / 2)
    if len(starts) < MIN_RANGE_BARS or LAST_RANGE_BAR not in starts:
        return None
    return {"high": max(highs), "low": min(lows), "bars": len(starts)}


def exit_time(evening: date) -> datetime:
    """11:00 New York on the day after the evening, as an aware datetime."""
    nxt = evening + timedelta(days=1)
    return datetime(nxt.year, nxt.month, nxt.day, EXIT_AT[0], EXIT_AT[1], tzinfo=NEW_YORK)


def deadline_after(opened_at: datetime) -> datetime:
    """The first 11:00 New York after a trade was opened: when it must be closed."""
    if opened_at.tzinfo is None:
        opened_at = opened_at.replace(tzinfo=timezone.utc)
    ny = opened_at.astimezone(NEW_YORK)
    today_exit = datetime(ny.year, ny.month, ny.day, EXIT_AT[0], EXIT_AT[1], tzinfo=NEW_YORK)
    return today_exit if ny < today_exit else today_exit + timedelta(days=1)


def placing_evening(now: datetime):
    """The New York date of the evening whose orders may be placed right now (23:00 to 23:10 on Sunday to Thursday), else None."""
    ny = now.astimezone(NEW_YORK)
    start = datetime(ny.year, ny.month, ny.day, 23, 0, tzinfo=NEW_YORK)
    if ny.weekday() in EVENING_WEEKDAYS and start <= ny < start + timedelta(minutes=PLACE_WINDOW_MINUTES):
        return ny.date()
    return None


def _utc_text(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000000000Z")


def _stamp(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------ log

def load_log() -> list:
    return load_json_resilient(BREAKOUT_LOG_PATH, [])


def _save_log(entries: list) -> None:
    atomic_write_json(BREAKOUT_LOG_PATH, entries[-MAX_LOG_ENTRIES:])
    try:
        from github_state_sync import push_state_to_github
        push_state_to_github(BREAKOUT_LOG_PATH)
    except Exception as e:
        print(f"WARNING: failed to push usdjpy_breakout_log.json to GitHub: {e}", flush=True)


def record_log(bar: str, result: str, detail: dict = None) -> None:
    with _LOG_LOCK:
        entries = load_log()
        entries.append({"instrument": INSTRUMENT, "bar": bar, "result": result, "at": datetime.now(timezone.utc).isoformat(), **(detail or {})})
        _save_log(entries)


def active_evening(log: list, now: datetime):
    """The newest 'placed' log entry that is not yet 'done' and whose exit time (plus ten minutes) has not passed, else None."""
    done = {e["bar"] for e in log if e["result"] == "done"}
    for e in reversed(log):
        if e["result"] == "placed" and e["bar"] not in done:
            if now < datetime.fromisoformat(e["exit_at"]) + timedelta(minutes=10):
                return e
            return None
    return None


def _filled(log: list, bar: str):
    return next((e for e in log if e["bar"] == bar and e["result"] == "filled"), None)


# ------------------------------------------------------------------ placing the orders

def _order_id(response: dict):
    return (response.get("orderCreateTransaction") or {}).get("id")


def _reject_reason(response: dict) -> str:
    reject = response.get("orderRejectTransaction") or {}
    return reject.get("rejectReason") or reject.get("reason") or f"unrecognized response: {str(response)[:150]}"


def _units_text(units: float, precision: int) -> str:
    return f"{units:.{precision}f}"


def _place_evening(client, evening: date, now: datetime, risk_config, account, diag: dict) -> dict:
    """The log detail of the placed orders, or None for a deliberate final skip (reason in diag["skip_reason"]); raises TransientSkip / API errors for retry."""
    meta = fetch_instrument_metadata(client, [INSTRUMENT]).get(INSTRUMENT)
    raw = next((i for i in client.get_instruments([INSTRUMENT]) if i["name"] == INSTRUMENT), None)
    if meta is None or raw is None:
        raise TransientSkip("instrument details unavailable")
    start = datetime(evening.year, evening.month, evening.day, 20, 0, tzinfo=NEW_YORK)
    end = datetime(evening.year, evening.month, evening.day, 23, 0, tzinfo=NEW_YORK)
    levels = range_levels(client.get_candles(INSTRUMENT, "M5", from_time=_stamp(start), to_time=_stamp(end), price="BA"), evening)
    if levels is None:
        raise TransientSkip("the evening's range bars are not all available yet")
    quote = fetch_bid_ask(client, INSTRUMENT)
    if quote is None:
        raise TransientSkip("no live price")
    bid, ask = quote
    high, low = float(round_price(meta, levels["high"])), float(round_price(meta, levels["low"]))
    width = float(Decimal(str(high)) - Decimal(str(low)))
    if width < MIN_WIDTH_SPREADS * (ask - bid):
        diag["skip_reason"] = f"the range ({width:.3f}) is narrower than {MIN_WIDTH_SPREADS:.0f} spreads"
        return None
    if any(t["instrument"] == INSTRUMENT for t in client.get_open_trades()):
        diag["skip_reason"] = "another USD/JPY position is open (the account nets positions)"
        return None
    summary = client.get_account_summary()
    account_currency = summary.get("currency", "USD")
    try:
        conversion_rate = resolve_conversion_rate(meta.quote_currency, account_currency, lambda pair: fetch_mid_price(client, pair))
    except ValueError as e:
        raise TransientSkip(f"conversion rate failed: {e}")
    budget = risk_amount_for_trade(account.equity, risk_config) * RISK_FRACTION
    precision = int(raw.get("tradeUnitsPrecision", 0))
    sizes = {}
    for direction, level in (("LONG", high), ("SHORT", low)):
        sizes[direction] = size_units(direction, precision, raw.get("minimumTradeSize", "1"), raw.get("maximumOrderUnits", "100000000"), level,
                                      low if direction == "LONG" else high, budget, conversion_rate,
                                      risk_ceiling=account.equity * risk_config.risk_per_trade_pct / 100.0)
        if sizes[direction] == 0:
            diag["skip_reason"] = "smallest tradeable size exceeds the risk budget"
            return None
    risk_amount = float(abs(Decimal(str(sizes["LONG"]))) * Decimal(str(width)) * conversion_rate)    # the real risk of either side: units x width
    for direction in ("LONG", "SHORT"):
        try:
            validate_trade(ProposedTrade(instrument=INSTRUMENT, direction=direction, risk_amount=risk_amount,
                                         currency_deltas=currency_deltas_for_trade(INSTRUMENT, direction)), account, risk_config)
        except RiskViolation as e:
            from dashboard_state import record_risk_limit_skip
            record_risk_limit_skip(NAME, str(e))
            diag["skip_reason"] = f"risk limit: {e}"
            return None

    gtd = _utc_text(exit_time(evening))
    distance = str(round_price(meta, width))
    far = Decimal(str(TARGET_WIDTHS)) * Decimal(str(width))
    buy_response = client.place_stop_entry_order(INSTRUMENT, _units_text(sizes["LONG"], precision), str(round_price(meta, high)), distance,
                                                 str(round_price(meta, Decimal(str(high)) + far)), gtd)
    buy_id = _order_id(buy_response)
    if not buy_id:
        raise TransientSkip(f"the buy order was rejected: {_reject_reason(buy_response)}")
    try:
        sell_response = client.place_stop_entry_order(INSTRUMENT, _units_text(sizes["SHORT"], precision), str(round_price(meta, low)), distance,
                                                      str(round_price(meta, Decimal(str(low)) - far)), gtd)
        sell_id = _order_id(sell_response)
        if not sell_id:
            raise TransientSkip(f"the sell order was rejected: {_reject_reason(sell_response)}")
    except Exception:
        # one side alone must never stand: take the buy order back (unless it has already filled, in which case it is simply the day's trade)
        sell_id = None
        try:
            client.cancel_order(buy_id)
        except Exception:
            pass
        try:
            state = client.get_order(buy_id).get("state")
        except Exception:
            state = None
        if state != "FILLED":
            raise
    return {"high": high, "low": low, "width": width, "units": abs(sizes["LONG"]), "risk_amount": risk_amount, "conversion_rate": float(conversion_rate),
            "account_currency": account_currency, "buy_order": buy_id, "sell_order": sell_id, "exit_at": exit_time(evening).astimezone(timezone.utc).isoformat()}


# ------------------------------------------------------------------ after the orders: fills, the other side, the exit

def _journal_fill(client, trade_id: str, direction: str, detail: dict) -> None:
    trade = client.get_trade(trade_id)
    price = float(trade.get("price"))
    stop = (trade.get("stopLossOrder") or {}).get("price")
    target = (trade.get("takeProfitOrder") or {}).get("price")
    level = detail["high"] if direction == "LONG" else detail["low"]
    sign = 1 if direction == "LONG" else -1
    stop_loss = float(stop) if stop is not None else price - sign * detail["width"]
    take_profit = float(target) if target is not None else price + sign * TARGET_WIDTHS * detail["width"]
    units = abs(float(trade.get("initialUnits", detail["units"])))
    risk_amount = units * abs(price - stop_loss) * detail["conversion_rate"]
    candidate = {
        "instrument": INSTRUMENT, "direction": direction, "units": units if direction == "LONG" else -units, "entry_price": level,
        "stop_loss": stop_loss, "take_profit": take_profit, "confidence_pct": 0.0,
        "rationale": [f"{NAME} (forward test): price broke {'above' if direction == 'LONG' else 'below'} the 20:00-23:00 New York range "
                      f"({detail['low']:.3f} - {detail['high']:.3f}); stop one range width away; out at 11:00 New York"],
        "account_currency": detail["account_currency"], "risk_amount": risk_amount,
        "experiment_tag": BREAKOUT_TAG, "parent_trade_id": None, "entry_z": None,
    }
    record_open_trade(trade_id, candidate, real_entry_price=price)
    _verify_protective_orders_attached(client, trade_id, candidate)
    try:
        send_message(f"\U0001F9ED <b>{NAME} (forward test)</b>: {direction} {INSTRUMENT} -- {units:.0f} units @ {price}\n"
                     f"Broke {'above' if direction == 'LONG' else 'below'} the overnight range ({detail['low']:.3f} - {detail['high']:.3f}); SL {stop_loss}; out 11:00 New York.")
    except Exception as e:
        print(f"WARNING: {NAME} open notification failed (trade already journaled): {e}", flush=True)


def _manage(client, entry: dict, now: datetime) -> None:
    """Journal whichever order filled, cancel the other, and at the exit time cancel anything left and close the position."""
    bar = entry["bar"]
    log = load_log()
    exit_at = datetime.fromisoformat(entry["exit_at"])
    if now >= exit_at:
        for oid in (entry.get("buy_order"), entry.get("sell_order")):
            if oid:
                try:
                    client.cancel_order(oid)
                except Exception:
                    pass                                    # already filled or expired: nothing to take back
        _close_all(client, "11:00 New York")
        record_log(bar, "done")
        return
    if _filled(log, bar):
        return
    pending, filled = [], None
    for direction, oid in (("LONG", entry.get("buy_order")), ("SHORT", entry.get("sell_order"))):
        if not oid:
            continue
        order = client.get_order(oid)
        state = order.get("state")
        if state == "FILLED" and order.get("tradeOpenedID"):
            filled = (direction, order["tradeOpenedID"])
        elif state in ("PENDING", "TRIGGERED"):
            pending.append(oid)
    if filled is None:
        return
    direction, trade_id = filled
    if trade_id not in {e["trade_id"] for e in load_journal()}:
        _journal_fill(client, trade_id, direction, entry)
    for oid in pending:
        client.cancel_order(oid)                            # a failure raises: no 'filled' record, so the next minute tries again
    record_log(bar, "filled", {"direction": direction, "trade_id": trade_id})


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


def _close_all(client, why: str) -> None:
    mine = [e for e in open_entries(load_journal()) if e.get("experiment_tag") == BREAKOUT_TAG]
    if not mine:
        return
    at_broker = {t["id"] for t in client.get_open_trades()}     # a journaled trade no longer there was stopped out: left to the trade monitor
    for entry in mine:
        if entry["trade_id"] in at_broker:
            _close(client, entry, why)


# ------------------------------------------------------------------ the scheduled tick

def check_usdjpy_breakout(client: OandaClient = None, enabled: bool = None, now: datetime = None) -> list:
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
    if not (enabled if enabled is not None else state.usdjpy_breakout_enabled):
        STATUS.tick("the toggle is OFF: nothing runs")
        return []
    if not is_auto_execute_mode(PhaseState(**state.phase_state)):
        STATUS.tick("autopilot is not active: nothing runs")
        return []
    now = now or datetime.now(timezone.utc)
    log = load_log()
    journal_open = [e for e in open_entries(load_journal()) if e.get("experiment_tag") == BREAKOUT_TAG]
    active = active_evening(log, now)
    evening = placing_evening(now)
    bar = evening.isoformat() if evening else None
    placing = evening is not None and not rb.bar_already_handled(log, INSTRUMENT, bar)
    if not (journal_open or active or placing):
        STATUS.tick("waiting for 23:00 New York (Sunday to Thursday): no price requests")
        return []
    client = client or OandaClient()
    if getattr(client, "env", None) != "practice":
        STATUS.tick("this test only runs on a practice account: nothing runs")
        return []
    STATUS.tick("checking")

    # a position left over from an earlier evening (the app was down at 11:00): close it, whatever else happens
    leftovers = [e for e in journal_open if now >= deadline_after(datetime.fromisoformat(e["opened_at"]))]
    if leftovers:
        at_broker = {t["id"] for t in client.get_open_trades()}
        for entry in leftovers:
            if entry["trade_id"] in at_broker:
                _close(client, entry, "left over past 11:00 New York")

    if active:
        _manage(client, active, now)
        STATUS.tick("managing tonight's orders / position")
        return []
    if not placing:
        STATUS.tick("nothing to do")
        return []

    diag = {}
    try:
        detail = _place_evening(client, evening, now, risk_config_from_state(state), account_state_from_tracked_capital(state, load_journal()), diag)
    except Exception as e:
        print(f"WARNING: {NAME} order path failed: {e}", flush=True)
        final = rb.attempts_so_far(log, INSTRUMENT, bar) + 1 >= MAX_PLACE_ATTEMPTS
        record_log(bar, "skipped" if final else "retry", {"reason": f"{type(e).__name__}: {e}"[:200]})
        STATUS.tick("the orders failed, will retry" if not final else "the orders failed repeatedly: this evening is skipped")
        return []
    if detail is None:
        record_log(bar, "skipped", {"reason": diag.get("skip_reason", "unknown")})
        STATUS.tick(f"skipped: {diag.get('skip_reason', 'unknown')}")
        return []
    record_log(bar, "placed", detail)
    STATUS.set(INSTRUMENT, {"reason": f"orders at {detail['high']:.3f} (buy) and {detail['low']:.3f} (sell) until 11:00 New York"})
    STATUS.tick("orders placed")
    print(f"INFO: {NAME} placed the evening's stop orders ({detail['low']} - {detail['high']})", flush=True)
    return [INSTRUMENT]


# ------------------------------------------------------------------ stats for the Telegram digest

def usdjpy_breakout_stats(entries: list = None, now: datetime = None) -> dict:
    """Closed trades, wins / losses, P&L, mean and total R (realized P&L / the risk at entry), the current fall from the best total, and the stop rule."""
    entries = load_journal() if entries is None else entries
    now = now or datetime.now(timezone.utc)
    mine = [e for e in entries if e.get("experiment_tag") == BREAKOUT_TAG]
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
