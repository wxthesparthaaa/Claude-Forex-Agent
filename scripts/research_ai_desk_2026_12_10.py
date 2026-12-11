"""
Research, 2026-12-10 (user: "test out this idea": the viral 'Grok trading desk' of agents in a group chat: a volume watcher, a news reader, an entry/exit agent, and a skeptic who says buy / wait / skip). PRE-REGISTERED before any number was computed.

WHAT CAN AND CANNOT BE TESTED
  News agent: NOT testable on history (no point-in-time news archive, and a language model that has read the past would peek). Needs a forward test.
  Entry / exit agent: the verified RSI entries (RSI Breakout 70/30 09:30-15:50 and RSI Open 75/25 09:30-09:55 New York), live exit (1.5 x ATR14 stop, RSI back through 50), NAS100 / SPX500 / US30 M5 real bid / ask 2016-01..2026-12.
  Volume agent (a veto unless it agrees): the signal bar's volume >= 1.5x (VOL15) or >= 2.0x (VOL20) the median of the same time of day over the previous 20 sessions.
  Skeptic agent (fixed rules, each one can veto):
     EXT     skip if the signal bar closes more than 3 ATR from its 20-bar average (chasing)
     TREND   skip if the trade is against the previous New York day's direction (previous close vs previous open)
     SPREAD  skip if the bar's spread is more than 2x its median over the last 500 bars
  DESK = volume 1.5x AND EXT AND TREND AND SPREAD all agree.
FAMILY: 2 entries x 3 indices x 6 filters (VOL15, VOL20, EXT, TREND, SPREAD, DESK) = 36 cells. Bonferroni alpha 0.05/36.
PERIODS: discovery 2016-20, holdout 2021-01..2025-09, fresh 2025-10 on.
MEASURE: net R per trade of the run WITH the veto (a vetoed signal frees the position for the next one), the unfiltered run, and the mean R of the trades the veto removed. Permutation test (5000 shuffles of the keep/veto flag over the unfiltered trades): is the kept mean above what random vetoing gives?
DECISION (fixed now): the filter HELPS if in the holdout the permutation p < 0.05/36, kept mean > unfiltered mean, discovery has the same sign, and at least 100 trades are kept. User's old goal (mean R >= +1.0) is also printed.
DISCLOSURE: entries were found on these same years; permutation treats trades as independent (trades on one day are correlated), so p-values are somewhat generous.
Run: venv/Scripts/python.exe scripts/research_ai_desk_2026_12_10.py <index M5 dir>
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import research_tight_stop_R_2026_12_08 as T  # noqa: E402

TI = T.TI
FILTERS = ("VOL15", "VOL20", "EXT", "TREND", "SPREAD", "DESK")
PER = T.PER
K = 36
PERMS = 5000


def tod_median(x, keys, n=20, minp=10):
    """median of the previous n values at the same time of day (previous sessions only)."""
    out = np.full(len(x), np.nan)
    for k in np.unique(keys):
        idx = np.flatnonzero(keys == k)
        v = x[idx]
        if len(v) <= minp:
            continue
        w = np.lib.stride_tricks.sliding_window_view(v, min(n, len(v) - 1))
        m = np.median(w, axis=1)                     # m[j] = median of v[j : j+n]
        pos = np.arange(len(m)) + w.shape[1]          # the value that follows each window
        ok = pos < len(v)
        out[idx[pos[ok]]] = m[ok]
    return out


def features(P, raw):
    vol = raw["vol"].astype(float)
    ny_min = TI.clock(raw["t"])[0]
    med = tod_median(vol, ny_min)
    rvol = vol / np.where(med > 0, med, np.nan)
    spread = raw["ask_c"] - raw["bid_c"]
    spmed = tod_median(spread, ny_min)
    c = (raw["ask_c"] + raw["bid_c"]) / 2
    o = (raw["ask_o"] + raw["bid_o"]) / 2
    cs = np.concatenate([[0.0], np.cumsum(c)])
    mean20 = np.full(len(c), np.nan)
    mean20[20:] = (cs[20:-1] - cs[:-21]) / 20                # mean of the previous 20 closes
    ext = np.abs(c - mean20) / np.array(P.atr)
    day = np.array(P.day)
    ud, first = np.unique(day, return_index=True)
    last = np.concatenate([first[1:] - 1, [len(day) - 1]])
    dirs = np.sign(c[last] - o[first])
    prev_by_day = dict(zip(ud[1:].tolist(), dirs[:-1].tolist()))
    prev = np.array([prev_by_day.get(int(d), np.nan) for d in day])
    return {"rvol": rvol, "spread": spread, "spmed": spmed, "ext": ext, "prev": prev}


def flag(F, name, i, d):
    ok = {
        "VOL15": F["rvol"][i] >= 1.5,
        "VOL20": F["rvol"][i] >= 2.0,
        "EXT": F["ext"][i] <= 3.0,
        "TREND": F["prev"][i] == d,
        "SPREAD": F["spread"][i] <= 2.0 * F["spmed"][i],
    }
    if name == "DESK":
        return bool(ok["VOL15"] and ok["EXT"] and ok["TREND"] and ok["SPREAD"])
    return bool(ok[name])


def perm_p(R, keep, rng):
    if keep.sum() == 0 or keep.sum() == len(R):
        return float("nan")
    obs = R[keep].mean() - R.mean()
    k = int(keep.sum())
    cnt = 0
    for _ in range(PERMS):
        idx = rng.permutation(len(R))[:k]
        if R[idx].mean() - R.mean() >= obs:
            cnt += 1
    return (cnt + 1) / (PERMS + 1)


def window(rows, a, b):
    return [r for r in rows if a <= r["date"] < b]


def main(us_dir):
    rng = np.random.default_rng(7)
    results = []
    for name in ("NAS100_USD", "SPX500_USD", "US30_USD"):
        raw = TI.load_npz(os.path.join(us_dir, f"{name}_M5.npz"))
        P = T.Prep(raw)
        F = features(P, raw)
        print(f"\n######## {name} ########")
        print("   entry  filter  period  | unfilt n   R   | kept n    R     | vetoed n   R    | perm p")
        for entry, hi, lo, opening in (("BRK", 70.0, 30.0, False), ("OPEN", 75.0, 25.0, True)):
            sig = P.signals(hi, lo, opening)
            base = T.trades(P, name, sig, 1.5, False)
            for fl in FILTERS:
                sigf = [(i, d) for i, d in sig if flag(F, fl, i, d)]
                run = T.trades(P, name, sigf, 1.5, False)
                dirs = {i: d for i, d in sig}
                keep_all = np.array([flag(F, fl, r["i"], dirs[r["i"]]) for r in base])
                cell = {}
                for plab, a, b in PER:
                    wb = [r for r in base if a <= r["date"] < b]
                    idx = [k for k, r in enumerate(base) if a <= r["date"] < b]
                    R = np.array([r["R"] for r in wb])
                    kp = keep_all[idx]
                    wr = window(run, a, b)
                    Rk = np.array([r["R"] for r in wr])
                    veto = R[~kp]
                    p = perm_p(R, kp, rng)
                    cell[plab] = {"n_all": len(R), "all": R.mean() if len(R) else np.nan, "n": len(Rk), "kept": Rk.mean() if len(Rk) else np.nan,
                                  "veto_n": len(veto), "veto": veto.mean() if len(veto) else np.nan, "p": p}
                    print(f"   {entry:5s} {fl:6s} {plab:7s} | {len(R):5d} {R.mean():+.3f} | {len(Rk):5d} {cell[plab]['kept']:+.3f} | {len(veto):5d} {cell[plab]['veto']:+.3f} | {p:.4f}")
                results.append((name, entry, fl, cell))
    print("\n######## VERDICT ########")
    helps, hit = [], []
    for name, entry, fl, c in results:
        h, d = c["2021-25"], c["2016-20"]
        if h["p"] < 0.05 / K and h["kept"] > h["all"] and d["kept"] > d["all"] and h["n"] >= 100:
            helps.append((name, entry, fl, h["all"], h["kept"]))
        if h["kept"] >= 1.0 and h["n"] >= 50:
            hit.append((name, entry, fl, h["kept"]))
    print(f"   filters that HELP (holdout p<{0.05 / K:.4f}, kept>all, discovery same sign, n>=100): {helps or 'NONE'}")
    print(f"   cells with holdout kept mean R >= +1.0 and n>=50: {hit or 'NONE'}")
    nominal = [(n, e, f, c["2021-25"]["p"]) for n, e, f, c in results if c["2021-25"]["p"] < 0.05]
    print(f"   nominally significant (p<0.05, not corrected) in the holdout: {len(nominal)} of {K} (about {K * 0.05:.1f} expected by chance)")
    for x in nominal:
        print("     ", x)
    desk = [(n, e, c["2016-20"]["kept"] - c["2016-20"]["all"], c["2021-25"]["kept"] - c["2021-25"]["all"], c["2025-26"]["kept"] - c["2025-26"]["all"]) for n, e, f, c in results if f == "DESK"]
    print("   DESK change in R vs unfiltered (2016-20, 2021-25, 2025-26):")
    for x in desk:
        print(f"      {x[0]} {x[1]}: {x[2]:+.3f} {x[3]:+.3f} {x[4]:+.3f}")


if __name__ == "__main__":
    main(sys.argv[1])
