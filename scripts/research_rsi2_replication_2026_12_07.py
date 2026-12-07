"""
Replication and drift check of the RSI2 'SHIP' cell of research_creator_strategies_2026_12_07 (written after that result was seen, 2026-12-07; fixed before the data below were fetched).
Same rule at daily closes (the original Connors form): close > SMA200 and RSI(2) < 10 -> long at that close; exit at the first later close above SMA5 (at most 10 days); 3 x ATR14 stop. Mirrored short below SMA200 with RSI(2) > 90.
Data: Yahoo daily ^GSPC, ^NDX, ^DJI. Periods: 1990-2008 (Connors' own era), 2009-2015 (after his book, never looked at here), 2016-2026 (compare with the OANDA test).
DRIFT BENCHMARK: indices rise on average, so a long rule earns something for free. Each trade is compared with the mean result of entering on EVERY day of the same year and regime (above / below SMA200), same direction, holding
the same number of days. excess = trade - benchmark.
PASS (replication) = 2009-2015 excess > 0 with one-sided p < 0.05 (clustered by entry date), with longs positive.
Run: venv/Scripts/python.exe scripts/research_rsi2_replication_2026_12_07.py
"""
import json
import math
import os
import sys
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_rsi_breakout_2026_11_24 as RB  # noqa: E402


def fetch(sym):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1=473385600&period2=1798761600&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    d = json.load(urllib.request.urlopen(req, timeout=60))["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    rows = [(datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d"), h, l, c) for t, h, l, c in zip(d["timestamp"], q["high"], q["low"], q["close"]) if None not in (h, l, c)]
    dates, h, l, c = zip(*rows)
    return list(dates), np.array(h), np.array(l), np.array(c)


def trades(sym):
    dates, h, l, c = fetch(sym)
    n = len(c)
    r = RB.rsi_arr(c, 2)
    pc = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    cs = np.cumsum(np.concatenate([[0.0], tr]))
    atr = np.full(n, np.nan)
    atr[13:] = (cs[14:] - cs[:-14]) / 14
    cc = np.cumsum(np.concatenate([[0.0], c]))
    s200, s5 = np.full(n, np.nan), np.full(n, np.nan)
    s200[199:] = (cc[200:] - cc[:-200]) / 200
    s5[4:] = (cc[5:] - cc[:-5]) / 5
    # drift benchmark: (year, regime, holding days) -> mean forward move in units of 3 ATR
    base = defaultdict(list)
    for k in range(200, n - 10):
        for hold in range(1, 11):
            base[(dates[k][:4], c[k] > s200[k], hold)].append((c[k + hold] - c[k]) / (3 * atr[k]))
    base = {key: float(np.mean(v)) for key, v in base.items()}
    out, free = [], 0
    for k in range(200, n - 10):
        if k < free:
            continue
        d = 1 if (c[k] > s200[k] and r[k] < 10) else (-1 if (c[k] < s200[k] and r[k] > 90) else 0)
        if not d:
            continue
        stop = c[k] - d * 3 * atr[k]
        px, j = None, k + 1
        for j in range(k + 1, k + 11):
            if (d == 1 and l[j] <= stop) or (d == -1 and h[j] >= stop):
                px = stop
                break
            if (c[j] - s5[j]) * d > 0:
                break
        if px is None:
            px = c[j]
        R = (px - c[k]) * d / (3 * atr[k])
        bench = d * base[(dates[k][:4], c[k] > s200[k], j - k)]
        out.append({"date": dates[k], "dir": d, "R": R, "x": R - bench, "hold": j - k, "sym": sym})
        free = j
    return out


def stat(rows, key):
    n = len(rows)
    m = float(np.mean([r[key] for r in rows]))
    by = defaultdict(float)
    for r in rows:
        by[r["date"]] += r[key] - m
    return m, math.sqrt(sum(v * v for v in by.values())) / n, n


def main():
    rows = []
    for sym in ("%5EGSPC", "%5ENDX", "%5EDJI"):
        t = trades(sym)
        print(f"   {sym.replace('%5E', '^')}: {len(t)} trades, {t[0]['date']} .. {t[-1]['date']}")
        rows += t
    print("\n   period      |    n  /yr | mean R  (se)   | drift-adjusted excess (se)    p    | long excess (n)  | short excess (n) | mean days held")
    for lab, a, b in (("1990-2008", "1990", "2009"), ("2009-2015", "2009", "2016"), ("2016-2020", "2016", "2021"), ("2021-2026", "2021", "2027")):
        w = [r for r in rows if a <= r["date"] < b]
        m, se, n = stat(w, "R")
        x, xse, _ = stat(w, "x")
        lg, sh = [r for r in w if r["dir"] == 1], [r for r in w if r["dir"] == -1]
        p = 0.5 * math.erfc((x / xse) / math.sqrt(2))
        print(f"   {lab:11s} | {n:4d} {n / (int(b) - int(a)):4.0f} | {m:+.3f} ({se:.3f}) | {x:+.3f} ({xse:.3f})  {p:.4f} | {stat(lg, 'x')[0]:+.3f} ({len(lg)}) | {stat(sh, 'x')[0]:+.3f} ({len(sh)}) | {np.mean([r['hold'] for r in w]):.1f}")


if __name__ == "__main__":
    main()
