"""
Research, 2026-12-10 (user: "re-review both these ideas", two screen recordings of the gold videos already tested from text earlier today in
research_gold_structure_2026_12_10.py). PRE-REGISTERED before any number was computed.

WHAT THE RECORDINGS ADD
  Trend-line bounce (BeWell / reyna.trades): the narration matches the earlier test word for word (H4 bearish structure, H1 descending line touch-and-reject,
    take profit near the rising H1 line). Nothing new to test. The "I made 2.5 thousand USD in a single day" screenshot shows NYMEX platinum and CME micro Nasdaq
    fills, not gold, so the profit shown did not come from the gold set-up in the video.
  Time-frame sweep (shellsignals, "The Power of TIMEFRAMES"): the chart shows something the earlier mechanical reading did not capture. The swept level is a distinct
    SWING HIGH followed by a pullback, price comes back and pokes above it (the sweep), and "the lows below" is that pullback's low. The earlier test used the highest
    high of the previous 10 / 20 bars, which in a steady uptrend fires on nearly every bar that closes off its high, with the lowest low of the window as the target.

RULE v2 (XAU_USD, M5 real bid / ask 2016-01..2026-12; higher time frames built from it; shorts as drawn, longs = the same code on the price-negated series):
  1. Swing high on the direction time frame (H1, or H4): mid high above the 3 bars on each side, known 3 bars later.
  2. Sweep: the FIRST direction bar after that whose mid high goes above the swing high, at most 50 bars after it, with its mid close back below it -> sells only.
     If that first poke closes above, the level is broken and there is no trade. If one bar sweeps several swing highs, the highest is used.
  3. Pullback low = the lowest mid low between the swing high and the sweep bar.
  4. Entry (entry time frame M5 for H1, M15 for H4), within the next 6 direction bars after the sweep bar closes: the first entry bar whose mid high reaches the same
     level and whose mid close is back below it -> sell at the next M5 open. Stop = highest ask high since the sweep bar began. Skipped if risk <= 2 spreads.
  5. Target: PULLBACK = the pullback low (skipped if under 1R away), or 2R. Time limit 24 direction bars.
  Exits on M5 bars as before (stop first if both are touched in a bar, gaps fill at the open).
FAMILY: 2 pairs x 2 targets = 4, alpha 0.05/4 (z > 2.50). Periods: discovery 2016-20, holdout 2021-01..2025-09, fresh 2025-10 on; last 12 months printed.
NULL: 10 sign-flip surrogates at zero spread. REAL EDGE = holdout gross-null z > 2.50, discovery gross-null > 0, holdout net > 0 also with +20% spread, n >= 100.
User's goal bar (holdout net mean R >= +1.0, n >= 50) printed.
DISCLOSURE: this is a second reading of the same video after the first was null, so it is one more look at the same idea; the K=4 correction covers only this
file, not the earlier 8 sweep cells.
Run: venv/Scripts/python.exe scripts/research_gold_sweep_v2_2026_12_10.py <dir with XAU_USD_M5.npz>
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_gold_structure_2026_12_10 as G  # noqa: E402

T, TI = G.T, G.TI
SEEDS, Z_NEEDED = 10, 2.50
PER = T.PER + (("last 12 mo", "2025-12-10", "2026-12-11"),)
WEEKS = {"2016-20": 261, "2021-25": 247, "2025-26": 62, "last 12 mo": 52}


def sweep_events(H, n=3, max_age=50):
    """(sweep bar, level, pullback low) on the direction time frame; uses only bars up to the sweep bar."""
    ph, _ = G.pivots(H, n)
    mh, ml, mc = H["mh"], H["ml"], H["mc"]
    best = {}
    for p in ph.tolist():
        level = mh[p]
        j = p + n + 1                                      # first bar after the pivot is known
        stop_at = min(len(mh), p + max_age + 1)
        while j < stop_at and mh[j] <= level:
            j += 1
        if j >= stop_at or mc[j] >= level:
            continue
        if j not in best or level > best[j][0]:
            best[j] = (level, ml[p + 1:j].min())
    return sorted((b, lv, pb) for b, (lv, pb) in best.items())


def sweep2(X, htf, ltf, tgt):
    H, Lo = G.agg(X, htf), G.agg(X, ltf)
    out = []
    for b, level, pull in sweep_events(H):
        start = H["t"][b] + htf
        s = int(np.searchsorted(Lo["t"], start))
        e = int(np.searchsorted(Lo["t"], start + 6 * htf))
        high = H["ask_h"][b]
        for j in range(s, min(e, len(Lo["t"]) - 1)):
            high = max(high, Lo["ask_h"][j])
            if Lo["mh"][j] >= level and Lo["mc"][j] < level:
                m5 = int(Lo["last"][j]) + 1
                if m5 >= len(X["t"]):
                    break
                entry, stop = X["bid_o"][m5], high
                risk = stop - entry
                if risk <= 0 or risk <= 2 * (X["ask_o"][m5] - X["bid_o"][m5]):
                    break
                if tgt == "PULLBACK":
                    target = pull
                    if entry - target < risk:
                        break
                else:
                    target = entry - 2 * risk
                px = G.exit_short(X, m5, entry, stop, target, X["t"][m5] + 24 * htf)
                out.append({"date": G.iso(X["t"][m5]), "R": (entry - px) / risk})
                break
    return out


CELLS = [(f"SWEEP v2 {lab} {t}", htf, ltf, t) for lab, htf, ltf in (("H1>M5", 3600, 300), ("H4>M15", 14400, 900)) for t in ("PULLBACK", "2R")]


def main(d):
    raw = TI.load_npz(os.path.join(d, "XAU_USD_M5.npz"))
    versions = {"net": raw, "gross": TI.widen(raw, 0.0), "stress": TI.widen(raw, 1.2)}
    for k in range(SEEDS):
        versions[f"null{k}"] = TI.flip(raw, 31 * k + 7)
    print("   cell                          period     |     n | net R (se)      | +20% spr | gross-null      | win | avg win | trades/wk")
    summary = []
    for name, htf, ltf, t in CELLS:
        res = {k: sweep2(X, htf, ltf, t) + sweep2(G.mirror(X), htf, ltf, t) for k, X in versions.items()}
        keep = {}
        for plab, a, b in PER:
            w = {k: [r for r in v if a <= r["date"] < b] for k, v in res.items()}
            m, se, n = T.stats(w["net"])
            nulls = [T.stats(w[f"null{k}"])[0] for k in range(SEEDS)]
            edge = T.stats(w["gross"])[0] - float(np.nanmean(nulls))
            z = edge / math.sqrt(se ** 2 + float(np.nanstd(nulls)) ** 2) if n > 1 else float("nan")
            x = np.array([r["R"] for r in w["net"]])
            keep[plab] = {"n": n, "net": m, "stress": T.stats(w["stress"])[0], "edge": edge, "z": z}
            print(f"   {name if plab == PER[0][0] else '':30s} {plab:10s} | {n:5d} | {m:+.3f} ({se:.3f}) | {keep[plab]['stress']:+.3f} | {edge:+.3f} (z {z:+.1f}) | "
                  f"{100 * np.mean(x > 0) if n else 0:3.0f}% | {x[x > 0].mean() if (x > 0).any() else 0:+.2f} | {n / WEEKS[plab]:4.1f}", flush=True)
        summary.append((name, keep))
    print("\n######## VERDICT (K=4) ########")
    real = [n for n, k in summary if k["2021-25"]["z"] > Z_NEEDED and k["2016-20"]["edge"] > 0 and k["2021-25"]["net"] > 0 and k["2021-25"]["stress"] > 0 and k["2021-25"]["n"] >= 100]
    goal = [n for n, k in summary if k["2021-25"]["net"] >= 1.0 and k["2021-25"]["n"] >= 50]
    print(f"   REAL EDGE cells: {real or 'NONE'}")
    print(f"   cells with holdout net R >= +1.0 (n>=50): {goal or 'NONE'}")
    for name, k in summary:
        print(f"   {name}: 2016-20 {k['2016-20']['net']:+.3f} | 2021-25 {k['2021-25']['net']:+.3f} | since 2025-10 {k['2025-26']['net']:+.3f} | last 12 mo {k['last 12 mo']['net']:+.3f} (n {k['last 12 mo']['n']})")


if __name__ == "__main__":
    main(sys.argv[1])
