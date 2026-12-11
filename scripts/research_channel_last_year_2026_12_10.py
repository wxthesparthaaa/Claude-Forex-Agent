"""
2026-12-10 (user: how did the parallel-line channel breakout do in the last year?). Re-scores the user-confirmed channel breakout
(4-hour channel, 15-minute break / halfway retracement / confirmation, two-part exit; engine v2, fixed simulator) exactly as in
research_channel_pattern_filter_2026_12_06.py (unfiltered base), nine FX pairs, real bid / ask, by year, plus the last 12 months (2025-12-10..2026-12-04).
Gross = zero spread; benchmark = the same rule on two random-walk series per pair (the simulator's own bias).
Run: venv/Scripts/python.exe scripts/research_channel_last_year_2026_12_10.py <fx dir 2016-2020> <fx dir 2020-11..>
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_channel_pattern_filter_2026_12_06 as CP  # noqa: E402

E = CP.E


def main(d_old, d_new):
    net, gross, rw = [], [], []
    for pair in CP.PAIRS:
        raw = CP.load_pair([d_old, d_new], pair)
        st = CP.State(raw, pair)
        net += CP.run_sequence(st, raw, st.events)
        gross += CP.run_sequence(st, E.widen_raw(raw, 0.0), st.events)
        for seed in (101, 202):
            syn = CP.synth(raw, seed + CP.PAIRS.index(pair))
            sst = CP.State(syn, pair)
            rw += CP.run_sequence(sst, syn, sst.events)
        print("done", pair, flush=True)
    def s(rows, a, b):
        x = np.array([r["R"] for r in rows if a <= r["date"] < b])
        return (x.mean(), x.std(ddof=1) / np.sqrt(len(x)), len(x), 100 * (x > 0).mean()) if len(x) > 1 else (np.nan, np.nan, len(x), np.nan)
    print("\n   period      |    n | net R (se)       | win  | gross  | random-walk benchmark")
    for lab, a, b in [(str(y), f"{y}-01-01", f"{y + 1}-01-01") for y in range(2016, 2027)] + [("LAST 12 MO", "2025-12-10", "2026-12-11"), ("ALL", "2000", "2100")]:
        m, se, n, w = s(net, a, b)
        print(f"   {lab:11s} | {n:4d} | {m:+.3f} ({se:.3f}) | {w:3.0f}% | {s(gross, a, b)[0]:+.3f} | {s(rw, a, b)[0]:+.3f}")
    ly = [r for r in net if "2025-12-10" <= r["date"]]
    for p in CP.PAIRS:
        x = [r["R"] for r in ly if r["pair"] == p]
        print(f"     last 12 mo {p}: n {len(x)}, net {np.mean(x) if x else float('nan'):+.3f}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
