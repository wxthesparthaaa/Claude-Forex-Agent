"""
Research, 2026-12-10 (user: "review all 3 ideas and test on major pairs and commodities", three screen recordings). PRE-REGISTERED before any number was computed.

THE VIDEOS (rules read from the burned-in captions and the drawn charts)
  A. "THE 3 CANDLE STRATEGY" (fxtradewithpat, gold M5): "at 9:30 I'm watching the first three 5 minute candles; at 9:45 I've got my trading range, mark the highest
     point and lowest point; now I wait for price to break and close outside that range: close above I want buys, close below I want sells. I don't chase the breakout,
     I wait for price to return to a level of supply [the broken edge, drawn as the range box]; that's where I'm looking for my entry. Stop loss above resistance
     [the box top = the other side of the range]; my target: recent price lows."
  B. "10 Years of Trading in 42 Seconds" (fxtradewithpat, forex): "At 9:30 a.m., looking at the 15 minute candle; when it is finished you get the range high and the
     range low. Drop down to the five minute time frame, wait for a candle to break outside of that range high or low and then close. Now we need a place to enter:
     an area of support [the broken range edge, also touched by a trend line]. When the price comes back to that level, enter; it eventually pushes and smashes your
     take profit." Drawn: stop at the range low, target about 1.5-2x the risk.
  C. "First candle rule" (itslegendofscalp, 77.8k likes / 83.6k saves; "made me over $100,000"): the 9:30-9:35 New York 5-minute candle (FCR), its high and low.
     On the 1-minute chart wait for price to break through the level WITH a fair value gap ("not just a wick or a candle closure, you need that gap formation"),
     then for the retest into the gap and "one more confirmation: we need to see a candle engulfing". Stop above the engulfing, "we target a fixed 3:1 RR".
  A and B are the same trade with different targets, and both are video 1's opening-range code (research_gold_orb_ema_2026_12_10.simulate) with the zone set to the
  whole range (Z = 1: limit at the broken edge, stop at the other side) and no EMA filter. The earlier caveman ORB retest test (research_orb_retest_2026_12_10.py,
  indices) was a close relative; it was null.

RULES
  A = simulate(Z=1.0, target LEVEL = nearest previous-day high / low or 3-session swing beyond the range, skipped if under 1R, no EMA). M5 bid / ask 2016-01 on.
  B = simulate(Z=1.0, target 2R, no EMA). M5 bid / ask 2016-01 on.
  C (M1 bid / ask 2019-01 on, 09:00-16:00 New York only; shorts as below, longs mirrored; only the FIRST break of the day in either direction counts):
     FCR = mid high / low of the M1 bars 09:30-09:34 (all 5 present). Break: the first M1 bar j from 09:35 to 10:30 whose mid close is below the FCR low AND forms a
     bearish fair value gap with its neighbours (mid high of bar j+1 below the mid low of bar j-1). Gap = [high j+1, low j-1]. From bar j+2: a mid close above the gap
     top cancels; the first bar whose mid high reaches the gap bottom starts the retest; from then the first bearish engulfing bar e (bar e-1 up, bar e down, e's body
     covers e-1's body; mids) by 12:00 New York -> sell at the next bar's bid open. Stop = the higher ask high of bars e-1 and e. Skipped if risk <= 2 spreads.
     Target 3R. Anything open at 15:55 New York closed at the ask. Stop first if both are touched in a bar; the target can not count inside the entry bar's open gap.
MARKETS: majors EUR_USD, GBP_USD, USD_JPY, AUD_USD, USD_CAD, USD_CHF, NZD_USD; commodities XAU_USD, XAG_USD, XPT_USD, XPD_USD, XCU_USD, WTICO_USD, BCO_USD,
  NATGAS_USD, CORN_USD, WHEAT_USD, SOYBN_USD, SUGAR_USD. Each universe pooled (standard error clustered by date).
FAMILY: 3 ideas x 2 universes = 6 cells, alpha 0.05/6 (z > 2.64). Periods: discovery 2016-20 (C: 2019-20 only), holdout 2021-01..2025-09, fresh 2025-10 on;
  last 12 months (2025-12-10 on) printed. NULL: 10 sign-flip surrogates per instrument at zero spread.
REAL EDGE = holdout gross-null z > 2.64, discovery gross-null > 0, holdout net > 0 also with +20% spread, n >= 100. User's goal bar (holdout net >= +1.0 R, n >= 50).
Per-instrument results printed for reference only (not tested; 57 cells).
DISCLOSURE: 'level of supply' / 'area of support' are read as the broken range edge (that is where both videos draw the entry); B's trend line is not used.
  The 09:30 New York start is an equity-market time; the videos use it on gold and forex, so it is kept.
FIX 2026-12-11 (after the first commodities run, before any open-range-video result): the sign-flip surrogates are now rounded to the instrument's quote
  precision (qflip). Unrounded, floating-point noise made some flat ranges / stops ~1e-15 wide instead of zero, and single null trades scored up to ~1e9 R
  (commodity gross-null columns of +275 / -1.3e9). Real-price results (net, gross, +20% spread) are unaffected; both universes were re-run with the fix.
FIX 2026-12-11: research_gold_orb_ema_2026_12_10.simulate now skips trades whose risk is zero up to floating-point noise (~1e-16 risk had given
  ~1e9 R in zero-spread columns); all runs of this file were redone after it.
Run: venv/Scripts/python.exe scripts/research_open_range_videos_2026_12_10.py majors|commodities <M1 dir> <M5 dir> [more M5 dirs]
"""
import math
import os
import sys
from datetime import datetime, timezone
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_gold_orb_ema_2026_12_10 as O  # noqa: E402
import research_gold_structure_2026_12_10 as G  # noqa: E402

T, TI = G.T, G.TI
UNIVERSES = {"majors": ("EUR_USD", "GBP_USD", "USD_JPY", "AUD_USD", "USD_CAD", "USD_CHF", "NZD_USD"),
             "commodities": ("XAU_USD", "XAG_USD", "XPT_USD", "XPD_USD", "XCU_USD", "WTICO_USD", "BCO_USD", "NATGAS_USD", "CORN_USD", "WHEAT_USD", "SOYBN_USD", "SUGAR_USD")}
PAIRS = UNIVERSES[sys.argv[1]] if len(sys.argv) > 1 and sys.argv[1] in UNIVERSES else UNIVERSES["majors"]
SEEDS, Z_NEEDED = 10, 2.64
PER = T.PER + (("last 12 mo", "2025-12-10", "2026-12-11"),)
WEEKS = {"2016-20": 261, "2021-25": 247, "2025-26": 62, "last 12 mo": 52}
CELLS = ("A 3-candle retest, target recent level", "B 15-min range retest, target 2R", "C first-candle FVG + engulfing, 3R")



def price_decimals(raw):
    """decimal places of the instrument's quotes (smallest d with every sampled bid / ask a whole multiple of 10^-d)."""
    x = np.concatenate([raw["bid_c"][::97], raw["ask_c"][::97]])
    for d in range(8):
        if np.all(np.abs(x * 10 ** d - np.round(x * 10 ** d)) < 1e-6):
            return d
    return 8


def qflip(raw, seed):
    """sign-flip surrogate rounded to the instrument's price precision (added 2026-12-11: unrounded surrogates carry floating-point noise, so a flat
    range or stop could be ~1e-15 wide instead of zero and one trade could score billions of R; seen on the first commodities run, see the docstring)."""
    X = TI.flip(raw, seed)
    d = price_decimals(raw)
    return {k: (np.round(v, d) if k[:4] in ("bid_", "ask_") else v) for k, v in X.items()}


def fcr_short_side(X):
    """per New York day: (time of the first qualifying break, trade or None) for the short side."""
    t = X["t"]
    ny_min, ny_day, _, _ = TI.clock(t)
    mo, mh, ml, mc = ((X["bid_" + k] + X["ask_" + k]) / 2 for k in "ohlc")
    ud, first = np.unique(ny_day, return_index=True)
    ends = np.concatenate([first[1:], [len(t)]])
    out = {}
    for day, s, e in zip(ud.tolist(), first.tolist(), ends.tolist()):
        mins = ny_min[s:e]
        w = np.flatnonzero((mins >= 570) & (mins < 575))
        if len(w) != 5 or (day + 3) % 7 >= 5:
            continue
        a = s + int(w[0])
        lo = ml[a:a + 5].min()
        last = s + int(np.flatnonzero(mins <= 955)[-1])
        j, brk = a + 5, None
        while j + 1 <= last and ny_min[j] <= 630:
            if mc[j] < lo and mh[j + 1] < ml[j - 1]:
                brk = j
                break
            j += 1
        if brk is None:
            continue
        gb, gt = mh[brk + 1], ml[brk - 1]
        trade, touched, k = None, False, brk + 2
        while k + 1 <= last and ny_min[k] <= 720:
            if mc[k] > gt:
                break
            touched = touched or mh[k] >= gb
            if touched and mc[k - 1] > mo[k - 1] and mc[k] < mo[k] and mo[k] >= mc[k - 1] and mc[k] <= mo[k - 1]:
                f = k + 1
                entry = X["bid_o"][f]
                stop = max(X["ask_h"][k - 1], X["ask_h"][k])
                risk = stop - entry
                if risk > 0 and risk > 2 * (X["ask_o"][f] - X["bid_o"][f]):
                    target = entry - 3 * risk
                    m = f
                    while True:
                        if X["ask_h"][m] >= stop:
                            px = max(stop, X["ask_o"][m]) if m > f else max(stop, entry)
                            break
                        if X["ask_l"][m] <= target:
                            px = min(target, X["ask_o"][m]) if m > f else target
                            break
                        if m >= last:
                            px = X["ask_c"][m]
                            break
                        m += 1
                    trade = {"date": datetime.fromtimestamp(int(t[f]), timezone.utc).date().isoformat(), "R": (entry - px) / risk}
                break
            k += 1
        out[day] = (int(t[brk]), trade)
    return out


def fcr(X):
    s, l = fcr_short_side(X), fcr_short_side(G.mirror(X))
    res = []
    for day in set(s) | set(l):
        pick = min((v for v in (s.get(day), l.get(day)) if v is not None), key=lambda v: v[0])
        if pick[1] is not None:
            res.append(pick[1])
    return res


def find(dirs, name):
    return next(os.path.join(x, name) for x in dirs if os.path.exists(os.path.join(x, name)))


def one(args):
    m1_dir, m5_dirs, pair = args
    seed = 3 * len(pair) + PAIRS.index(pair)
    out = {c: {} for c in CELLS}
    for tf, path in (("M5", find(m5_dirs, f"{pair}_M5.npz")), ("M1", os.path.join(m1_dir, f"{pair}_M1.npz"))):
        if not os.path.exists(path):
            print(f"   [{pair}: no {tf} file]", flush=True)
            continue
        raw = TI.load_npz(path)
        makers = [("net", lambda: raw), ("gross", lambda: TI.widen(raw, 0.0)), ("stress", lambda: TI.widen(raw, 1.2))] + \
                 [(f"null{k}", (lambda k=k: qflip(raw, 31 * k + seed + (0 if tf == "M5" else 7)))) for k in range(SEEDS)]
        for key, make in makers:
            X = make()
            if tf == "M5":
                out[CELLS[0]][key] = O.simulate(X, 1.0, "LEVEL", False)
                out[CELLS[1]][key] = O.simulate(X, 1.0, "2R", False)
            else:
                out[CELLS[2]][key] = fcr(X)
            del X
    print(f"   [{pair} done]", flush=True)
    return pair, out


def main(m1_dir, m5_dirs):
    with Pool(min(len(PAIRS), 8, os.cpu_count() or 2)) as pool:
        per = dict(pool.map(one, [(m1_dir, m5_dirs, p) for p in PAIRS]))
    print(f"\n######## {sys.argv[1]}: {', '.join(PAIRS)} ########")
    print("   cell                                      period     |     n | net R (se)      | +20% spr | gross-null      | win | avg win | trades/wk")
    summary = []
    for name in CELLS:
        have = [p for p in PAIRS if per[p][name]]
        res = {k: [r for p in have for r in per[p][name][k]] for k in per[have[0]][name]} if have else {}
        if not res:
            continue
        keep = {}
        for plab, a, b in PER:
            w = {k: [r for r in v if a <= r["date"] < b] for k, v in res.items()}
            m, se, n = T.stats(w["net"])
            nulls = [T.stats(w[f"null{k}"])[0] for k in range(SEEDS)]
            edge = T.stats(w["gross"])[0] - float(np.nanmean(nulls))
            z = edge / math.sqrt(se ** 2 + float(np.nanstd(nulls)) ** 2) if n > 1 else float("nan")
            x = np.array([r["R"] for r in w["net"]])
            keep[plab] = {"n": n, "net": m, "stress": T.stats(w["stress"])[0], "edge": edge, "z": z}
            print(f"   {name if plab == PER[0][0] else '':42s} {plab:10s} | {n:5d} | {m:+.3f} ({se:.3f}) | {keep[plab]['stress']:+.3f} | {edge:+.3f} (z {z:+.1f}) | "
                  f"{100 * np.mean(x > 0) if n else 0:3.0f}% | {x[x > 0].mean() if (x > 0).any() else 0:+.2f} | {n / WEEKS[plab]:5.1f}", flush=True)
        summary.append((name, keep))
    print("\n######## PER INSTRUMENT, net R / n (reference only, not tested) ########")
    for plab, a, b in (PER[1], PER[3]):
        print(f"   -- {plab}")
        for name in CELLS:
            cells = []
            for p in PAIRS:
                m, _, n = T.stats([r for r in per[p][name].get("net", []) if a <= r["date"] < b])
                cells.append(f"{p[:6]} {m:+.2f}/{n}" if n else f"{p[:6]} -/0")
            print(f"   {name[:30]:30s} " + "  ".join(cells))
    print(f"\n######## VERDICT ({sys.argv[1]}; family K=6 across both universes) ########")
    real = [n for n, k in summary if k["2021-25"]["z"] > Z_NEEDED and k["2016-20"]["edge"] > 0 and k["2021-25"]["net"] > 0 and k["2021-25"]["stress"] > 0 and k["2021-25"]["n"] >= 100]
    goal = [n for n, k in summary if k["2021-25"]["net"] >= 1.0 and k["2021-25"]["n"] >= 50]
    print(f"   REAL EDGE cells: {real or 'NONE'}")
    print(f"   cells with holdout net R >= +1.0 (n>=50): {goal or 'NONE'}")
    for name, k in summary:
        print(f"   {name}: 2016-20 {k['2016-20']['net']:+.3f} | 2021-25 {k['2021-25']['net']:+.3f} (z {k['2021-25']['z']:+.1f}) | since 2025-10 {k['2025-26']['net']:+.3f} | last 12 mo {k['last 12 mo']['net']:+.3f} (n {k['last 12 mo']['n']})")


if __name__ == "__main__":
    main(sys.argv[2], sys.argv[3:])
