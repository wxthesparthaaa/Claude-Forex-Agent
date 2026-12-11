"""
Research, 2026-12-10 (user: "what if its thru the major trading pairs", after the three gold video ideas of 2026-12-10 were null on gold).
PRE-REGISTERED before any number was computed. The rules are copied unchanged from the gold scripts; only the market changes.

MARKETS: the 7 USD majors EUR_USD, GBP_USD, USD_JPY, AUD_USD, USD_CAD, USD_CHF, NZD_USD; OANDA M5 real bid / ask 2016-01..2026-12-10.
IDEAS (12 cells):
  ORB    = 09:30 New York 15-minute opening range + EMA(200) + flip-zone limit entry (research_gold_orb_ema_2026_12_10.simulate): zone 0.25 / 0.5 x target LEVEL / 2R.
  SWEEP  = swing-high liquidity sweep, direction frame -> entry frame (research_gold_sweep_v2_2026_12_10.sweep2): H1>M5 / H4>M15 x target PULLBACK / 2R.
  BOUNCE = H4 structure + H1 descending trend-line touch-and-reject (research_gold_structure_2026_12_10.bounce): with / without the H4 filter x target TL / 2R.
  Shorts and longs as in the gold scripts (ORB both ways; SWEEP and BOUNCE also on the price-negated series).
TEST: per cell, trades of all 7 pairs pooled (standard error clustered by date). FAMILY K = 12, alpha 0.05/12 (z > 2.88).
Periods: discovery 2016-20, holdout 2021-01..2025-09, fresh 2025-10 on; last 12 months (2025-12-10 on) printed.
NULL: 10 sign-flip surrogates per pair at zero spread. REAL EDGE = holdout gross-null z > 2.88, discovery gross-null > 0, holdout net > 0 also with +20% spread, n >= 100.
User's goal bar (holdout net mean R >= +1.0, n >= 50) printed. Per-pair holdout and last-12-month net R printed for reference only (not tested; 84 cells).
ADDED 2026-12-10 before any result of either run (user: "test on major pairs and commodities"): the same 12 cells run separately on 12 OANDA commodities
  XAU_USD, XAG_USD, XPT_USD, XPD_USD, XCU_USD, WTICO_USD, BCO_USD, NATGAS_USD, CORN_USD, WHEAT_USD, SOYBN_USD, SUGAR_USD (pooled the same way, its own K = 12).
  Gold is in this pool although the three ideas were already null on gold alone.
DISCLOSURE: the 09:30 New York start is an equity-market time; it is kept because the video's rule uses it, not because it is a natural FX session open.
FIX 2026-12-11 (after the first commodities run, before any open-range-video result): the sign-flip surrogates are now rounded to the instrument's quote
  precision (qflip). Unrounded, floating-point noise made some flat ranges / stops ~1e-15 wide instead of zero, and single null trades scored up to ~1e9 R
  (commodity gross-null columns of +275 / -1.3e9). Real-price results (net, gross, +20% spread) are unaffected; both universes were re-run with the fix.
FIX 2026-12-11: research_gold_orb_ema_2026_12_10.simulate now skips trades whose risk is zero up to floating-point noise (~1e-16 risk had given
  ~1e9 R in zero-spread columns); all runs of this file were redone after it.
Run: venv/Scripts/python.exe scripts/research_video_ideas_fx_majors_2026_12_10.py majors|commodities <dir with <PAIR>_M5.npz> [more dirs]
"""
import math
import os
import sys
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_gold_orb_ema_2026_12_10 as O  # noqa: E402
import research_gold_structure_2026_12_10 as G  # noqa: E402
import research_gold_sweep_v2_2026_12_10 as S  # noqa: E402

T, TI = G.T, G.TI
UNIVERSES = {"majors": ("EUR_USD", "GBP_USD", "USD_JPY", "AUD_USD", "USD_CAD", "USD_CHF", "NZD_USD"),
             "commodities": ("XAU_USD", "XAG_USD", "XPT_USD", "XPD_USD", "XCU_USD", "WTICO_USD", "BCO_USD", "NATGAS_USD", "CORN_USD", "WHEAT_USD", "SOYBN_USD", "SUGAR_USD")}
PAIRS = UNIVERSES[sys.argv[1]] if len(sys.argv) > 1 and sys.argv[1] in UNIVERSES else UNIVERSES["majors"]
SEEDS, Z_NEEDED = 10, 2.88
PER = T.PER + (("last 12 mo", "2025-12-10", "2026-12-11"),)
WEEKS = {"2016-20": 261, "2021-25": 247, "2025-26": 62, "last 12 mo": 52}

CELLS = [(f"ORB zone {z} {t}", "orb", z, t) for z in (0.25, 0.5) for t in ("LEVEL", "2R")] + \
        [(f"SWEEP {lab} {t}", "sweep", (h, l), t) for lab, h, l in (("H1>M5", 3600, 300), ("H4>M15", 14400, 900)) for t in ("PULLBACK", "2R")] + \
        [(f"BOUNCE {'H4 filter' if f else 'no filter'} {t}", "bounce", f, t) for f in (True, False) for t in ("TL", "2R")]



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


def run_cell(X, kind, p, t):
    if kind == "orb":
        return O.simulate(X, p, t, True)
    if kind == "sweep":
        return S.sweep2(X, p[0], p[1], t) + S.sweep2(G.mirror(X), p[0], p[1], t)
    return G.bounce(X, t, p) + G.bounce(G.mirror(X), t, p)


def one_pair(args):
    dirs, pair = args
    d = next(x for x in dirs if os.path.exists(os.path.join(x, f"{pair}_M5.npz")))
    raw = TI.load_npz(os.path.join(d, f"{pair}_M5.npz"))
    seed = len(pair) + PAIRS.index(pair)
    makers = [("net", lambda: raw), ("gross", lambda: TI.widen(raw, 0.0)), ("stress", lambda: TI.widen(raw, 1.2))] +              [(f"null{k}", (lambda k=k: qflip(raw, 31 * k + seed))) for k in range(SEEDS)]
    out = {name: {} for name, *_ in CELLS}
    for key, make in makers:                                 # one price version in memory at a time
        X = make()
        for name, kind, p, t in CELLS:
            out[name][key] = run_cell(X, kind, p, t)
        del X
    print(f"   [{pair} done]", flush=True)
    return pair, out


def main(dirs):
    with Pool(min(len(PAIRS), 8, os.cpu_count() or 2)) as pool:
        per_pair = dict(pool.map(one_pair, [(dirs, p) for p in PAIRS]))
    print(f"\n######## {sys.argv[1]}: {', '.join(PAIRS)} ########")
    print("   cell                        period     |     n | net R (se)      | +20% spr | gross-null      | win | avg win | trades/wk")
    summary = []
    for name, *_ in CELLS:
        res = {k: [r for p in PAIRS for r in per_pair[p][name][k]] for k in per_pair[PAIRS[0]][name]}
        keep = {}
        for plab, a, b in PER:
            w = {k: [r for r in v if a <= r["date"] < b] for k, v in res.items()}
            m, se, n = T.stats(w["net"])
            nulls = [T.stats(w[f"null{k}"])[0] for k in range(SEEDS)]
            edge = T.stats(w["gross"])[0] - float(np.nanmean(nulls))
            z = edge / math.sqrt(se ** 2 + float(np.nanstd(nulls)) ** 2) if n > 1 else float("nan")
            x = np.array([r["R"] for r in w["net"]])
            keep[plab] = {"n": n, "net": m, "stress": T.stats(w["stress"])[0], "edge": edge, "z": z}
            print(f"   {name if plab == PER[0][0] else '':28s} {plab:10s} | {n:5d} | {m:+.3f} ({se:.3f}) | {keep[plab]['stress']:+.3f} | {edge:+.3f} (z {z:+.1f}) | "
                  f"{100 * np.mean(x > 0) if n else 0:3.0f}% | {x[x > 0].mean() if (x > 0).any() else 0:+.2f} | {n / WEEKS[plab]:5.1f}", flush=True)
        summary.append((name, keep))
    print("\n######## PER PAIR, net R (reference only, not tested) ########")
    print("   cell                         " + " | ".join(f"{p:>15s}" for p in PAIRS))
    for plab, a, b in PER[1:2] + PER[3:]:
        print(f"   -- {plab} (net R / n)")
        for name, *_ in CELLS:
            cells = []
            for p in PAIRS:
                m, _, n = T.stats([r for r in per_pair[p][name]["net"] if a <= r["date"] < b])
                cells.append(f"{m:+.2f} /{n:5d}" if n else "      - /    0")
            print(f"   {name:28s} " + " | ".join(f"{c:>15s}" for c in cells))
    print(f"\n######## VERDICT (pooled {sys.argv[1]}, K=12) ########")
    real = [n for n, k in summary if k["2021-25"]["z"] > Z_NEEDED and k["2016-20"]["edge"] > 0 and k["2021-25"]["net"] > 0 and k["2021-25"]["stress"] > 0 and k["2021-25"]["n"] >= 100]
    goal = [n for n, k in summary if k["2021-25"]["net"] >= 1.0 and k["2021-25"]["n"] >= 50]
    print(f"   REAL EDGE cells: {real or 'NONE'}")
    print(f"   cells with holdout net R >= +1.0 (n>=50): {goal or 'NONE'}")
    for name, k in summary:
        print(f"   {name}: 2016-20 {k['2016-20']['net']:+.3f} | 2021-25 {k['2021-25']['net']:+.3f} (z {k['2021-25']['z']:+.1f}) | since 2025-10 {k['2025-26']['net']:+.3f} | last 12 mo {k['last 12 mo']['net']:+.3f} (n {k['last 12 mo']['n']})")


if __name__ == "__main__":
    main(sys.argv[2:])
