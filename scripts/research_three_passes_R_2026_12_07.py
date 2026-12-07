"""
The three strategies that passed or showed a gross edge on 2026-12-07, put on ONE basis: R per trade after real spreads, win rate, average win and loss, total R and the largest fall in R (user: 'have u run back testing on the 3 yet? whats the R').
Rules and trade lists are unchanged from the scripts that tested them. NEW here only for the noise-area rule, which has no stop: R needs a risk unit, so (fixed before running) it is shown (a) without a stop, in units of the previous
14-session average daily range (D-ATR), and (b) with a real protective stop 0.5 and 1.0 D-ATR from the entry (gap-aware; after a stop, no re-entry until the rule itself exits). No other stop distance is tried.
VOLBO is shown at both intrabar bounds (see research_volbo_m5_bounds_2026_12_07). Periods: 2016-2020, 2021-01..2025-09, 2025-10 on.
Run: venv/Scripts/python.exe scripts/research_three_passes_R_2026_12_07.py <index M5 dir>
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_creator_strategies_2026_12_07 as C  # noqa: E402
import research_noise_area_momentum_2026_12_07 as NA  # noqa: E402
import research_volbo_m5_bounds_2026_12_07 as VB  # noqa: E402

TI = C.TI
PERIODS = (("ALL", "2016-01-01", "2027-01-01"), ("2016-20", *TI.DISC), ("2021-25", *TI.HOLD), ("2025-26", *TI.FRESH))


def noise_rows(raw, name, stop_k):
    A = NA.sessions(raw)
    X = NA.derived(A)
    bo, bh, bl, bc, ao, ah, al, ac = (A[k] for k in TI.KEYS)
    h, l, c = ((A["bid_" + k] + A["ask_" + k]) / 2 for k in "hlc")
    D = len(A["date"])
    hi, lo = np.nanmax(h, axis=1), np.nanmin(l, axis=1)
    close = X["c"][np.arange(D), X["last"]]
    datr = TI.sma_atr(hi, lo, close)
    out = []
    for d, side, ei, xs, bp in NA.run(A, X):
        unit_atr = datr[d - 1]
        o0 = float(X["o"][d, 0])
        entry = float(ao[d, ei] if side == 1 else bo[d, ei])
        px = entry + side * bp * o0 / 1e4
        unit = (stop_k or 1.0) * unit_atr
        stopped = False
        if stop_k:
            level = entry - side * unit
            at_close = abs(px - float(bc[d, xs] if side == 1 else ac[d, xs])) < 1e-7 and xs == X["last"][d]
            for s in range(ei, xs + 1 if at_close else xs):
                if bl[d, s] != bl[d, s]:
                    continue
                if (side == 1 and bl[d, s] <= level) or (side == -1 and ah[d, s] >= level):
                    px = level if s == ei else (min(level, float(bo[d, s])) if side == 1 else max(level, float(ao[d, s])))
                    stopped = True
                    break
        out.append({"date": A["date"][d], "pair": name, "R": (px - entry) * side / unit, "dir": side, "stopped": stopped})
    return out


def table(label, rows):
    rows = sorted(rows, key=lambda r: r["date"])
    print(f"\n   {label}")
    print("      period  |    n  /wk | mean R (se)    | win % | avg win  avg loss  ratio | total R | largest fall R" + ("  | stopped out" if "stopped" in rows[0] else ""))
    for lab, a, b in PERIODS:
        w = [r for r in rows if a <= r["date"] < b]
        if not w:
            continue
        m, se, n = TI.E.stats(w)
        x = np.array([r["R"] for r in w])
        win, loss = x[x > 0], x[x <= 0]
        eq = np.concatenate([[0.0], np.cumsum(x)])
        fall = float((np.maximum.accumulate(eq) - eq).max())
        weeks = (np.datetime64(w[-1]["date"]) - np.datetime64(w[0]["date"])).astype(int) / 7
        extra = f"  | {100 * np.mean([r['stopped'] for r in w]):4.0f}%" if "stopped" in w[0] else ""
        print(f"      {lab:7s} | {n:4d} {n / weeks:4.1f} | {m:+.3f} ({se:.3f}) | {100 * len(win) / n:4.0f}% | {win.mean():+.2f}    {loss.mean():+.2f}    {win.mean() / -loss.mean():4.1f}  | {x.sum():+7.1f} | {fall:6.1f}{extra}")


def main(us_dir):
    raws = {n: TI.load_npz(os.path.join(us_dir, f"{n}_M5.npz")) for n in TI.IDX}
    print("######## 1. NOISE-AREA INTRADAY MOMENTUM, NAS100 only (net of spread) ########")
    for stop_k, label in ((None, "no stop (as published); 1 R = one average daily range"), (1.0, "safety stop 1.0 daily range = 1 R"), (0.5, "safety stop 0.5 daily range = 1 R")):
        table(label, noise_rows(raws["NAS100_USD"], "NAS100_USD", stop_k))

    print("\n######## 2. RSI(2), SPX500 + NAS100 + US30 (net of spread; 1 R = 3 daily ATR; overnight financing NOT included) ########")
    rows = []
    for name, raw in raws.items():
        m15 = C.to_secs(raw, 900)
        rows += TI.simulate(TI.Bars(m15, name, "IDX"), TI.Px(m15), C.rsi2(TI.Bars(m15, name, "IDX")))
    table("all three indices", rows)

    print("\n######## 3. VOLATILITY BREAKOUT, SPX500 + NAS100 + US30 (net of spread; 1 R = half the previous day's range) ########")
    for gen, label in ((False, "harsh intrabar order"), (True, "generous intrabar order")):
        rows = []
        for name, raw in raws.items():
            rows += VB.run(raw, name, gen)
        table(label, rows)


if __name__ == "__main__":
    main(sys.argv[1])
