"""
Python reference for mt5/Channel_Breakout_EA.mq5 (2026-12-06).
Runs the research engine's channel BREAKOUT (4-hour channel, 15-minute entries, retracement = back at least halfway (set RETEST_MODE=touch for "touches the line"), two-part exit, engine v2 rules) on
real OANDA bid/ask candles for one pair and a date window, and optionally compares the trades with the Expert Advisor's CSV
(Common\\Files\\chan_ea_trades_<SYMBOL>_53001.csv: open time, close time, symbol, direction, R, profit; times in the MT5 SERVER clock = New York + 7 hours).
Usage: python scripts/mt5_channel_reference.py <dir with <PAIR>_M15.npz> <PAIR e.g. EUR_USD> <from YYYY-MM-DD> <to YYYY-MM-DD> [path to the EA's CSV]
The window is on the entry date (UTC); the data files need about 30 days of history before the first date for the channel to form.
"""
import csv
import os
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import research_channel_breakout_v2_2026_11_27 as V2  # noqa: E402

PC = V2.PC
V = PC.V
NY = ZoneInfo("America/New_York")


MODE = os.environ.get("RETEST_MODE", "rebound")          # "rebound" = at least halfway back (default), "touch" = a candle touches the broken line (match InpRetraceMode in the EA)


def reference_trades(dirpath, pair, d0, d1):
    raw = V.load(dirpath, pair, "M15")
    S = V2.find_events(raw, 14400, 900, retest_mode=MODE, close_tol=0.1)
    t = S["t"]
    out, free = [], -1
    for ev in S["events2"]:
        p = V2.plan_and_sim(S, S["raw"], ev, 0)
        if p is None or p["e"] <= free:
            continue
        free = p["x2"]
        entry = datetime.fromtimestamp(int(t[p["e"]]), timezone.utc)
        if not (d0 <= entry.strftime("%Y-%m-%d") < d1):
            continue
        out.append(dict(entry=entry, exit=datetime.fromtimestamp(int(t[p["x2"]]), timezone.utc), dir=ev["dir"], R=float(p["R"]), how=p["how"], tp1=p["x1"] is not None,
                        risk=float(p["risk"]), rr=float(p["rr"])))
    return out, len(S["events2"])


def mt5_trades(path, d0, d1):
    rows = []
    for r in csv.reader(open(path, encoding="utf-8")):
        srv = datetime.strptime(r[0], "%Y.%m.%d %H:%M")
        entry = (srv - timedelta(hours=7)).replace(tzinfo=NY).astimezone(timezone.utc)      # server clock = New York + 7 hours
        if d0 <= entry.strftime("%Y-%m-%d") < d1:
            rows.append(dict(entry=entry, dir=1 if r[3] == "LONG" else -1, R=float(r[4])))
    return rows


def main():
    dirpath, pair, d0, d1 = sys.argv[1:5]
    ref, nev = reference_trades(dirpath, pair, d0, d1)
    R = np.array([x["R"] for x in ref]) if ref else np.array([])
    print(f"{pair} {d0}..{d1}: Python engine {len(ref)} trades ({nev} events found over the whole file)" + (f" | mean R {R.mean():+.3f}, win rate {np.mean(R > 0):.0%}, TP1 reached {np.mean([x['tp1'] for x in ref]):.0%}, ends {dict((k, sum(1 for x in ref if x['how'] == k)) for k in ('stop', 'target', 'breakeven', 'time'))}" if ref else ""))
    if len(sys.argv) > 5:
        mt = mt5_trades(sys.argv[5], d0, d1)
        M = np.array([x["R"] for x in mt]) if mt else np.array([])
        print(f"MT5 EA: {len(mt)} trades" + (f" | mean R {M.mean():+.3f}, win rate {np.mean(M > 0):.0%}" if mt else ""))
        used, pairs = set(), []
        for g in ref:
            best = None
            for j, m in enumerate(mt):
                if j in used or m["dir"] != g["dir"]:
                    continue
                dt = abs((m["entry"] - g["entry"]).total_seconds())
                if dt <= 20 * 60 and (best is None or dt < best[1]):
                    best = (j, dt)
            if best:
                used.add(best[0])
                pairs.append((g, mt[best[0]]))
        print(f"matched on direction and entry time (within 20 minutes): {len(pairs)} of {len(ref)} Python / {len(mt)} MT5")
        if len(pairs) > 2:
            a = np.array([g["R"] for g, m in pairs]); b = np.array([m["R"] for g, m in pairs])
            print(f"on the matched trades: mean R Python {a.mean():+.3f} vs MT5 {b.mean():+.3f}; correlation {np.corrcoef(a, b)[0, 1]:.2f}; same sign {np.mean(np.sign(a) == np.sign(b)):.0%}")
        for g in [g for g in ref if not any(g is x[0] for x in pairs)][:10]:
            print("   Python only:", g["entry"].strftime("%Y-%m-%d %H:%M UTC"), "LONG" if g["dir"] > 0 else "SHORT", f"R {g['R']:+.2f}", g["how"])
        for j, m in enumerate(mt):
            if j not in used and j < 400:
                pass
        print("   MT5 only:", len([1 for j in range(len(mt)) if j not in used]), "trades" + (": first few " + ", ".join(f"{mt[j]['entry']:%m-%d %H:%M} {'L' if mt[j]['dir'] > 0 else 'S'} {mt[j]['R']:+.2f}" for j in [j for j in range(len(mt)) if j not in used][:6]) if len(mt) > len(used) else ""))


if __name__ == "__main__":
    main()
