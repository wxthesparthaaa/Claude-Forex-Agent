"""
POST-HOC checks of research_noise_area_momentum_2026_12_07 (written AFTER its result was seen, 2026-12-07). Nothing here can create a pass; it can only break one.
  1. An independent second implementation of the FINAL rule (written from the paper's text, bar loop over raw prices) must give the same trades.
  2. Neighbouring settings (lookback 7..30 days, decisions every 15 / 30 / 60 minutes, no gap adjustment, no VWAP): an edge that exists only at the paper's values would be suspect.
  3. Concentration (result without the best days), drawdown, worst day, half-day / bad-price check.
Run: venv/Scripts/python.exe scripts/research_noise_area_checks_2026_12_07.py <index M5 dir>
"""
import math
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_noise_area_momentum_2026_12_07 as NA  # noqa: E402
import research_trader_interviews_2026_12_07 as TI  # noqa: E402


def independent(raw, lookback=14, every=30, gap=True, use_vwap=True):
    """second implementation: plain dictionaries per session, no shared code. Returns {date: bp}, list of trades."""
    ny = ZoneInfo("America/New_York")
    days = {}
    t = raw["t"].tolist()
    cols = {k: raw[k].tolist() for k in ("bid_o", "ask_o", "bid_h", "ask_h", "bid_l", "ask_l", "bid_c", "ask_c", "vol")}
    cache = {}
    for i, ts in enumerate(t):
        h = ts // 3600
        if h not in cache:
            cache[h] = int(datetime.fromtimestamp(h * 3600, ny).utcoffset().total_seconds())
        loc = ts + cache[h]
        minute = (loc % 86400) // 60
        if 570 <= minute < 960:
            days.setdefault(loc // 86400, []).append((minute, i))
    keys = [k for k in sorted(days) if days[k][0][0] == 570 and len(days[k]) >= 36]
    mid = lambda i, x: (cols["bid_" + x][i] + cols["ask_" + x][i]) / 2
    out, trades, hist, prev_close = {}, [], [], None
    for n, key in enumerate(keys):
        bars = days[key]
        open_ = mid(bars[0][1], "o")
        moves = {m: abs(mid(i, "c") / open_ - 1) for m, i in bars}
        date = datetime.utcfromtimestamp(key * 86400).date().isoformat()
        if n >= 15:
            pos, entry, pv, vv, total = 0, None, 0.0, 0.0, 0.0
            pending = None                                        # (action) decided at the previous bar's close
            for j, (m, i) in enumerate(bars):
                if pending:
                    for act in pending:
                        if act == "close":
                            px = cols["bid_o"][i] if pos == 1 else cols["ask_o"][i]
                            r = (px - entry) * pos / open_ * 1e4
                            total += r
                            trades.append((date, pos, r))
                            pos = 0
                        else:
                            pos = act
                            entry = cols["ask_o"][i] if pos == 1 else cols["bid_o"][i]
                    pending = None
                w = max(cols["vol"][i], 1.0)
                pv += (mid(i, "h") + mid(i, "l") + mid(i, "c")) / 3 * w
                vv += w
                end_minute = m + 5
                if end_minute < 600 or end_minute > 930 or (end_minute - 600) % every or j == len(bars) - 1:
                    continue
                past = [h[m] for h in hist[-lookback:] if m in h]
                if len(past) < max(5, int(0.7 * lookback)):
                    continue
                s = sum(past) / len(past)
                base_hi = max(open_, prev_close) if gap else open_
                base_lo = min(open_, prev_close) if gap else open_
                ub, lb = base_hi * (1 + s), base_lo * (1 - s)
                vwap = pv / vv
                up = max(ub, vwap) if use_vwap else ub
                dn = min(lb, vwap) if use_vwap else lb
                price = mid(i, "c")
                acts, state, closed = [], pos, 0
                if (state == 1 and price < up) or (state == -1 and price > dn):
                    acts.append("close")
                    closed, state = state, 0
                if state == 0:
                    want = 1 if price > up else (-1 if price < dn else 0)
                    if want and want != closed:
                        acts.append(want)
                pending = acts or None
            if pos:
                i = bars[-1][1]
                px = cols["bid_c"][i] if pos == 1 else cols["ask_c"][i]
                r = (px - entry) * pos / open_ * 1e4
                total += r
                trades.append((date, pos, r))
            out[date] = total
        hist.append(moves)
        prev_close = mid(bars[-1][1], "c")
    return out, trades


def line(label, d):
    v = np.array([d[k] for k in sorted(d)])
    parts = []
    for lab, a, b in (("all", "2016", "2027"), ("2016-20", "2016", "2021"), ("2021-24", "2021", "2025"), ("2025-26", "2025", "2027")):
        x = np.array([d[k] for k in d if a <= k < b])
        parts.append(f"{lab} {x.mean():+5.2f} (t {x.mean() / x.std(ddof=1) * math.sqrt(len(x)):+5.2f})")
    print(f"   {label:34s} " + " | ".join(parts) + f" | Sharpe {v.mean() / v.std(ddof=1) * math.sqrt(252):+.2f}")


def main(us_dir):
    for name in ("NAS100_USD", "SPX500_USD"):
        raw = TI.load_npz(os.path.join(us_dir, f"{name}_M5.npz"))
        A = NA.sessions(raw)
        X = NA.derived(A)
        first = NA.run(A, X)
        a = {d: float(v) for d, v in zip(A["date"][15:], NA.daily(A, first))}
        b, tb = independent(raw)
        common = sorted(set(a) & set(b))
        diff = np.array([a[k] - b[k] for k in common])
        print(f"\n######## {name} ########")
        print(f"1. independent implementation: {len(first)} vs {len(tb)} trades; {len(common)} common days; days differing by more than 0.01 bp: {int((np.abs(diff) > 0.01).sum())}; mean difference {diff.mean():+.4f} bp")
        print("2. neighbouring settings, net bp per day:")
        for label, kw in (("PAPER (14 d, 30 min)", {}), ("lookback 7 days", {"lookback": 7}), ("lookback 10 days", {"lookback": 10}), ("lookback 20 days", {"lookback": 20}), ("lookback 30 days", {"lookback": 30}),
                          ("decide every 15 minutes", {"every": 15}), ("decide every 60 minutes", {"every": 60}), ("no gap adjustment", {"gap": False}), ("no VWAP in entry/exit", {"use_vwap": False})):
            d, _ = independent(raw, **kw)
            line(label, d)
        v = np.array([b[k] for k in sorted(b)])
        order = np.argsort(v)[::-1]
        print("3. concentration and risk (paper settings, net):")
        for n in (5, 10, 25, 50):
            rest = np.delete(v, order[:n])
            print(f"   without the best {n:2d} days: {rest.mean():+.2f} bp/day (total {rest.sum() / 100:+.1f}% vs {v.sum() / 100:+.1f}%)")
        eq = np.cumsum(v) / 100
        dd = np.maximum.accumulate(eq) - eq
        peak, longest, cur = -1e9, 0, 0
        for x in eq:
            if x > peak:
                peak, cur = x, 0
            else:
                cur += 1
                longest = max(longest, cur)
        print(f"   total {eq[-1]:+.1f}% of notional over {len(v)} days; max drawdown {dd.max():.1f}%; longest time under water {longest} trading days; worst day {v.min() / 100:+.2f}%, best day {v.max() / 100:+.2f}%")
        r = np.array([x[2] for x in tb])
        print(f"   worst single trade {r.min() / 100:+.2f}%, 1st percentile {np.percentile(r, 1) / 100:+.2f}%, median {np.median(r):+.1f} bp, 99th percentile {np.percentile(r, 99) / 100:+.2f}%")
        if name == "NAS100_USD":
            print("4. sample trades (last 6): " + "; ".join(f"{d} {'long' if s == 1 else 'short'} {x:+.0f} bp" for d, s, x in tb[-6:]))


if __name__ == "__main__":
    main(sys.argv[1])
