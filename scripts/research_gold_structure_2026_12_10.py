"""
Research, 2026-12-10 (user: "test out this idea", two gold set-ups from short videos). PRE-REGISTERED before any number was computed.
Data: OANDA XAU_USD M5 real bid / ask 2016-01..2026-12; higher time frames built from it (H1 on the hour, M15, H4 on 00/04/08.. UTC).
Shorts and longs are the same code: a long is a short on the price-negated series (bid' = -ask, ask' = -bid).

A. ALIGNED TIME FRAMES + LIQUIDITY SWEEP ("1 time frame for direction, 1 for the entry"): pairs H1 -> M5 and H4 -> M15.
   Direction bar: a higher-time-frame bar whose mid high goes above the highest mid high of the previous L bars and whose mid close is back below it (sweep) -> sells only. L in {10, 20}.
   Entry: within the next 6 higher-time-frame bars, the first lower-time-frame bar whose mid high reaches that same level and whose mid close is back below it -> sell at the next bar's open.
   Stop: the highest ask high since the sweep bar began (the swept high). Skipped if the risk is under 2 spreads.
   Target: RANGE = the lowest mid low of the same L bars ('the lows below'; skipped if under 1R away), or 2R.  Time limit 24 higher-time-frame bars.
   Cells: 2 pairs x 2 L x 2 targets = 8.
B. TREND-LINE BOUNCE (H4 structure for direction, H1 trend line for entry):
   Pivots: a high (low) with 3 lower highs (higher lows) on each side, known 3 bars later. H4 BEARISH = the last two known H4 pivot highs fall and the last two pivot lows fall.
   Descending H1 line through the last two known H1 pivot highs (second lower than the first, at most 100 bars apart), still unbroken (no mid close above it since).
   Touch-and-reject: an H1 bar whose mid high reaches within 0.1 ATR14 of the line and whose mid close is below it -> sell at the next H1 open. One trade per line.
   Stop: max(ask high of the touch bar, line) + 0.25 ATR14.  Target: TL = the rising line through the last two known H1 pivot lows (second higher), its value at entry (skipped if none or under 1R away), or 2R. Time limit 48 H1 bars.
   Cells: 2 targets x (with H4 BEARISH filter, without) = 4.
Exits on M5 bars: stop first if both are touched in one bar, gaps fill at the open, target can count in the entry bar (entry is at that bar's open).
FAMILY K = 12, alpha 0.05/12. Periods: discovery 2016-20, holdout 2021-01..2025-09, fresh 2025-10 on.
NULL: 10 sign-flip surrogates at zero spread. REAL EDGE = holdout gross-null z > 2.88, discovery gross-null > 0, holdout net > 0 also with +20% spread, n >= 100. User's goal bar (holdout net mean R >= +1.0, n >= 50) printed.
DISCLOSURE: 'sweep', 'trend line', 'structure' and the zone sizes are my mechanical reading of discretionary chart calls.
Run: venv/Scripts/python.exe scripts/research_gold_structure_2026_12_10.py <dir with XAU_USD_M5.npz>
"""
import math
import os
import sys
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import research_tight_stop_R_2026_12_08 as T  # noqa: E402

TI = T.TI
SEEDS, K, Z_NEEDED = 10, 12, 2.88
PER = T.PER
SIDES = ("bid", "ask")


def mirror(raw):
    out = {"t": raw["t"], "vol": raw["vol"]}
    for me, other in (("bid", "ask"), ("ask", "bid")):
        out[me + "_o"], out[me + "_c"] = -raw[other + "_o"], -raw[other + "_c"]
        out[me + "_h"], out[me + "_l"] = -raw[other + "_l"], -raw[other + "_h"]
    return out


def agg(raw, sec):
    g = raw["t"] // sec
    first = np.concatenate([[0], np.flatnonzero(np.diff(g)) + 1])
    last = np.concatenate([first[1:] - 1, [len(g) - 1]])
    out = {"t": g[first] * sec, "first": first, "last": last}
    for s in SIDES:
        out[s + "_o"], out[s + "_c"] = raw[s + "_o"][first], raw[s + "_c"][last]
        out[s + "_h"], out[s + "_l"] = np.maximum.reduceat(raw[s + "_h"], first), np.minimum.reduceat(raw[s + "_l"], first)
    for k in "ohlc":
        out["m" + k] = (out["bid_" + k] + out["ask_" + k]) / 2
    return out


def atr14(B):
    h, l, c = B["mh"], B["ml"], B["mc"]
    pc = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    cs = np.concatenate([[0.0], np.cumsum(tr)])
    out = np.full(len(c), np.nan)
    out[14:] = (cs[15:] - cs[1:-14]) / 14
    return out


def exit_short(X, e, entry, stop, target, t_end):
    """short opened at the open of M5 bar e; returns exit price."""
    n = len(X["t"])
    k = e
    while True:
        if X["ask_h"][k] >= stop:
            return max(stop, X["ask_o"][k]) if k > e else max(stop, entry)
        if target is not None and X["ask_l"][k] <= target:
            return min(target, X["ask_o"][k]) if k > e else target
        if k + 1 >= n or X["t"][k + 1] >= t_end:
            return X["ask_c"][k]
        k += 1


def iso(t):
    return datetime.fromtimestamp(int(t), timezone.utc).date().isoformat()


def sweep(X, htf, ltf, L, tgt):
    H, Lo = agg(X, htf), agg(X, ltf)
    n = len(H["t"])
    out = []
    for b in range(L, n - 1):
        level = H["mh"][b - L:b].max()
        if not (H["mh"][b] > level and H["mc"][b] < level):
            continue
        start = H["t"][b] + htf
        s = int(np.searchsorted(Lo["t"], start))
        e = int(np.searchsorted(Lo["t"], start + 6 * htf))
        high = H["ask_h"][b]
        for j in range(s, min(e, len(Lo["t"]) - 1)):
            high = max(high, Lo["ask_h"][j])
            if Lo["mh"][j] >= level and Lo["mc"][j] < level:
                m5 = int(Lo["last"][j]) + 1                       # first M5 bar of the next lower-time-frame bar
                if m5 >= len(X["t"]):
                    break
                entry, stop = X["bid_o"][m5], high
                risk = stop - entry
                if risk <= 2 * (X["ask_o"][m5] - X["bid_o"][m5]) or risk <= 0:
                    break
                if tgt == "RANGE":
                    target = H["ml"][b - L:b].min()
                    if entry - target < risk:
                        break
                else:
                    target = entry - 2 * risk
                px = exit_short(X, m5, entry, stop, target, X["t"][m5] + 24 * htf)
                out.append({"date": iso(X["t"][m5]), "R": (entry - px) / risk})
                break
    return out


def pivots(B, n=3):
    h, l = B["mh"], B["ml"]
    ph, pl = [], []
    for i in range(n, len(h) - n):
        if h[i] > h[i - n:i].max() and h[i] > h[i + 1:i + n + 1].max():
            ph.append(i)
        if l[i] < l[i - n:i].min() and l[i] < l[i + 1:i + n + 1].min():
            pl.append(i)
    return np.array(ph), np.array(pl)


def known(piv, i, n=3):
    """pivots known at the close of bar i (confirmed n bars later)."""
    return piv[: int(np.searchsorted(piv, i - n, side="right"))]


def bounce(X, tgt, use_h4):
    H1, H4 = agg(X, 3600), agg(X, 14400)
    a1 = atr14(H1)
    ph, pl = pivots(H1)
    qh, ql = pivots(H4)
    out, used = [], set()
    for b in range(120, len(H1["t"]) - 1):
        if a1[b] != a1[b]:
            continue
        kh = known(ph, b)
        if len(kh) < 2:
            continue
        p1, p2 = int(kh[-2]), int(kh[-1])
        if (p1, p2) in used or p2 - p1 > 100 or H1["mh"][p2] >= H1["mh"][p1]:
            continue
        slope = (H1["mh"][p2] - H1["mh"][p1]) / (p2 - p1)
        line = lambda i: H1["mh"][p2] + slope * (i - p2)  # noqa: E731
        seg = np.arange(p2 + 1, b)
        if len(seg) and (H1["mc"][seg] > line(seg)).any():
            used.add((p1, p2))
            continue
        lv = line(b)
        if not (H1["mh"][b] >= lv - 0.1 * a1[b] and H1["mc"][b] < lv and b > p2 + 3):
            continue
        used.add((p1, p2))
        if use_h4:
            t4 = int(np.searchsorted(H4["t"], H1["t"][b] + 3600, side="right")) - 2   # last H4 bar fully closed
            kq, kl = known(qh, t4), known(ql, t4)
            if len(kq) < 2 or len(kl) < 2 or not (H4["mh"][kq[-1]] < H4["mh"][kq[-2]] and H4["ml"][kl[-1]] < H4["ml"][kl[-2]]):
                continue
        m5 = int(H1["last"][b]) + 1
        if m5 >= len(X["t"]):
            continue
        entry = X["bid_o"][m5]
        stop = max(H1["ask_h"][b], lv) + 0.25 * a1[b]
        risk = stop - entry
        if risk <= 0:
            continue
        if tgt == "TL":
            kl1 = known(pl, b)
            if len(kl1) < 2 or H1["ml"][kl1[-1]] <= H1["ml"][kl1[-2]]:
                continue
            q1, q2 = int(kl1[-2]), int(kl1[-1])
            target = H1["ml"][q2] + (H1["ml"][q2] - H1["ml"][q1]) / (q2 - q1) * (b + 1 - q2)
            if entry - target < risk:
                continue
        else:
            target = entry - 2 * risk
        px = exit_short(X, m5, entry, stop, target, X["t"][m5] + 48 * 3600)
        out.append({"date": iso(X["t"][m5]), "R": (entry - px) / risk})
    return out


CELLS = [("SWEEP H1>M5", lambda X, L, t: sweep(X, 3600, 300, L, t), L, t) for L in (10, 20) for t in ("RANGE", "2R")] + \
        [("SWEEP H4>M15", lambda X, L, t: sweep(X, 14400, 900, L, t), L, t) for L in (10, 20) for t in ("RANGE", "2R")] + \
        [("BOUNCE", lambda X, f, t: bounce(X, t, f), f, t) for f in (True, False) for t in ("TL", "2R")]


def both(fn, raw, p, t):
    return fn(raw, p, t) + fn(mirror(raw), p, t)


def main(d):
    raw = TI.load_npz(os.path.join(d, "XAU_USD_M5.npz"))
    versions = {"net": raw, "gross": TI.widen(raw, 0.0), "stress": TI.widen(raw, 1.2)}
    for k in range(SEEDS):
        versions[f"null{k}"] = TI.flip(raw, 31 * k + 7)
    print("   cell                          period  |     n | net R (se)      | +20% spr | gross-null      | win | avg win | trades/wk")
    summary = []
    for label, fn, p, t in CELLS:
        name = f"{label} {'L' + str(p) if 'SWEEP' in label else ('H4 filter' if p else 'no filter')} {t}"
        res = {k: both(fn, X, p, t) for k, X in versions.items()}
        keep = {}
        for plab, a, b in PER:
            w = {k: [r for r in v if a <= r["date"] < b] for k, v in res.items()}
            m, se, n = T.stats(w["net"])
            nulls = [T.stats(w[f"null{k}"])[0] for k in range(SEEDS)]
            edge = T.stats(w["gross"])[0] - float(np.nanmean(nulls))
            z = edge / math.sqrt(se ** 2 + float(np.nanstd(nulls)) ** 2) if n else float("nan")
            x = np.array([r["R"] for r in w["net"]])
            weeks = {"2016-20": 261, "2021-25": 247, "2025-26": 62}[plab]
            keep[plab] = {"n": n, "net": m, "stress": T.stats(w["stress"])[0], "edge": edge, "z": z}
            print(f"   {name if plab == PER[0][0] else '':30s} {plab:7s} | {n:5d} | {m:+.3f} ({se:.3f}) | {keep[plab]['stress']:+.3f} | {edge:+.3f} (z {z:+.1f}) | {100 * np.mean(x > 0) if n else 0:3.0f}% | {x[x > 0].mean() if (x > 0).any() else 0:+.2f} | {n / weeks:4.1f}", flush=True)
        summary.append((name, keep))
    print("\n######## VERDICT ########")
    real = [n for n, k in summary if k["2021-25"]["z"] > Z_NEEDED and k["2016-20"]["edge"] > 0 and k["2021-25"]["net"] > 0 and k["2021-25"]["stress"] > 0 and k["2021-25"]["n"] >= 100]
    goal = [n for n, k in summary if k["2021-25"]["net"] >= 1.0 and k["2021-25"]["n"] >= 50]
    print(f"   REAL EDGE cells: {real or 'NONE'}")
    print(f"   cells with holdout net R >= +1.0 (n>=50): {goal or 'NONE'}")
    best = max(summary, key=lambda s: s[1]["2021-25"]["net"])
    print(f"   best holdout cell: {best[0]}: discovery {best[1]['2016-20']['net']:+.3f}, holdout {best[1]['2021-25']['net']:+.3f}, fresh {best[1]['2025-26']['net']:+.3f}")


if __name__ == "__main__":
    main(sys.argv[1])
