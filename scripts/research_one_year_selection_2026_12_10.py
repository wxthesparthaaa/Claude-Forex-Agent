"""
2026-12-10 (user thesis: "a one-year backtest is more realistic than many years"). Direct test on our own cells, written before any number was seen.
QUESTION: if each year we choose strategies by their LAST 1 YEAR of results, do they do better the next year than strategies chosen on ALL years so far?
CELLS: the 69 versions tested today (AI-desk filters on RSI Breakout / RSI Open, caveman opening-range retest, gold sweep / bounce), net of real spreads, 2016-2026.
For each year Y = 2017..2025 (next year Y+1 = 2018..2026, 2026 is Jan..Dec 10):
  ONE-YEAR pick = top 5 cells by mean R in year Y (>= 20 trades that year)
  LONG pick     = top 5 cells by mean R over 2016..Y (all years so far)
  report their mean R in year Y+1, the average over all cells in Y+1, and the rank correlation (Spearman) between a cell's year-Y R and its Y+1 R.
Run: venv/Scripts/python.exe scripts/research_one_year_selection_2026_12_10.py <index M5 dir> <gold M5 dir>
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_ai_desk_2026_12_10 as D  # noqa: E402
import research_gold_structure_2026_12_10 as G  # noqa: E402
import research_orb_retest_2026_12_10 as O  # noqa: E402

T, TI = D.T, D.TI
YEARS = list(range(2016, 2027))


def by_year(rows):
    out = {}
    for y in YEARS:
        x = [r["R"] for r in rows if r["date"][:4] == str(y)]
        out[y] = (float(np.mean(x)) if x else np.nan, len(x))
    return out


def spearman(a, b):
    a, b = np.asarray(a), np.asarray(b)
    ok = ~(np.isnan(a) | np.isnan(b))
    a, b = a[ok], b[ok]
    ra, rb = a.argsort().argsort(), b.argsort().argsort()
    return float(np.corrcoef(ra, rb)[0, 1]), int(ok.sum())


def main(idx_dir, xau_dir):
    cells = {}
    for name in ("NAS100_USD", "SPX500_USD", "US30_USD"):
        raw = TI.load_npz(os.path.join(idx_dir, f"{name}_M5.npz"))
        P = T.Prep(raw)
        F = D.features(P, raw)
        for entry, hi, lo, opening in (("BRK", 70.0, 30.0, False), ("OPEN", 75.0, 25.0, True)):
            sig = P.signals(hi, lo, opening)
            cells[f"{name[:6]} {entry} none"] = by_year(T.trades(P, name, sig, 1.5, False))
            for fl in D.FILTERS:
                cells[f"{name[:6]} {entry} {fl}"] = by_year(T.trades(P, name, [(i, d) for i, d in sig if D.flag(F, fl, i, d)], 1.5, False))
        cells[f"{name[:6]} ORB plain"] = by_year(O.simulate(raw, 0, "END", True))
        for z in (0.25, 0.5):
            for e in ("2R", "END"):
                cells[f"{name[:6]} ORB retest {z} {e}"] = by_year(O.simulate(raw, z, e))
        print("done", name, flush=True)
    raw = TI.load_npz(os.path.join(xau_dir, "XAU_USD_M5.npz"))
    for label, fn, p, t in G.CELLS:
        cells[f"XAU {label} {p} {t}"] = by_year(G.both(fn, raw, p, t))
    print("done gold", len(cells), "cells\n", flush=True)

    names = list(cells)
    print("  year Y -> Y+1 | one-year top 5 in Y+1 | long-history top 5 in Y+1 | all cells in Y+1 | rank corr (Y vs Y+1), cells")
    one, longp, allc, corr = [], [], [], []
    for y in YEARS[1:-1]:
        nxt = y + 1
        elig = [n for n in names if cells[n][y][1] >= 20 and cells[n][nxt][1] >= 5]
        if len(elig) < 10:
            continue
        def hist(n):
            tot = sum(cells[n][k][0] * cells[n][k][1] for k in YEARS if k <= y and cells[n][k][1])
            cnt = sum(cells[n][k][1] for k in YEARS if k <= y)
            return tot / cnt if cnt else np.nan
        top1 = sorted(elig, key=lambda n: -cells[n][y][0])[:5]
        topL = sorted(elig, key=lambda n: -hist(n))[:5]
        r1 = float(np.mean([cells[n][nxt][0] for n in top1]))
        rL = float(np.mean([cells[n][nxt][0] for n in topL]))
        ra = float(np.nanmean([cells[n][nxt][0] for n in elig]))
        c, k = spearman([cells[n][y][0] for n in elig], [cells[n][nxt][0] for n in elig])
        one.append(r1); longp.append(rL); allc.append(ra); corr.append(c)
        print(f"  {y} -> {nxt}   |        {r1:+.3f}         |          {rL:+.3f}            |      {ra:+.3f}      |   {c:+.2f}, {k}")
        print(f"        one-year picks: {', '.join(top1)}")
        print(f"        long picks:     {', '.join(topL)}")
    print(f"\n  AVERAGE        |        {np.mean(one):+.3f}         |          {np.mean(longp):+.3f}            |      {np.mean(allc):+.3f}      |   {np.mean(corr):+.2f}")
    print(f"  one-year pick beat the long-history pick in {sum(a > b for a, b in zip(one, longp))} of {len(one)} years; beat the all-cell average in {sum(a > b for a, b in zip(one, allc))} of {len(one)}")
    print(f"  one-year picks that made >= +1.0 R per trade the next year: {sum(r >= 1.0 for r in one)} of {len(one)}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
