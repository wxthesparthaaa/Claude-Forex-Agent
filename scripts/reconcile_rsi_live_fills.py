"""
Live fills vs research, for the two RSI add-ons (user request 2026-12-05). READ-ONLY: GET requests only (candles, transactions) plus the state-sync files read with git; places and changes nothing.

For every journaled RSI_BREAKOUT / RSI_OPEN trade:
  LIVE     = the broker's own opening and closing ORDER_FILL transactions (price, time, reason, half-spread cost, financing).
  RESEARCH = what the engine v2 rules would have done on the SAME signal bar (taken from the add-on's log): entry at the NEXT 5-minute bar's open at the ask (long) / bid (short);
             stop 1.5 x ATR14 (the ATR in the log) from that entry, filled at the stop or the bar open if it gapped; exit when RSI(14) closes back through 50, filled at the next
             bar's open; otherwise the close of the session's last bar (15:55 New York bar; the 12:55 one on short days).
Both are expressed in R with the SAME denominator (1.5 x ATR14), so   research R - live R = entry slippage + exit slippage   (positive = live did worse).
Run: python scripts/reconcile_rsi_live_fills.py   (needs OANDA_ACCESS_TOKEN / OANDA_ACCOUNT_ID / OANDA_ENV, read from the environment or .env; uses origin/state-sync)
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))

env_path = os.path.join(ROOT, ".env")
if os.path.exists(env_path):
    for line in open(env_path, encoding="utf-8"):
        line = line.strip()
        if line.startswith(("OANDA_ACCESS_TOKEN=", "OANDA_ACCOUNT_ID=", "OANDA_ENV=")):
            k, v = line.split("=", 1)
            os.environ.setdefault(k, v.strip().strip('"').strip("'"))

import rsi_breakout_addon as rb  # noqa: E402
from oanda_client import OandaClient  # noqa: E402

TAGS = {"RSI_BREAKOUT": "config/rsi_breakout_log.json", "RSI_OPEN": "config/rsi_open_log.json"}
FMT = "%Y-%m-%dT%H:%M:%SZ"


def state_file(path):
    return json.loads(subprocess.run(["git", "show", "origin/state-sync:" + path], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8"))


def utc(s):
    s = s.replace("Z", "+00:00")
    if "." in s:                                         # OANDA gives nanoseconds
        head, tail = s.split(".", 1)
        tz = tail[tail.index("+"):] if "+" in tail else "+00:00"
        s = head + tz
    d = datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def bars_for(client, instrument, start, end):
    c = client.get_candles(instrument, "M5", from_time=start.strftime(FMT), to_time=min(end, datetime.now(timezone.utc)).strftime(FMT), price="MBA")
    return [dict(t=utc(x["time"]), **{f"{s}_{k}": float(x[n][k]) for s, n in (("mid", "mid"), ("bid", "bid"), ("ask", "ask")) for k in "ohlc"}) for x in c if x.get("complete")]


def research_trade(bars, signal_start, direction, atr):
    d = 1 if direction == "LONG" else -1
    idx = {b["t"]: i for i, b in enumerate(bars)}
    m = idx.get(signal_start)
    if m is None or m + 1 >= len(bars):
        return None
    rsi = rb.rsi_series([b["mid_c"] for b in bars])
    e = m + 1
    entry = bars[e]["ask_o"] if d == 1 else bars[e]["bid_o"]
    dist = rb.STOP_ATR * atr
    stop = entry - d * dist
    day = signal_start.astimezone(rb.NEW_YORK).date()
    last_hm = (12, 55) if rb.is_short_session(signal_start.astimezone(rb.NEW_YORK)) else (15, 55)
    q = e
    while q < len(bars):
        b = bars[q]
        ny = b["t"].astimezone(rb.NEW_YORK)
        if d == 1 and b["bid_l"] <= stop:
            return dict(entry=entry, exit=min(stop, b["bid_o"]), why="stop", exit_t=b["t"], spread=bars[e]["ask_o"] - bars[e]["bid_o"], dist=dist, signal_close=bars[m]["mid_c"])
        if d == -1 and b["ask_h"] >= stop:
            return dict(entry=entry, exit=max(stop, b["ask_o"]), why="stop", exit_t=b["t"], spread=bars[e]["ask_o"] - bars[e]["bid_o"], dist=dist, signal_close=bars[m]["mid_c"])
        end_of_session = ny.date() != day or (ny.hour, ny.minute) >= last_hm
        if rb.should_exit(direction, rsi[q]) and q + 1 < len(bars) and not end_of_session:
            n = bars[q + 1]
            return dict(entry=entry, exit=n["bid_o"] if d == 1 else n["ask_o"], why="rsi", exit_t=n["t"], spread=bars[e]["ask_o"] - bars[e]["bid_o"], dist=dist, signal_close=bars[m]["mid_c"])
        if end_of_session:
            return dict(entry=entry, exit=b["bid_c"] if d == 1 else b["ask_c"], why="session", exit_t=b["t"], spread=bars[e]["ask_o"] - bars[e]["bid_o"], dist=dist, signal_close=bars[m]["mid_c"])
        q += 1
    return None


def main():
    client = OandaClient()
    journal = state_file("config/trade_journal.json")
    logs = {tag: state_file(p) for tag, p in TAGS.items()}
    trades = sorted((e for e in journal if e.get("experiment_tag") in TAGS), key=lambda e: e["opened_at"])
    if not trades:
        print("no RSI add-on trades yet")
        return
    first = min(int(t["trade_id"]) for t in trades)
    txns, lo = [], first - 5
    last_id = int(client._request("GET", f"/v3/accounts/{client.account_id}/summary")["lastTransactionID"])
    while lo <= last_id:
        hi = min(lo + 499, last_id)
        txns += client._request("GET", f"/v3/accounts/{client.account_id}/transactions/idrange", params={"from": str(lo), "to": str(hi), "type": "ORDER_FILL"}).get("transactions", [])
        lo = hi + 1
    opens = {t["tradeOpened"]["tradeID"]: t for t in txns if t.get("tradeOpened")}
    closes = {c["tradeID"]: t for t in txns for c in (t.get("tradesClosed") or [])}

    rows = []
    print(f"{'test':8s} {'index':6s} {'dir':5s} {'signal bar (UTC)':16s} {'delay':>5s} | {'research entry':>14s} {'live entry':>10s} {'slip R':>6s} | {'research exit':>13s} {'live exit':>9s} {'slip R':>6s} | {'research':>8s} {'live':>6s} | exits research / live")
    for t in trades:
        tag, ins, tid = t["experiment_tag"], t["instrument"], str(t["trade_id"])
        opened = utc(t["opened_at"])
        cand = [l for l in logs[tag] if l["instrument"] == ins and l["result"] == "opened" and abs((utc(l["at"]) - opened).total_seconds()) < 120]
        if not cand or tid not in opens or tid not in closes:
            print(f"{tag[4:]:8s} {ins[:6]:6s} not reconciled (log match {bool(cand)}, open fill {tid in opens}, close fill {tid in closes})")
            continue
        lg = cand[0]
        start = utc(lg["bar"] + ":00Z")
        bars = bars_for(client, ins, start - timedelta(days=3), start + timedelta(days=1))
        r = research_trade(bars, start, t["direction"], lg["atr"])
        if r is None:
            print(f"{tag[4:]:8s} {ins[:6]:6s} not reconciled (no research path)")
            continue
        d = 1 if t["direction"] == "LONG" else -1
        o, c = opens[tid], closes[tid]
        lo_px, lc_px = float(o["price"]), float(c["price"])
        delay = (utc(o["time"]) - (start + timedelta(minutes=5))).total_seconds()
        entry_slip = (lo_px - r["entry"]) * d / r["dist"]
        exit_slip = (r["exit"] - lc_px) * d / r["dist"]
        res_R = (r["exit"] - r["entry"]) * d / r["dist"]
        live_R = (lc_px - lo_px) * d / r["dist"]
        fp = o.get("fullPrice") or {}
        live_spread = (float(fp["asks"][0]["price"]) - float(fp["bids"][0]["price"])) if fp else None
        reason = {"STOP_LOSS_ORDER": "stop", "TAKE_PROFIT_ORDER": "target"}.get(c.get("reason"), "bot close")
        fin = sum(float(x.get("financing", 0) or 0) for x in (c.get("tradesClosed") or []) if x["tradeID"] == tid)
        pnl = sum(float(x.get("realizedPL", 0)) for x in (c.get("tradesClosed") or []) if x["tradeID"] == tid)
        rows.append(dict(tag=tag, ins=ins, entry_slip=entry_slip, exit_slip=exit_slip, res=res_R, live=live_R, delay=delay, fin=fin, pnl=pnl, why=r["why"], reason=reason,
                         spread_res=r["spread"] / r["dist"], spread_live=None if live_spread is None else live_spread / r["dist"], hold_gap=(utc(c["time"]) - r["exit_t"]).total_seconds()))
        print(f"{tag[4:]:8s} {ins[:6]:6s} {t['direction']:5s} {lg['bar'][5:]:16s} {delay:4.0f}s | {r['entry']:14.1f} {lo_px:10.1f} {entry_slip:+6.2f} | {r['exit']:13.1f} {lc_px:9.1f} {exit_slip:+6.2f} | {res_R:+8.2f} {live_R:+6.2f} | {r['why']} {r['exit_t'].strftime('%H:%M')} / {reason} {utc(c['time']).strftime('%H:%M')}")

    print("\nSUMMARY (slip: positive = the live fill was WORSE than the research assumption)")
    for tag in list(TAGS) + [None]:
        s = [x for x in rows if tag is None or x["tag"] == tag]
        if not s:
            continue
        n = len(s)
        avg = lambda k: sum(x[k] for x in s) / n
        sp = [x for x in s if x["spread_live"] is not None]
        print(f"  {(tag or 'BOTH'):13s} n {n:2d} | research total {sum(x['res'] for x in s):+6.2f} R, live total {sum(x['live'] for x in s):+6.2f} R | mean entry slip {avg('entry_slip'):+.3f} R, exit slip {avg('exit_slip'):+.3f} R | "
              f"mean order delay {avg('delay'):.0f}s | spread at entry, live {sum(x['spread_live'] for x in sp) / max(len(sp), 1):.3f} R vs candle {avg('spread_res'):.3f} R | financing {sum(x['fin'] for x in s):+.2f} | broker P&L {sum(x['pnl'] for x in s):+.2f} | "
              f"same exit type {sum(1 for x in s if (x['why'] == 'stop') == (x['reason'] == 'stop'))}/{n}")


if __name__ == "__main__":
    main()
