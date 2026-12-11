"""
2026-12-10 (user: "for all the tests today, what if it was backtested just 1 year back"). Re-scores every cell of today's four tests on 2025-12-10..2026-12-10 only.
Same rules and costs; data is cut from 2025-10-01 so indicators have a warm-up, and only trades dated from 2025-12-10 count.
Columns: trades, net R per trade (standard error), win %, gross minus the random-direction null (10 sign-flip surrogates), z of that difference.
Run: venv/Scripts/python.exe scripts/research_last_year_2026_12_10.py <index M5 dir> <gold M5 dir>
"""
import math
import os
import sys
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_ai_desk_2026_12_10 as D  # noqa: E402
import research_gold_structure_2026_12_10 as G  # noqa: E402
import research_orb_retest_2026_12_10 as O  # noqa: E402

T, TI = D.T, D.TI
START, END, WARM = "2025-12-10", "2026-12-11", "2025-10-01"
SEEDS = 10


def cut(raw):
    t0 = int(datetime.fromisoformat(WARM).replace(tzinfo=timezone.utc).timestamp())
    i = int(np.searchsorted(raw["t"], t0))
    return {k: v[i:] for k, v in raw.items()}


def keep(rows):
    return [r for r in rows if START <= r["date"] < END]


def row(label, net, gross=None, nulls=None):
    net = keep(net)
    m, se, n = T.stats(net)
    x = np.array([r["R"] for r in net])
    txt = f"   {label:42s} | {n:4d} | {m:+.3f} ({se:.3f}) | win {100 * np.mean(x > 0) if n else 0:3.0f}%"
    if gross is not None:
        nm = [T.stats(keep(v))[0] for v in nulls]
        edge = T.stats(keep(gross))[0] - float(np.nanmean(nm))
        z = edge / math.sqrt(se ** 2 + float(np.nanstd(nm)) ** 2) if n else float("nan")
        txt += f" | gross-null {edge:+.3f} (z {z:+.1f})"
    print(txt, flush=True)
    return m, n


def main(idx_dir, xau_dir):
    best = []
    print(f"WINDOW {START} .. 2026-12-10 (one year)\n")
    print("== 1. AI DESK filters on the RSI entries (live exit: 1.5 ATR stop, RSI back through 50) ==")
    print("   cell                                       |    n | net R (se)      | win")
    for name in ("NAS100_USD", "SPX500_USD", "US30_USD"):
        raw = cut(TI.load_npz(os.path.join(idx_dir, f"{name}_M5.npz")))
        P = T.Prep(raw)
        F = D.features(P, raw)
        for entry, hi, lo, opening in (("BRK", 70.0, 30.0, False), ("OPEN", 75.0, 25.0, True)):
            sig = P.signals(hi, lo, opening)
            m, n = row(f"{name[:6]} {entry} no filter", T.trades(P, name, sig, 1.5, False))
            best.append((m, n, f"desk {name[:6]} {entry} no filter"))
            for fl in D.FILTERS:
                m, n = row(f"{name[:6]} {entry} {fl}", T.trades(P, name, [(i, d) for i, d in sig if D.flag(F, fl, i, d)], 1.5, False))
                best.append((m, n, f"desk {name[:6]} {entry} {fl}"))

    print("\n== 2. CAVEMAN opening-range retest ==")
    print("   cell                                       |    n | net R (se)      | win  | gross-null")
    for name in ("NAS100_USD", "SPX500_USD", "US30_USD"):
        raw = cut(TI.load_npz(os.path.join(idx_dir, f"{name}_M5.npz")))
        gross = TI.widen(raw, 0.0)
        nulls = [TI.flip(raw, 31 * k + len(name)) for k in range(SEEDS)]
        cells = [("plain breakout (reference)", 0, "END", True)] + [(f"retest zone {z} exit {e}", z, e, False) for z in (0.25, 0.5) for e in ("2R", "END")]
        for lab, z, e, base in cells:
            m, n = row(f"{name[:6]} {lab}", O.simulate(raw, z, e, base), O.simulate(gross, z, e, base), [O.simulate(x, z, e, base) for x in nulls])
            best.append((m, n, f"caveman {name[:6]} {lab}"))

    print("\n== 3/4. GOLD time-frame sweep and trend-line bounce ==")
    print("   cell                                       |    n | net R (se)      | win  | gross-null")
    raw = cut(TI.load_npz(os.path.join(xau_dir, "XAU_USD_M5.npz")))
    gross = TI.widen(raw, 0.0)
    nulls = [TI.flip(raw, 31 * k + 7) for k in range(SEEDS)]
    for label, fn, p, t in G.CELLS:
        name = f"{label} {'L' + str(p) if 'SWEEP' in label else ('H4 filter' if p else 'no filter')} {t}"
        m, n = row(name, G.both(fn, raw, p, t), G.both(fn, gross, p, t), [G.both(fn, x, p, t) for x in nulls])
        best.append((m, n, f"gold {name}"))

    print("\n== RANKED (net R per trade, last year, cells with >= 20 trades) ==")
    for m, n, lab in sorted([b for b in best if b[1] >= 20], key=lambda b: -b[0])[:10]:
        print(f"   {m:+.3f}  n={n:4d}  {lab}")
    print(f"   cells tested: {len(best)}; with >= +1.0 R and >= 20 trades: {[b[2] for b in best if b[0] >= 1.0 and b[1] >= 20] or 'NONE'}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
