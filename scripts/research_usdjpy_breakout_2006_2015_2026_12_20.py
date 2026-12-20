"""
Research, 2026-12-20 (user: "no reason to try out the USD/JPY breakouts?"). PRE-REGISTERED before the data were downloaded or looked at.
Question: do the two USD/JPY range breakouts from the 'italian founder' reels (research_italian_founder_2026_12_20.py, S3 and S6) work on a decade nobody has looked at,
2006-01-01 .. 2015-12-31? On 2016-26 they were net positive (S3 +0.088, S6 +0.075 R per trade), but they failed on seven other pairs (EUR_USD, GBP_USD, AUD_USD, USD_CAD, USD_CHF, EUR_JPY, GBP_JPY),
which is what picking the best pair would produce.
RULES: exactly as in the first script, no tuning. S3: range 03:00-06:00 server time (= 20:00-23:00 New York), buy stop at the high, sell stop at the low, first fill cancels the other, stop on the other side of the range,
  out at 18:00 server (11:00 New York). S6: range 00:00-06:00 server, same, out at 21:00 server. Server time = New York + 7 h.
DATA: OANDA USD_JPY M5 real bid / ask 2006-01-01..2015-12-31 (spreads were wider then: a harsher cost test).
NULL: 10 sign-flip surrogates at zero spread rounded to the quote precision (the house null). Periods: 2006-10, 2011-15, 2006-15.
FAMILY K = 2 (S3, S6), alpha 0.05/2, z > 2.24. REPLICATES = 2006-15 net mean R > 0, both halves (2006-10 and 2011-15) net > 0, +20% spread net > 0, gross-null z > 2.24 on 2006-15.
If it replicates: a practice-account forward trial is reasonable (rules fixed as above). If it does not: the 2016-26 result is the pair-picking effect and the idea is dropped.
Run: venv/Scripts/python.exe scripts/research_usdjpy_breakout_2006_2015_2026_12_20.py <dir with USD_JPY_M5_2006_2015.npz>
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_italian_founder_2026_12_20 as M  # noqa: E402

T, TI, C = M.T, M.TI, M.C
SEEDS = 10
PER = (("2006-10", "2006-01-01", "2011-01-01"), ("2011-15", "2011-01-01", "2016-01-01"), ("2006-15", "2006-01-01", "2016-01-01"))
RULES = {"S3": (180, 360, 1080, 1.0, None, "none"), "S6": (0, 360, 1260, 1.0, None, "none")}


def main(d):
    raw = TI.load_npz(os.path.join(d, "USD_JPY_M5_2006_2015.npz"))
    print(f"USD_JPY M5 {len(raw['t'])} bars")
    res = {}
    for rule, opt in RULES.items():
        res[(rule, "net")] = M.range_breakout(raw, opt)
        res[(rule, "gross")] = M.range_breakout(TI.widen(raw, 0.0), opt)
        res[(rule, "stress")] = M.range_breakout(TI.widen(raw, 1.2), opt)
        for k in range(SEEDS):
            res[(rule, f"null{k}")] = M.range_breakout(C.qflip(raw, 977 + sum(map(ord, "USD_JPY")) + 31 * k), opt)
    print("   rule  period   |     n | net R (se)      | +20% spr | gross-null edge (z) | win | PF   | trades/wk")
    verdict = {}
    for rule in RULES:
        for plab, a, b in PER:
            w = {k: [r for r in v if a <= r["date"] < b] for (rl, k), v in res.items() if rl == rule}
            mm, se, n = T.stats(w["net"])
            x = np.array([r["R"] for r in w["net"]])
            nulls = [T.stats(w[f"null{k}"])[0] for k in range(SEEDS)]
            edge = T.stats(w["gross"])[0] - float(np.nanmean(nulls))
            z = edge / math.sqrt(se ** 2 + float(np.nanstd(nulls)) ** 2) if n > 1 else float("nan")
            st = T.stats(w["stress"])[0]
            verdict[(rule, plab)] = (mm, st, z, n)
            weeks = {"2006-10": 261, "2011-15": 261, "2006-15": 522}[plab]
            print(f"   {rule}    {plab:8s} | {n:5d} | {mm:+.3f} ({se:.3f}) | {st:+.3f} | {edge:+.3f} (z {z:+.1f})     | {100 * np.mean(x > 0):3.0f}% | {M.pf(x):4.2f} | {n / weeks:5.1f}")
    by = {}
    for r in res[("S3", "net")]:
        by.setdefault(r["date"][:4], []).append(r["R"])
    print("   S3 by year: " + "  ".join(f"{y} {np.mean(v):+.2f}({len(v)})" for y, v in sorted(by.items())))
    print("\n   VERDICT (K=2, z > 2.24):")
    for rule in RULES:
        a, b, c = verdict[(rule, "2006-10")], verdict[(rule, "2011-15")], verdict[(rule, "2006-15")]
        ok = c[0] > 0 and a[0] > 0 and b[0] > 0 and c[1] > 0 and c[2] > 2.24
        print(f"   {rule}: replicates = {'YES' if ok else 'NO'} (2006-10 {a[0]:+.3f}, 2011-15 {b[0]:+.3f}, 2006-15 {c[0]:+.3f}, +20% spread {c[1]:+.3f}, z {c[2]:+.1f}, n {c[3]})")


if __name__ == "__main__":
    M.set_dir(dict(m5=sys.argv[1]))
    main(sys.argv[1])
